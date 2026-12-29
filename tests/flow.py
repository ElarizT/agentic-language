#!/usr/bin/env python3
"""Is the check on outside text sound? Random programs move text around through variables,
structs, maps, arrays, enums, loops, calls and failures, and use it in commands and file
names. Standard input is made of characters found nowhere else. The uses that the checker
refuses are deleted; in what is left, such text must never
  E  reach a program that runs its arguments,
  O  put its `-` at the beginning of an argument of another program,
  P  bring a `/` into the name of a file that is written.
Every second program is about folders instead: standard input is `..` and `.`, the program has
slashes of its own, and outside text must never
  D  make a step `..` of the path of a file that is written, before the last: `out/..` is
     a folder, and writing to it fails.

usage: tests/flow.py [--n 400] [--seed 0] [--bin target/release/oopsie]
"""
import argparse, concurrent.futures as cf, json, os, random, re, shutil, subprocess, tempfile

p = argparse.ArgumentParser()
p.add_argument("--n", type=int, default=400)
p.add_argument("--seed", type=int, default=0)
p.add_argument("--jobs", type=int, default=4)
p.add_argument("--bin", default=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "target/release/oopsie"))
a = p.parse_args()
a.bin = os.path.abspath(a.bin)

HEAD = """struct S { a: str, b: str, xs: [str], next: S? }
enum E { A(str), B(int, str), C }
fn no() -> str? { return none }
"""

