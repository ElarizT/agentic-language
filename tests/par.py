#!/usr/bin/env python3
"""Random loops: splitting them across threads must not change anything.

Programs are full of loops the compiler may split, with traps, failures, `break`,
overflow, shared data and endless loops behind an early exit. Each case runs in the
interpreter and in builds that split every loop they can: one plain, one with
ThreadSanitizer and one with AddressSanitizer. All must agree.

usage: tests/par.py [--n 8] [--seed 0] [--jobs 4] [--bin target/release/oopsie]
A failing program is kept and its path printed. Needs clang and gcc.
"""
import argparse, concurrent.futures as cf, os, random, re, shutil, subprocess, sys, tempfile

HEAD = """struct Item { id: int, tag: str, xs: [int] }
fn mix(x: int) -> int { return (x * 48271 + 11) % 65537 }
fn work(x: int) -> int { var h = abs(x) % 1000
  for i in 0..20 { h = mix(h + i) }
  return h }
fn deep(n: int) -> int { return if n <= 0 { 1 } else { deep(n - 1) + 1 } }
fn climb(n: int) -> int { return if n < 0 { 0 } else { climb(n + 1) } }
fn spin(n: int) -> int { var k = n
  while k >= 0 { k = (k + 1) % 1000 }
  return k }
fn must(x: int) -> int fails { if x % 97 == 5 { fail f"no {x}" }
  return x + 1 }
fn grow(x: int) -> [int] { var a: [int] = []
  for i in 0..x % 5 { push(mut a, i * x) }
  return a }
fn tag(x: int, ws: [str]) -> str { return ws[x % len(ws)] }
fn item(x: int, ws: [str]) -> Item { return Item { id: x, tag: tag(x, ws), xs: grow(x) } }
fn sum(xs: [int]) -> int { var t = 0
  for x in xs { t += x % 1000 }
  return t }
fn bump(mut xs: [int], by: int) { for i in 0..len(xs) { xs[i] += by } }
fn data(n: int) -> [int] { var a: [int] = []
  for i in 0..n { push(mut a, mix(i)) }
  return a }
"""


