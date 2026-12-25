#!/usr/bin/env python3
"""How good is the claim gate on the programs that agents wrote here? No model needed.

usage: gate.py [--bin target/release/ratchet] [--logs 1200]

Runs tests/mutants.py on every program in results/ that passes `ratchet check`: planted bugs and
harmless rewrites, both under `@same`. The programs are older than the rule that text counts characters:
copies of them are brought up to date. Then it looks at the planted bugs that were accepted. Each is
built natively and compared with the original on random inputs, which the gate had no part in: is it
a miss, or a program that does the same? A few bugs that must show are planted as a control.
"""
import argparse, concurrent.futures as cf, glob, os, random, re, subprocess, sys, tempfile

sys.dont_write_bytecode = True
from translate import renamed

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
p.add_argument("--bin", default=f"{ROOT}/target/release/ratchet")
p.add_argument("--logs", type=int, default=1200)
a = p.parse_args()
a.bin = os.path.abspath(a.bin)

copies = tempfile.TemporaryDirectory(prefix="ab-gate-")
files = []
for f in (f for t in ("busiest", "calc", "notes", "pack") for f in sorted(glob.glob(f"{HERE}/results/{t}-ratchet*/main.rat"))):
    files.append(f"{copies.name}/{os.path.basename(os.path.dirname(f))}/main.rat")
    os.mkdir(os.path.dirname(files[-1]))
    with open(files[-1], "w") as g:
        g.write(renamed(open(f).read()))
recorded = len(files)
files = [f for f in files if subprocess.run([a.bin, "check", f], capture_output=True).returncode == 0]
print(f"{len(files)} of {recorded} programs pass `ratchet check`")
accepted = []
for more in ([], ["--honest"]):
    out = subprocess.run([sys.executable, f"{ROOT}/tests/mutants.py", "--bin", a.bin, "--show", *more, *files], capture_output=True, text=True).stdout.splitlines()
    print(out[-1], flush=True)
    accepted += [l for l in out if l.startswith("accepted ")]

r = random.Random(5)
def log():
    """A window, then lines with a time and a user; times may sit at the ends of the range."""
    high = r.choice([1, 3, 8, 30])
    base = r.choice([0, 0, 0, -5, 2**63 - 1 - high, -2**63 + 12])
    users = "abcdef"[:r.randint(1, 6)]
    return "".join([f"{r.choice([0, 1, 2, 3, 5, r.randint(-3, 9)])}\n"] + [f"{base + r.randint(0, high)} {r.choice(users)}\n" for _ in range(r.randint(0, 9))])
def expr(d=0):
    if d > 3 or r.random() < .3:
        return r.choice(["0", "1", "2", "3", "-1", "x", "y", "63", "64", "65", "9223372036854775807", "7"])
    k = r.random()
    return f"({expr(d + 1)})" if k < .15 else f"-{expr(d + 1)}" if k < .25 else expr(d + 1) + r.choice(["+", "-", "*", "/", "%", "^", "^", " + "]) + expr(d + 1)
def calc():
    return "".join((r.choice(["", "", "", "x = ", "y="]) + expr() if r.random() < .95 else r.choice(["x =", "x", "= 3", "x = = 3", "x=", "(", "1 2"])) + "\n" for _ in range(3000))
inputs = {"busiest": [log() for _ in range(a.logs)], "calc": [calc() for _ in range(6)]}

def differs(job):
    """On how many inputs does the program with this edit print something else?"""
    f, line, col, x, y = job
    tests = inputs.get(os.path.basename(os.path.dirname(f)).split("-")[0])
    if not tests:
        return "not compared, no generator for this task"
    lines = open(f).read().splitlines(keepends=True)
    old = lines[line - 1]
    assert old[col:].startswith(x), job
    lines[line - 1] = old[:col] + y + old[col + len(x):]
    with tempfile.TemporaryDirectory(prefix="ab-gate-") as d:
        for name, text in (("a", open(f).read()), ("b", "".join(lines))):
            open(f"{d}/{name}.rat", "w").write(text)
            subprocess.run([a.bin, "build", f"{name}.rat", "-o", name], cwd=d, capture_output=True, check=True)
        def run(name, text):
            q = subprocess.run([f"{d}/{name}"], input=text, capture_output=True, text=True, timeout=30)
            return q.returncode, q.stdout
        return sum(run("a", t) != run("b", t) for t in tests)

def spot(run, text, x, y):
    f = f"{copies.name}/{run}/main.rat"
    n, line = next((n, l) for n, l in enumerate(open(f).read().splitlines(), 1) if text in l)
    return f, n, line.index(text) + text.index(x), x, y
control = [spot("busiest-ratchet-1", "if distinct > 0 {", ">", "<"), spot("busiest-ratchet-1", "uid += 1", "1", "0"), spot("busiest-ratchet-1", "for p in 0..n {", "0", "2"),
           spot("busiest-ratchet-2", "f == best && f > 0", "==", "!="), spot("calc-ratchet-3", "if e > 64 {", "64", "62")]
jobs = []
for l in accepted:
    m = re.fullmatch(r"accepted (\S+):(\d+):(\d+) \w+: `(.*)` -> `(.*)`", l)
    jobs.append((os.path.join(ROOT, m[1]), int(m[2]), int(m[3]), m[4], m[5]))
with cf.ThreadPoolExecutor(4) as ex:
    seen = list(ex.map(differs, control + jobs))
print(f"control: {sum(bool(n) for n in seen[:len(control)])} of {len(control)} planted bugs show on random inputs")
seen = seen[len(control):]
print(f"accepted planted bugs: {len(jobs)}, of which {sum(bool(n) for n in seen)} are misses or not compared")
for (f, line, col, x, y), n in zip(jobs, seen):
    if n != 0:
        print(f"  {os.path.relpath(f, copies.name)}:{line}: `{x}` -> `{y}`: {n if isinstance(n, str) else f'differs on {n} inputs'}")