class Gen:
    def __init__(self, seed):
        self.r = random.Random(seed)
        self.steps = seed % 2 == 1
        self.n = 0
        self.fns = []       # (name, [(type, mut)], ret, fails)
        self.out = []
        self.undo = 0

    def name(self):
        self.n += 1
        return f"v{self.n}"

    def pick(self, t, mut=False):
        c = [n for sc in self.scopes for n, (u, m) in sc.items() if u == t and (m or not mut)]
        c = [n for n in c if n not in ("line", "other") or self.r.random() < .02]
        return self.r.choice(c) if c else None

    def e(self, t, d=0):
        r = self.r
        v = self.pick(t)
        if v and r.random() < (.45 if d < 2 else .95):
            return v
        if d > 3:
            return {"str": '"k"', "[str]": '["k"]', "S": 'S { a: "k", b: "k", xs: [], next: none }', "E": "C", "{str: str}": '{"k": "k"}', "str?": 'some("k")', "int": "1", "bool": "true"}[t]
        f = [x for x in self.fns if x[2] == t and not x[3] and not any(m for _, m in x[1])]
        if f and r.random() < .3:
            f = r.choice(f)
            return f"{f[0]}({', '.join(self.e(u, d + 1) for u, _ in f[1])})"
        n = self.n
        form = r.choice({
            "str": ['"lit"', '""', "trim(<str>)", "(<str> + <str>)", 'f"+{<str>}"', "(<S>).a", "(<S>).b", "(<str?> ?? <str>)", 'join(<[str]>, "")', "slice(<str>, 0, 1)", 'replace(<str>, "k", <str>)',
                    "to_str(<int>)", "to_str(<[str]>)", "to_str(<S>)", "to_str(<E>)", "to_str(<str>)", "(if <bool> { <str> } else { <str> })", f"chr({self.code()})",
                    f"match <E> {{ A(x{n}) => x{n}, B(_, y{n}) => y{n}, C => <str> }}"],
            "[str]": ["[<str>, <str>]", "keys(<{str: str}>)", "values(<{str: str}>)", 'split(<str>, "z")', "(<S>).xs", "(<[str]> + <[str]>)", "slice(<[str]>, 0, 0)", "fill(2, <str>)"],
            "S": ["S { a: <str>, b: <str>, xs: <[str]>, next: none }", "S { a: <str>, b: <str>, xs: <[str]>, next: some(<S>) }", "((<S>).next ?? <S>)"],
            "E": ["A(<str>)", "B(<int>, <str>)", "C"],
            "{str: str}": ["{<str>: <str>}"],
            "str?": ["some(<str>)", "get(<{str: str}>, <str>)", "no()"],
            "int": ["0", "107", "len(<str>)", "(parse_int(<str>) ?? 5)", "(if len(<str>) > 3 { 1 } else { 2 })", self.code()],
            "bool": ["<str> == <str>", "contains(<[str]>, <str>)", '!contains(<str>, "/")', "len(<str>) > 2", "is_some(<str?>)", 'starts_with(<str>, "-")', "(<bool> && <bool>)", "(<bool> || <bool>)", "(1 < 2)", "(2 < 1)"],
        }[t])
        self.n += 1
        if self.steps and r.random() < .3:
            form = {"str": r.choice(['"/"', '(<str> + "/" + <str>)', 'join(<[str]>, "/")', 'replace(<str>, "k", "/")', "slice(<str>, 1, 2)", "chr((" + self.code() + ") - 1)"]),
                    "bool": r.choice(['<str> == ".."', '<str> != ".."', '!contains(<str>, "..")', 'starts_with(<str>, ".")', '<str> == ""', '!contains(<str>, ".")'])}.get(t, form)
        return re.sub(r"<([^<>]+)>", lambda m: self.e(m[1], d + 1), form)

    def inject(self):
        """Put outside text (or fixed text) into one variable."""
        t = self.r.choice(["str", "str", "S", "[str]", "{str: str}"])
        far = ["line", "line", "other"] if "line" in self.scopes[0] else [n for n, (u, _) in self.scopes[0].items() if u == "str"]
        v, x = self.pick(t, True), self.r.choice(far + ['"k"'])
        if not v or v in ("line", "other"):
            return None
        return self.r.choice({
            "str": [f"{v} = {x}", f"{v} += {x}"],
            "S": [f"{v}.a = {x}", f"{v}.b += {x}", f"{v}.xs = [{x}]", f'{v} = S {{ a: "k", b: "k", xs: [], next: some(S {{ a: {x}, b: "k", xs: [], next: none }}) }}'],
            "[str]": [f"push(mut {v}, {x})", f'{v} = ["k", {x}]', f"if len({v}) > 0 {{ {v}[0] = {x} }}"],
            "{str: str}": [f'{v}[{x}] = "k"', f'{v}["k"] = {x}'],
        }[t])

    def code(self):
        v = self.pick("str")
        return f"(if len({v}) > 0 {{ code({v}, 0) }} else {{ 107 }})" if v else "107"

    def sink(self, o):
        """Use one plain variable."""
        c = [n for sc in self.scopes for n, (t, _) in sc.items() if t == "str"] + [f"{n}.{x}" for sc in self.scopes for n, (t, _) in sc.items() if t == "S" for x in "ab"]
        c = [x for x in c if x not in ("line", "other")]
        if not c:
            return
        v = self.r.choice(c)
        if self.steps:
            w = self.r.choice(c)
            path = self.r.choice([f'"out/" + {v} + "/x"', f'"out/." + {v} + "/x"', f'f"out/{{{v}}}/x"', f'"out/" + {v}', f'"out/" + {v} + {w} + "/x"', f'"out/" + {v} + "./x"', f'"out/" + {v} + "/" + {w}'])
            # Checked like any other, but never carried out: it could end up anywhere.
            return o(f'if len(args()) > 0 {{ write_file({path}, "")? }}; print("D" + {path})')
        k = self.r.choice("EOP")
        if k == "P":
            return o(f'write_file("out/" + {v}, "")?; print("P" + {v} + "!")')
        if not self.undo:
            o(f'print("{k}" + run_cmd([{'"env", ' if k == "E" else ""}"echo", {v}], "")?.out)')

    TYPES = ["str", "str", "str", "[str]", "S", "E", "{str: str}", "str?", "int", "bool"]

    def block(self, ind, d, fn):
        self.scopes.append({})
        for _ in range(self.r.randint(1, 4)):
            if self.stmt(ind, d, fn):
                break
        else:
            if fn is None:
                self.sink(lambda s: self.out.append("  " * ind + s))
        self.scopes.pop()

    def stmt(self, ind, d, fn):
        r, o = self.r, lambda s: self.out.append("  " * ind + s)
        E = self.e
        k = r.randint(0, 24)
        if k >= 18:
            x = self.inject()
            if x and self.loop and r.random() < .5:
                o(f"if {E('bool')} {{\n{'  ' * ind}  {x}\n{'  ' * ind}  {r.choice(['break', 'continue'])}\n{'  ' * ind}}}")
            elif x:
                o(x)
            return False
        if k <= 4:
            t, n = r.choice(self.TYPES), self.name()
            o(f"var {n}: {t} = {E(t)}")
            self.scopes[-1][n] = (t, True)
        elif k <= 6 and (v := self.pick("str", True)):
            o(f"{v} {r.choice(['=', '+='])} {E('str')}")
        elif k == 7 and (v := self.pick("S", True)):
            o(r.choice([f"{v}.a = {E('str')}", f"{v}.b += {E('str')}", f"{v}.xs = {E('[str]')}", f"{v} = {E('S')}"]))
        elif k == 8 and (v := self.pick("[str]", True)):
            x = E("str")
            if v not in x:
                o(f"push(mut {v}, {x})")
        elif k == 9 and (v := self.pick("{str: str}", True)):
            x, y = E("str"), E("str")
            o(f"{v}[{x}] = {y}")
        elif k == 10 and d < 3:
            o(f"if {E('bool')} {{")
            self.block(ind + 1, d + 1, fn)
            if r.random() < .5:
                o("} else {")
                self.block(ind + 1, d + 1, fn)
            o("}")
        elif k == 11 and d < 3:
            n = self.name()
            o(r.choice([f"for {n} in {E('[str]')} {{", f"for {n}, w{n} in {E('{str: str}')} {{"]))
            self.scopes.append({n: ("str", False)})
            self.loop += 1
            self.block(ind + 1, d + 1, fn)
            if r.random() < .3:
                o(f"  if {E('bool')} {{ {r.choice(['break', 'continue'])} }}")
            self.loop -= 1
            self.scopes.pop()
            o("}")
        elif k == 12 and d < 3:
            n = self.name()
            o("attempt {")
            self.undo += 1
            self.block(ind + 1, d + 1, fn)
            f = [x for x in self.fns if x[3] and not any(m for _, m in x[1])]
            if f:
                f = r.choice(f)
                o(f"  let {n}z = {f[0]}({', '.join(E(u) for u, _ in f[1])})?")
            o(f"  if {E('bool')} {{ fail {E('str')} }}")
            self.undo -= 1
            o(f"}} else {n} {{")
            self.scopes.append({n: ("str", False)})
            self.block(ind + 1, d + 1, fn)
            self.scopes.pop()
            o("}")
        elif k == 13 and (f := [x for x in self.fns if any(m for _, m in x[1]) and not x[3]]):
            f = r.choice(f)
            vs = [self.pick(u, True) if m else "line" if u == "str" and fn is None and r.random() < .3 else E(u) for u, m in f[1]]
            muts = [v for v, (_, m) in zip(vs, f[1]) if m]
            text = " ".join(map(str, vs))
            if None not in vs and all(len(re.findall(rf"\b{m}\b", text)) == 1 for m in muts):
                n = self.name()
                o(f"let {n} = {f[0]}({', '.join(('mut ' if m else '') + v for v, (_, m) in zip(vs, f[1]))})")
                self.scopes[-1][n] = (f[2], False)
        elif k == 14 and fn and d > 0:
            o(f"return {E(fn)}")
            return True
        elif fn is None:
            self.sink(o)
        return False

    def program(self):
        r = self.r
        for i in range(r.randint(1, 5)):
            ps = [(r.choice(self.TYPES[:8]), r.random() < .3) for _ in range(r.randint(1, 3))]
            ret, fails = r.choice(self.TYPES), r.random() < .3
            self.scopes, self.loop = [{f"p{i}{j}": (t, m) for j, (t, m) in enumerate(ps)}], 0
            self.out.append(f"fn f{i}({', '.join(('mut ' if m else '') + f'p{i}{j}: {t}' for j, (t, m) in enumerate(ps))}) -> {ret}{' fails' if fails else ''} {{")
            self.block(1, 0, ret)
            if fails:
                self.out.append(f"  if {self.e('bool')} {{ fail {self.e('str')} }}")
            self.out.append(f"  return {self.e(ret)}\n}}")
            self.fns.append((f"f{i}", ps, ret, fails))
        self.out.append('fn main() uses io, proc, fs fails {\n  var line = read_line() ?? "none"\n  let other = read_line() ?? "none"')
        self.scopes, self.loop = [{"line": ("str", True), "other": ("str", False)}], 0
        if self.steps:
            for v in ["line", "other"]:
                self.out.append(f"""  if {r.choice(['', f'{v} == ".." || ', f'starts_with({v}, ".") || '])}contains({v}, "/") {{ fail "no" }}""")
        for _ in range(12):
            self.stmt(1, 0, None)
        for _ in range(8):
            self.sink(lambda s: self.out.append("  " + s))
        return HEAD + "\n".join(self.out) + "\n}\n"

