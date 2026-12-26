"""gate: change a Python program by line address, and see at once what it does differently.

gate show [FILE | FILE:A-B | NAME]...     lines with their address, which stays the same when other lines change
gate edit <<'END'                         any number of changes, all or none
@orders 80-82                             the lines below take the place of 80 to 82 (no lines: they are deleted)
...
@orders 90+                               the lines below go in after 90 (0+: at the beginning)
...
@prices new                               a new file
...
END
gate try <<'END'                          answers of the old and the new program to this input; it is kept as a test
gate want 'CONDITION' 'WHY'               says where the program should answer differently (gate want: shows all)
gate unwant N
gate kinds COMMAND|ID...                  more examples of the last comparison
gate check                                a longer comparison, to finish with
"""
import ast, difflib, glob, json, os, re, shutil, string, sys, tempfile

from . import cases, report
from .cases import Case
from .check import Check, Worker, places
from .claims import Claims

ID = r"\d+[a-z]*"
DEFAULT = {"files": {}, "wants": [], "gaps": [], "tries": [], "kinds": []}


class No(Exception):
    pass


class Gate:
    """`folder`: the program. `state`: where the old version is kept (`state`/old) and what was said so far."""
    def __init__(self, folder, state, run="main.py", tests="tests/*", seconds=6.0, longer=15.0):
        self.folder, self.state, self.main, self.tests, self.seconds, self.longer = folder, state, run, tests, seconds, longer
        self.file = f"{state}/state.json"
        self.s = {**json.loads(json.dumps(DEFAULT)), **(json.load(open(self.file)) if os.path.exists(self.file) else {})}
        if not os.path.isdir(f"{state}/old"):
            shutil.copytree(folder, f"{state}/old", ignore=shutil.ignore_patterns(".git", "__pycache__", ".*_cache"))
        if not os.path.exists(self.file):       # the addresses are the line numbers of the old version, also if the program was changed since
            self.folder = f"{state}/old"
            self.sync()
            self.folder = folder
        self.sync()

    def save(self):
        with open(self.file + ".new", "w") as f:
            json.dump(self.s, f)
        os.replace(self.file + ".new", self.file)

    # Lines and their addresses

    def sync(self):
        """Also lines that were changed in another way keep their address, as far as they are still there."""
        files = sorted(os.path.relpath(f, self.folder) for f in glob.glob(f"{self.folder}/**/*.py", recursive=True))
        known = self.s["files"]
        for f in [f for f in known if f not in files]:
            del known[f]
        for f in files:
            now = self.read(f)
            if f not in known:
                known[f] = {"lines": now, "ids": [str(i + 1) for i in range(len(now))], "used": []}
            elif known[f]["lines"] != now:
                k, ids = known[f], []
                used = set(k["ids"]) | set(k["used"])
                for tag, a, b, c, d in difflib.SequenceMatcher(None, k["lines"], now, autojunk=False).get_opcodes():
                    ids += k["ids"][a:b] if tag == "equal" else self.named(k["ids"][a:b], d - c, ids[-1] if ids else "0", used)
                known[f] = {"lines": now, "ids": ids, "used": sorted(used - set(ids))}

    def read(self, f):
        with open(f"{self.folder}/{f}", encoding="utf-8", errors="surrogateescape", newline="") as h:
            text = h.read()
        return (text[:-1] if text.endswith("\n") else text).split("\n") if text else []

    @staticmethod
    def named(old, n, before, used):
        """Addresses for `n` lines in the place of the lines `old`: theirs first, then 82a, 82b."""
        out = old[:n]
        base = re.match(r"\d+", out[-1] if out else before)[0]
        names = (base + a + b for a in ["", *string.ascii_lowercase] for b in string.ascii_lowercase)
        while len(out) < n:
            out.append(next(x for x in names if x not in used))
            used.add(out[-1])
        return out

    def which(self, name):
        """The file that is meant: orders, orders.py, or its path."""
        have = self.s["files"]
        found = [f for f in have if name in (f, f[:-3])] or [f for f in have if os.path.basename(f) in (name, name + ".py")]
        return found[0] if len(found) == 1 else None

    def place(self, f, a):
        ids = self.s["files"][f]["ids"]
        if a not in ids:
            raise No(f"{f} has no line {a}" + (" any more" if a in self.s["files"][f]["used"] or a.isdigit() and 0 < int(a) else "") + ". See gate show")
        return ids.index(a)

    def rows(self, f, a=0, b=None):
        k = self.s["files"][f]
        return [f"{i} {l}".rstrip() for i, l in list(zip(k["ids"], k["lines"]))[a:b]]

    def show(self, args):
        out, last = [], None
        for x in args or sorted(self.s["files"]):
            x = x.rstrip(",;")
            if last and re.fullmatch(rf"{ID}(?:-{ID})?", x):       # orders.py:80-82, 90
                x = f"{last}:{x}"
            m = re.fullmatch(rf"(.+?):({ID})(?:-({ID}))?", x)
            f = last = self.which(m[1] if m else x)
            if f and m:
                a, b = self.place(f, m[2]), self.place(f, m[3] or m[2])
                out.append(f"{f}\n" + "\n".join(self.rows(f, a, b + 1)))
            elif f:
                out.append(f"{f}\n" + "\n".join(self.rows(f)))
            else:
                got = [y for f in sorted(self.s["files"]) for y in self.defined(f, x)]
                if not got:
                    raise No(f"there is no file, function or class {x}")
                out += got
        return "\n\n".join(out)

    def defined(self, f, name):
        try:
            tree = ast.parse("\n".join(self.s["files"][f]["lines"]))
        except (SyntaxError, ValueError):
            return
        def walk(node, path):
            for x in ast.iter_child_nodes(node):
                if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    its = f"{path}{x.name}"
                    if name in (x.name, its):
                        yield f"{f}\n" + "\n".join(self.rows(f, min([x.lineno, *(d.lineno for d in x.decorator_list)]) - 1, x.end_lineno))
                    else:
                        yield from walk(x, its + ".")
                elif isinstance(x, (ast.If, ast.Try, ast.With)):
                    yield from walk(x, path)
        yield from walk(tree, "")

    def edit(self, text):
        blocks = []
        for l in text.split("\n")[:-1] if text.endswith("\n") else text.split("\n"):
            m = re.fullmatch(rf"@([\w./-]+?)(?:[ :]+(?:lines? )?(?:({ID})(?:-({ID}))?(\+)?|(new)))\s*", l)
            if m and (m[5] or self.which(m[1])):
                blocks.append((m, []))
            elif m or re.match(r"@([\w./-]+)[ :]", l) and self.which(re.match(r"@([\w./-]+)[ :]", l)[1]):
                raise No(f"`{l}`: " + (f"there is no file {m[1]}" if m else "write @FILE A-B, @FILE A+ or @FILE new"))
            elif blocks:
                blocks[-1][1].append(l)
            elif l.strip():
                raise No("the first line has to say where: @FILE A-B, @FILE A+ or @FILE new")
        if not blocks:
            raise No("nothing to change. The changes come on standard input: gate edit <<'END'")
        plan, now = {}, {}
        for m, lines in blocks:
            if m[5]:
                f = m[1] if "." in os.path.basename(m[1]) else m[1] + ".py"
                if os.path.exists(f"{self.folder}/{f}") or f in now:
                    raise No(f"{f} is there already")
                if os.path.isabs(f) or ".." in f.split("/"):
                    raise No(f"{f} is not in this folder")
                now[f] = lines
                continue
            f = self.which(m[1])
            if m[4]:
                a = b = (0 if m[2] == "0" else self.place(f, m[3] or m[2]) + 1)
            else:
                a, b = self.place(f, m[2]), self.place(f, m[3] or m[2]) + 1
                if a >= b:
                    raise No(f"{m[2]} comes after {m[3]} in {f}")
            plan.setdefault(f, []).append((a, b, lines))
        where, made = [], {}        # places whose addresses are not the ones that were given
        for f, some in plan.items():
            k = self.s["files"][f]
            some.sort(key=lambda x: x[:2])
            for (a, b, _), (c, d, _) in zip(some, some[1:]):
                if c < b or (a, b) == (c, d):
                    raise No(f"two changes of {f} are about the same place: {k['ids'][min(c, len(k['ids']) - 1)]}")
            used, ids, ls, at = set(k["ids"]) | set(k["used"]), [], [], 0
            for a, b, lines in some:
                ids += k["ids"][at:a]
                ls += k["lines"][at:a]
                new = self.named(k["ids"][a:b], len(lines), ids[-1] if ids else "0", used)
                ids, ls, at = ids + new, ls + lines, b
                if new and new != k["ids"][a:b]:
                    where.append((f, self.span(new)))
            ids, ls = ids + k["ids"][at:], ls + k["lines"][at:]
            now[f], made[f] = ls, {"lines": ls, "ids": ids, "used": sorted(used - set(ids))}
        for f, ls in now.items():
            if f.endswith(".py"):
                try:
                    compile("\n".join(ls) + "\n", f, "exec")
                except (SyntaxError, ValueError) as e:
                    n = getattr(e, "lineno", None) or 0
                    near = "\n".join(f"  {'>' if i == n else ' '} {ls[i - 1]}" for i in range(max(1, n - 2), min(len(ls), n + 1) + 1))
                    raise No(f"{f} would not compile, so nothing was changed: {getattr(e, 'msg', e)}\n{near}")
        for f, ls in now.items():
            os.makedirs(os.path.dirname(f"{self.folder}/{f}") or ".", exist_ok=True)
            with open(f"{self.folder}/{f}", "w", encoding="utf-8", errors="surrogateescape", newline="") as h:
                h.write("".join(l + "\n" for l in ls))
            if f in made:
                self.s["files"][f] = made[f]
        self.sync()
        return f"Changed {len(blocks)} place{'s' * (len(blocks) > 1)}" + (f". New addresses: {places(where, 8)}" if where else "")

    @staticmethod
    def span(ids):
        return ids[0] if len(ids) == 1 else f"{ids[0]}-{ids[-1]}"

    # What the program does

    def seeds(self):
        got = cases.from_folders(self.folder, self.tests, self.main)
        with_files = next((c.files for c in got if c.files), ())
        return got + [Case(script=self.main, stdin=t, files=with_files) for t in self.s["tries"]]

    def tested(self):
        """The visible tests: those that fail."""
        out, n = [], 0
        with tempfile.TemporaryDirectory(prefix="pygate-") as d:
            w = Worker(self.folder, d, "new", 0)
            try:
                for folder in sorted(glob.glob(f"{self.folder}/{self.tests}/")):
                    if not os.path.isfile(folder + "out"):
                        continue
                    n += 1
                    c = cases.from_folders(self.folder, os.path.relpath(folder, self.folder), self.main)[0]
                    w.ask(c.ask(10))
                    a = w.answer()
                    x, y = ("".join(t for _, t in a["parts"])).split("\n"), cases.read(folder + "out").split("\n")
                    name = os.path.basename(folder[:-1])
                    k = next((k for k in range(max(len(x), len(y))) if x[k:k + 1] != y[k:k + 1]), None)
                    after = dict(cases.tree(folder + "after")) if os.path.isdir(folder + "after") else {}
                    bad = [f for f, s in after.items() if a["files"].get(f, dict(c.files).get(f)) != s]
                    if k is not None:
                        out.append(f"{name}, line {k + 1}: {(x + ['nothing'] * k)[k][:80]!r}, not {(y + ['nothing'] * k)[k][:80]!r}" + (f" ({a['end']} {a.get('message', '')[:120]})" if a["end"] != "ok" else ""))
                    elif bad:
                        out.append(f"{name}: file {bad[0]}")
            finally:
                w.close()
        return f"Tests: {n - len(out)} of {n} pass" + "".join(f"\n  fails: {x}" for x in out[:4])

    def compare(self, seconds):
        claims = Claims({"narrow": True, "change": self.s["wants"], "gap": self.s["gaps"]})
        r = Check(f"{self.state}/old", self.folder, self.seeds(), claims, seconds, name=self.address).run()
        self.s["kinds"] = report.data(r)["kinds"]
        self.s["last"] = r.verdict
        return r

    def address(self, f, n):
        ids = self.s["files"].get(f, {"ids": []})["ids"]
        return ids[n - 1] if n <= len(ids) else n

    def answer(self, seconds, groups=5):
        tests = self.tested()
        r = self.compare(seconds)
        return f"{tests}\n{self.brief(r, groups)}", r.verdict

    def brief(self, r, groups=5):
        said = report.brief(r, groups, "Want", 3)
        return said + (" (use them in `gate try`)" if r.unshown else "")

    def attempt(self, text):
        """What both versions say to one input, line by line."""
        if not text.strip():
            raise No("the input comes on standard input: gate try <<'END'")
        text = text if text.endswith("\n") else text + "\n"
        c = Case(script=self.main, stdin=text, files=next((c.files for c in self.seeds() if c.files), ()))
        with tempfile.TemporaryDirectory(prefix="pygate-") as d:
            two = []
            for name, f in (("old", f"{self.state}/old"), ("new", self.folder)):
                w = Worker(f, d, name, 0)
                w.ask(c.ask(10))
                two.append(w.answer())
                w.close()
        a, b = ({at: t for at, t in r["parts"]} for r in two)
        out, ls = [], c.lines()
        for at in [*range(0, len(ls) + 1), *sorted({at for at in {*a, *b} if not 0 <= at <= len(ls)})]:
            x, y = a.get(at, "").rstrip("\n"), b.get(at, "").rstrip("\n")
            if 0 < at <= len(ls):
                out.append(f"> {ls[at - 1]}")
            if x != y:
                out += [f"old: {x or 'nothing'}", f"new: {y or 'nothing'}"]
            elif x:
                out.append(x)
        for f in sorted({*two[0]["files"], *two[1]["files"]}):
            x, y = (r["files"].get(f, dict(c.files).get(f)) for r in two)
            out += [f"file {f}, " + ("" if x == y else "new ") + "after: " + str(y).replace("\n", " | ")]
        out += [f"{n} ends with {r['end']} {r.get('message', '')[:200]}" for n, r in zip(("old", "new"), two) if r["end"] != "ok"]
        if text not in self.s["tries"]:
            self.s["tries"] = (self.s["tries"] + [text])[-12:]
        return "\n".join(l[:300] for l in out[:120])

    def want(self, args):
        if args:
            where, why, kinds = args[0], " ".join(a for a in args[1:] if not re.fullmatch("[0-9a-f]{4}", a)), [a for a in args[1:] if re.fullmatch("[0-9a-f]{4}", a)]
            old = next((w for w in self.s["wants"] if w["where"] == where), None)
            if old:
                old["kinds"] = sorted({*old["kinds"], *kinds})
                old["why"] = why or old["why"]
            elif not why:
                raise No("say why, too: gate want 'CONDITION' 'WHY'")
            else:
                Claims({"change": [{"where": where, "why": why}]})
                self.s["wants"].append({"where": where, "why": why, "kinds": kinds})
        return "\n".join(f"{i + 1}. {w['where']}   {w['why']}" for i, w in enumerate(self.s["wants"])) or "Nothing is wanted yet"

    def kinds(self, args):
        some = [k for k in self.s["kinds"] if not args or k["id"] in args or k["title"].split(":")[0] in args]
        out = [f"{k['id']}  {k['title']}" + (f"  (want {k['claim']})" if k["claim"] else "") + f"\n  {k['input'][-300:]}\n  old: {k['old'][:150]}\n  new: {k['new'][:150]}" for k in some[:12]]
        return "\n".join(out + ([f"and {len(some) - 12} more"] if len(some) > 12 else [])) or "The last comparison found no such kind"

    def do(self, verb, args, text=""):
        """(what to say, exit code)"""
        if verb == "show":
            return self.show(args), 0
        if verb == "edit":
            said = self.edit(text)
            self.save()
            more, _ = self.answer(self.seconds)
            return f"{said}\n{more}", 0
        if verb == "try":
            return self.attempt(text), 0
        if verb == "want":
            said = self.want(args)
            if not args:
                return said, 0
            self.save()
            return self.brief(self.compare(self.seconds)), 0
        if verb == "unwant" and len(args) == 1 and args[0].isdigit() and 0 < int(args[0]) <= len(self.s["wants"]):
            del self.s["wants"][int(args[0]) - 1]
            return self.want([]), 0
        if verb == "gap" and len(args) > 1:
            self.s["gaps"].append({"what": args[0], "why": " ".join(args[1:])})
            return "ok", 0
        if verb == "kinds":
            return self.kinds(args), 0
        if verb == "check" and not args:
            said, verdict = self.answer(self.longer, 8)
            return said, {"ok": 0, "differences": 1, "incomplete": 2}[verdict]
        raise No(__doc__.strip())


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    sys.stdout.reconfigure(errors="backslashreplace")
    folder = os.getcwd()
    g = Gate(folder, os.environ.get("GATE_STATE") or f"{folder}/.gate")
    try:
        said, code = g.do(argv[0] if argv else "help", argv[1:], sys.stdin.read() if argv[:1] in (["edit"], ["try"]) else "")
    except (No, SystemExit) as e:
        said, code = str(e).removeprefix("pygate: "), 3
    except RuntimeError as e:
        said, code = str(e), 3
    g.save()
    print(said)
    return code


if __name__ == "__main__":
    sys.exit(main())