class Gen:
    def __init__(self, seed):
        self.r = random.Random(seed)
        self.n = 0

    def e(self, d=2):
        """An int expression, never negative and never trapping."""
        r, x = self.r, self.x
        if d == 0 or r.random() < .25:
            return r.choice([x, x, str(r.randint(0, 9)), "len(ws0)", *self.locals])
        a, b = self.e(d - 1), self.e(d - 1)
        return r.choice([
            f"mix({a})", f"work({a})", f"xs[({a}) % len(xs)]", f"sum(grow({a}))", f"({a} + {b}) % 5000", f"({a}) * 3 % 1009",
            f"max({a}, {b})", f"len(tag({a}, ws0))", f"deep(({a}) % 40)", f"item({a}, ws0).id", f"sum(items[({a}) % len(items)].xs)",
            f"(if {self.c(d - 1)} {{ {a} }} else {{ {b} }})", f"len(items[({a}) % len(items)].tag)",
        ])

    def c(self, d=1):
        return self.r.choice([f"({self.e(d)}) % {self.r.randint(2, 7)} == {self.r.randint(0, 2)}", f"({self.e(d)}) > ({self.e(d)})", f"contains(tag({self.x}, ws0), \"3\")"])

    def total(self):
        """One change to something outside the loop."""
        r, E = self.r, self.e
        own = ["ys[I] = @", "g[I][(@) % 3] = @", "g[I][1] += @", "push(mut g[I], @)", "fs[I] = fs[I] * 1.5 + to_float(@)", "ys[I] += @",
               "ys[I] = ys[I] + @", "bump(mut g[I], @)", "its[I] = item(@, ws0)", "its[I].tag += \"x\"", "g[I] = grow(@)"]
        plain = ["push(mut out, @)", "push(mut ws, tag(@, ws0))", "push(mut ws, f\"w{@}\")", "s += f\"{(@) % 10}\"", "s += tag(@, ws0)", "n += @", "n -= @", "n = n + @",
                 "lo = min(lo, @)", "hi = max(hi, @)", "hi = max(@, hi)", "top = max(top, to_float(@))", "seen = true", "out += grow(@)", "push(mut rows, grow(@))",
                 "push(mut kept, items[(@) % len(items)])", "push(mut kept, item(@, ws0))"]
        odd = ["fl += to_float(@) * 0.1", "n = max(n, len(out))", "ys[(@) % len(ys)] = @", "n = n * 3 % 1000"]
        if self.i:
            odd += ["lo = min(lo, sum(ys))", "ys[I] = ys[(I + 1) % len(ys)] + 1", "n += ys[I]", "g[I] = g[(@) % len(g)]"] * 2
        t = r.choice(odd) if r.random() < .05 else r.choice(own if self.i and r.random() < .45 else plain)
        t = re.sub("@", lambda _: E(), t)
        return re.sub(r"\bI\b", self.i, t) if self.i else t

    def block(self, ind, d, m):
        keep = self.locals
        for _ in range(m):
            self.stmt(ind, d)
        self.locals = keep

    def stmt(self, ind, d):
        r, o = self.r, lambda t: self.o.append("  " * ind + t)
        k = r.random()
        if d > 0 and k < .15:
            o(f"if {self.c()} {{")
            self.block(ind + 1, d - 1, r.randint(1, 2))
            if r.random() < .4:
                o("} else {")
                self.block(ind + 1, d - 1, 1)
            o("}")
        elif d > 0 and k < .25:
            self.n += 1
            v = f"q{self.n}"
            o(f"for {v} in 0..{r.randint(1, 6)} {{" if r.random() < .5 else f"for {v} in grow({self.e(1)}) {{")
            keep = self.locals
            self.locals = keep + [v]
            self.block(ind + 1, d - 1, r.randint(1, 2))
            self.locals = keep
            o("}")
        elif k < .35:
            self.n += 1
            o(f"let t{self.n} = {self.e()}")
            self.locals = self.locals + [f"t{self.n}"]
        elif d > 0 and k < .41:
            o("attempt {")
            self.block(ind + 1, d - 1, 1)
            self.n += 1
            o(f"  let z{self.n} = must({self.e()})?")
            self.block(ind + 1, d - 1, 1)
            o("} else {")
            self.block(ind + 1, d - 1, 1)
            o("}")
        elif d > 0 and k < .44:
            o(f"if {self.c()} {{ continue }}")
        else:
            o(self.total())

    def loop(self, ind):
        r, o = self.r, lambda t: self.o.append("  " * ind + t)
        self.n += 1
        self.i, self.locals = None, []
        self.x = f"i{self.n}"
        k = r.random()
        first, last = 0, self.size - 1
        if k < .6:
            lo, hi = r.choice([(0, "len(xs)"), (0, "len(xs)"), (3, "len(xs) - 2"), (0, "4")])
            self.i = self.x
            o(f"for {self.x} in {lo}..{hi} {{")
            first, last = lo, max(lo, {"4": 3, "len(xs)": self.size - 1}.get(hi, self.size - 3))
        elif k < .85:
            o(f"for {self.x} in xs {{")
        else:
            self.n += 1
            o(f"for {self.x}, k{self.n} in table {{")
            self.locals = [f"k{self.n}"]
        end = None
        if self.i and r.random() < .35:
            # Something ends the loop at `at`; whatever later iterations would do must not show.
            at, x = r.randint(first, last), self.x
            end = r.choice([
                f"if {x} == {at} {{ n += xs[len(xs) + {x}] }}", f"if {x} == {at} {{ lo = min(lo, 7 / ({x} - {at})) }}", f"assert {x} != {at}",
                f"if {x} == {at} {{ fail f\"stop {{{x}}}\" }}", f"if {x} == {at} {{ hi = max(hi, must(5)?) }}", f"if {x} == {at} {{ break }}", f"if {x} == {at} {{ break }}",
                f"if {x} == {at} {{ n += 9223372036854775807 }}\n    n += 1", f"if {x} == {at} {{ n -= 9223372036854775807 }}\n    n -= 2",
                f"if {x} == {at} {{ hi = max(hi, climb({x})) }}",
            ])
            late = r.choice([None, f"spin({x})", f"climb({x})", "xs[-1]", "1 / 0", f"must({x} * 97 + 5)?"])
            if late and "climb" not in end:
                end += f"\n    if {x} > {at} {{ hi = max(hi, {late}) }}"
        elif r.random() < .1:
            end = r.choice([f"if {self.x} == xs[{r.randint(0, self.size - 1)}] {{ break }}", f"hi = max(hi, must({self.e()})?)", f"assert ({self.e()}) % 211 != 7"])
        early = r.random() < .5
        if end and early:
            o("  " + end)
        self.block(ind + 1, 2, r.randint(1, 3))
        if end and not early:
            o("  " + end)
        o("}")

    def case(self, k):
        r = self.r
        self.size = r.choice([5, 17, 60, 200])
        self.o = [f"fn case{k}() -> str fails {{", f"  let xs = data({self.size})", "  var ws0: [str] = []", "  for i in 0..7 { push(mut ws0, f\"s{i}\") }",
                  "  var items: [Item] = []", "  for x in xs { push(mut items, item(x, ws0)) }",
                  "  var table: {int: int} = {}", "  for x in xs { table[x % 50] = x }",
                  "  var out: [int] = [1]", "  var ws = ws0", "  var rows: [[int]] = []", "  var kept: [Item] = []", "  var s = \"\"",
                  f"  var n = {r.choice(['0', '0', '9223372036854770000', '-9223372036854770000'])}", "  var lo = 1000000", "  var hi = -5", "  var top = 0.5", "  var fl = 0.0", "  var seen = false",
                  "  var ys = fill(len(xs), 3)", "  var g = fill(len(xs), [1, 2, 3])", "  var fs = fill(len(xs), 0.5)", "  var its = items"]
        for _ in range(r.randint(1, 3)):
            if r.random() < .4:
                self.o.append("  attempt {")
                self.loop(2)
                self.o.append("    n += 1\n  } else e { s += e }")
            elif r.random() < .15:
                self.o.append("  for turn in 0..3 {")
                self.loop(2)
                self.o.append("  }")
            else:
                self.loop(1)
        self.o.append("  return f\"{out} {ws} {rows} {kept} {s} {n} {lo} {hi} {top} {fl} {seen} {ys} {g} {fs} {its} {items}\"\n}")
        return "\n".join(self.o)

    def program(self, cases):
        cs = [self.case(k) for k in range(cases)]
        pick = "".join(f"  if k == \"{k}\" {{ print(case{k}()?) }}\n" for k in range(cases))
        return HEAD + "\n".join(cs) + "\nfn main() uses io fails {\n  let k = args()[0]\n" + pick + "}\n"