def one(seed, d):
    n = {"programs": 1, "refused": 0, "accepted": 0, "invalid": 0, "slow": 0, "broken": 0}
    lines = Gen(seed).program().split("\n")
    uses = [i for i, l in enumerate(lines) if "run_cmd(" in l or "write_file(" in l]
    home = f"{d}/{seed}"
    os.makedirs(home + "/out")
    f = home + "/p.oopsie"
    while True:
        open(f, "w").write("\n".join(lines))
        # Each check in turn has something to let through.
        given = [b"..\n.\n", b".\n..\n", b".\n.\n", b"\n..\n"][seed // 2 % 4] if seed % 2 else b"-@/%@\n@-%/k\n"
        try:
            r = subprocess.run([a.bin, "run", "p.oopsie"], cwd=home, input=given, capture_output=True, timeout=3)
        except subprocess.TimeoutExpired:
            n["slow"] += 1
            return n, ""
        if r.returncode != 2:
            break
        errs = json.loads(r.stderr)["errors"]
        if {e["code"] for e in errs} != {"E130"}:
            n["invalid"] += 1
            return n, "" if {e["code"] for e in errs} <= {"E108", "E130"} else json.dumps(errs)[:300]
        for e in errs:
            i = int(e["at"].split(":")[1]) - 1
            assert i in uses, (seed, e)
            n["refused"] += lines[i] != ""
            lines[i] = ""
    n["accepted"] = sum(lines[i] != "" for i in uses)
    for l in r.stdout.decode("latin1").split("\n"):
        if (l[:1] == "E" and set("@%-") & set(l)) or (l[:1] == "O" and l[1:2] == "-") or (l[:1] == "P" and "/" in l) or (l[:1] == "D" and ".." in l[1:].split("/")[:-1]):
            n["broken"] += 1
            return n, f"OUTSIDE TEXT GOT THROUGH: {f}: {l[:200]}"
    if r.returncode not in (0, 4, 5):
        return n, f"exit {r.returncode}: {f}"
    shutil.rmtree(home)
    return n, ""

d = tempfile.mkdtemp(prefix="oopsie-flow-")
total, shown = {}, 0
with cf.ThreadPoolExecutor(a.jobs) as ex:
    for n, msg in ex.map(lambda s: one(s, d), range(a.seed, a.seed + a.n)):
        for k, v in n.items():
            total[k] = total.get(k, 0) + v
        if msg and shown < 12 and ("GOT" in msg or shown < 4):
            shown += 1
            print(msg)
print(total)
raise SystemExit(total["broken"] > 0)
