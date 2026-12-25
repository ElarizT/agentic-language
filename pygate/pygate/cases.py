"""One input of a program: everything that it can see. And where the first ones come from."""
import ast, dataclasses, glob, json, os, shlex, subprocess, sys, tempfile
from dataclasses import dataclass, field


def visible(s):
    """Characters that can't be seen are written as Python would."""
    return "".join(c if c.isprintable() else ascii(c)[1:-1] for c in s)


@dataclass(frozen=True)
class Case:
    script: str = ""            # the program, relative to its folder; or
    call: str = ""              # "module:function", and
    args: str = "()"            # its arguments, as Python writes them
    stdin: str = ""
    argv: tuple = ()
    files: tuple = ()           # ((path, text), ...) in the folder where it runs; a path that ends with / is an empty folder
    env: tuple = ()             # ((name, value), ...)

    def but(self, **k):
        return dataclasses.replace(self, **k)

    def ask(self, limit, count=False):
        d = dataclasses.asdict(self)
        return json.dumps({**d, "argv": list(self.argv), "files": dict(self.files), "env": dict(self.env), "limit": limit, "count": count})

    def lines(self):
        ls = self.stdin.split("\n")
        return ls[:-1] if ls[-1] == "" else ls

    def with_lines(self, ls):
        return self.but(stdin="".join(l + "\n" for l in ls))

    def show(self, width=100):
        """For people, on one line."""
        cut = lambda s: visible(s if len(s) <= width else s[:width - 3] + "...")
        out = [f"{self.call}{cut(self.args)}"] if self.call else []
        out += [f"[{cut(shlex.join(self.argv))}]"] if self.argv else []
        out += [f"{k}={cut(v)}" for k, v in self.env]
        out += [f"<{visible(p)}: {cut(t.rstrip(chr(10)).replace(chr(10), ' | '))}>" for p, t in self.files]
        ls = self.lines()
        out += [" | ".join(cut(l) for l in ls)] if ls else []
        return "  ".join(out) or "(no input)"


def read(path):
    with open(path, encoding="utf-8", errors="surrogateescape", newline="") as f:
        return f.read()


def tree(root):
    out = {}
    for a, ds, fs in os.walk(root):
        for f in fs:
            out[os.path.relpath(f"{a}/{f}", root)] = read(f"{a}/{f}")
        if not ds and not fs and a != root:
            out[os.path.relpath(a, root) + "/"] = ""
    return tuple(sorted(out.items()))


def from_folders(root, pattern, script):
    """Folders with a file `in`, and as far as the program needs them `args`, `env` and a folder `before`."""
    out = []
    for d in sorted(glob.glob(os.path.join(root, pattern))):
        if os.path.isfile(f"{d}/in") or os.path.isfile(f"{d}/args"):
            has = lambda f: read(f"{d}/{f}") if os.path.isfile(f"{d}/{f}") else ""
            env = tuple(tuple(l.split("=", 1)) for l in has("env").split("\n") if "=" in l)
            out.append(Case(script=script, stdin=has("in"), argv=tuple(shlex.split(has("args"))), env=env, files=tree(f"{d}/before") if os.path.isdir(f"{d}/before") else ()))
        elif d.endswith(".in") and os.path.isfile(d):
            out.append(Case(script=script, stdin=read(d)))
    return out


def from_pytest(root, args=()):
    """Runs the tests and writes down what they give to the program. Returns the cases and what could not be written down."""
    with tempfile.TemporaryDirectory(prefix="pygate-") as d:
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        env = {**os.environ, "PYGATE_RECORD": f"{d}/cases", "PYGATE_ROOT": os.path.realpath(root), "PYTHONPATH": os.pathsep.join(filter(None, [here, os.environ.get("PYTHONPATH")]))}
        p = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "pygate.record", "-p", "no:cacheprovider", *args], cwd=root, env=env, capture_output=True, text=True)
        if not os.path.exists(f"{d}/cases"):
            raise SystemExit(f"pygate: pytest did not run:\n{(p.stdout + p.stderr)[-1500:]}")
        got = json.load(open(f"{d}/cases"))
    cases = [Case(**{k: tuple(map(tuple, v)) if k in ("files", "env") else tuple(v) if k == "argv" else v for k, v in c.items()}) for c in got["cases"]]
    return list(dict.fromkeys(cases)), got["missed"]


def plain(x, depth=0):
    """Can Python read back what it writes for this value?"""
    if x is None or type(x) in (bool, int, float, str, bytes):
        return x == x and x not in (float("inf"), float("-inf"))
    if type(x) in (list, tuple, set) and depth < 6:
        return (type(x) is not set or len(x) > 0) and all(plain(i, depth + 1) for i in x)
    return type(x) is dict and depth < 6 and all(plain(k, depth + 1) and plain(v, depth + 1) for k, v in x.items())


def literal(text):
    return ast.literal_eval(text)