CASES = 10
C = ["-std=gnu11", "-w", "-fno-math-errno", "-ffp-contract=off", "-lm", "-lpthread"]
BUILDS = {
    "split": ["clang", "-O2", "-DR_WORTH=0"],
    "threads": ["gcc", "-O0", "-g", "-DR_WORTH=0", "-DR_PLAIN_ALLOC", "-fsanitize=thread"],
    "memory": ["gcc", "-O0", "-g", "-DR_WORTH=0", "-DR_PLAIN_ALLOC", "-fsanitize=address,undefined", "-fno-sanitize=alignment"],
}


def run(cmd, cwd, seconds=30, **env):
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, timeout=seconds, env={**os.environ, **env})
        return p.returncode, p.stdout.decode(errors="replace"), re.sub(r',"fn":.*', "}", p.stderr.decode(errors="replace"))
    except subprocess.TimeoutExpired:
        return "timeout", "", ""


def one(a, seed, d):
    os.makedirs(d)
    with open(f"{d}/p.oopsie", "w") as f:
        f.write(Gen(seed).program(CASES))
    code, out, err = run([a.bin, "build", "--emit-c", "p.oopsie", "-o", "p.c"], d)
    if code != 0:
        return "invalid", seed, (out + err)[:600], 0, 0
    c = open(f"{d}/p.c").read()
    for b, cmd in BUILDS.items():
        code, out, err = run([*cmd, "p.c", "-o", b, *C], d, 120)
        if code != 0:
            return "broken", seed, f"{b} did not compile: {err[:600]}", 0, 0
    cases = 0
    for k in range(CASES):
        want = run([a.bin, "run", "p.oopsie", str(k)], d)
        if want[0] == "timeout" or '"depth"' in want[2]:
            continue  # sanitized stacks differ, and slow cases prove nothing
        cases += 1
        for b in BUILDS:
            # A piece that is told to stop drops what it holds, at most three times per loop.
            got = run([f"./{b}", str(k)], d, ASAN_OPTIONS="detect_leaks=0" if "break" in c or "fail" in c else "", OOPSIE_THREADS="4", TSAN_OPTIONS="atexit_sleep_ms=0")
            if got != want:
                return "broken", seed, f"case {k}, {b}:\n  want {str(want)[:300]}\n  got  {str((got[0], got[1], got[2]))[:900]}", cases, 0
    shutil.rmtree(d)
    return "ok", seed, "", cases, len(re.findall(r"^static int piece", c, re.M))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--n", type=int, default=8)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--bin", default="target/release/oopsie")
    a = p.parse_args()
    a.bin = os.path.abspath(a.bin)
    tmp = tempfile.mkdtemp(prefix="oopsie-par-")
    tally, cases, loops = {"ok": 0, "invalid": 0, "broken": 0}, 0, 0
    with cf.ThreadPoolExecutor(a.jobs) as ex:
        for f in cf.as_completed([ex.submit(one, a, s, os.path.join(tmp, str(s))) for s in range(a.seed, a.seed + a.n)]):
            kind, seed, why, c, l = f.result()
            tally[kind] += 1
            cases += c
            loops += l
            if kind != "ok":
                print(f"{kind.upper()} {tmp}/{seed}/p.oopsie: {why}", flush=True)
    print({**tally, "cases": cases, "split loops": loops})
    if not os.listdir(tmp):
        os.rmdir(tmp)
    sys.exit(1 if tally["broken"] or tally["invalid"] else 0)


main()
