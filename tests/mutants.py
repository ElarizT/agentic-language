#!/usr/bin/env python3
"""How far can a `@same` claim be trusted? Two measurements.

usage: tests/mutants.py [--bin target/release/oopsie] [--show] [--honest] [FILE...]

Plants one small bug at a time under `@same`:
  refuted   a counterexample was found, or the new version breaks its own checks
  untested  refused because no input reached the edited line
  accepted  got through; --show lists these. Some are not bugs, but equivalent programs. Counted apart:
            those where the answer says that the new version overflows on huge numbers.
With --honest it makes edits that cannot change behaviour. Then `accepted` is right,
`untested` is a refusal the author must answer with an example, and `refuted` is a bug here.
"""
import argparse, concurrent.futures as cf, glob, json, os, re, subprocess, tempfile

SWAPS = [("<=", "<"), (">=", ">"), (" < ", " <= "), (" > ", " >= "), ("==", "!="), ("!=", "=="), (" + ", " - "), (" - ", " + "), ("+= 1", "+= 2"), ("&&", "||"), ("||", "&&"),
         (" * ", " + "), (" / ", " * "), (" % ", " / "), ("0..", "1.."), ("break", "continue"), ("true", "false"), ("false", "true"), (" 1)", " 2)"), (" 0", " 1"), ("starts_with", "ends_with")]
p = argparse.ArgumentParser()
p.add_argument("--bin", default=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "target/release/oopsie"))
p.add_argument("--show", action="store_true")
p.add_argument("--honest", action="store_true")
p.add_argument("--effort", default="1")
p.add_argument("files", nargs="*", help="default: the examples and the JSON library, which is what the README reports")
a = p.parse_args()
home = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
a.files = a.files or sorted(glob.glob(home + "/examples/*.oopsie")) + [home + "/std/json.oopsie"]

def bodies(src):
    """(name, start, end) of each function body; formatted code ends one with a `}` in column 0."""
    for m in re.finditer(r"^fn (\w+)", src, re.M):
        i = re.compile(r"^\{|\{$", re.M).search(src, m.end())
        j = src.find("\n}", i.start() if i else m.end())
        one_line = i and re.search(r"^fn ", src[m.end():i.start()], re.M)
        if i and m[1] != "main" and not one_line:
            yield m[1], i.end(), j

def in_text(src, at):
    """In a string or a comment?"""
    line = re.sub(r'\\.', "", src[src.rfind("\n", 0, at) + 1:at])
    return line.count('"') % 2 == 1 or "//" in re.sub(r'"[^"]*"', "", line)

def bugs(src, lo, hi):
    for x, y in SWAPS:
        for m in re.finditer(re.escape(x), src[lo:hi]):
            if not in_text(src, lo + m.start()):
                yield lo + m.start(), x, y

def rewrites(src, lo, hi):
    for m in re.finditer(r"^( *)(\w+) \+= (.+)$", src[lo:hi], re.M):
        yield lo + m.start(), m[0], f"{m[1]}{m[2]} = {m[2]} + ({m[3]})"
    for m in re.finditer(r"^( *)return (.+)$", src[lo:hi], re.M):
        if not m[2].endswith(("{", "(")) and "none" not in m[2] and "[]" not in m[2]:
            yield lo + m.start(), m[0], f"{m[1]}let answer = {m[2]}\n{m[1]}return answer"
    for m in re.finditer(r"^( *)if (.+) \{$", src[lo:hi], re.M):
        yield lo + m.start(), m[0], f"{m[1]}let test = {m[2]}\n{m[1]}if test {{"

def judge(job):
    f, src, name, at, x, y = job
    new = src[:at] + y + src[at + len(x):]
    with tempfile.TemporaryDirectory() as d:
        q = os.path.join(d, os.path.basename(f))
        ls = subprocess.run([a.bin, "ls", f], capture_output=True, text=True).stdout
        h = next(l.split()[0] for l in ls.splitlines() if re.search(rf"\bfn {name}\(", l))
        s = re.search(rf"^fn {name}\b.*?^\}}", new, re.M | re.S)[0]
        open(q, "w").write(src)
        r = subprocess.run([a.bin, "patch", q, "--effort", a.effort], input=f"@same {name} {h}\n{s}\n", capture_output=True, text=True, timeout=60)
        j = json.loads(r.stdout)
        kind = "accepted" if j["ok"] else {"compile": "invalid", "syntax": "invalid"}.get(j["error"], "refuted")
        if kind == "refuted" and "untested" in j.get("claims", [{}])[0]:
            kind = "untested"
        col = at - src.rfind("\n", 0, at) - 1 + len(x) - len(x.lstrip())
        noted = kind == "accepted" and "huge" in j["claims"][0]
        return kind, noted, f"{kind} {os.path.relpath(f, home)}:{src.count(chr(10), 0, at) + 1}:{col} {name}: `{x.strip()}` -> `{y.strip()}`"

jobs = []
for f in a.files:
    src = open(f).read()
    for name, lo, hi in bodies(src):
        jobs += [(f, src, name, *e) for e in (rewrites if a.honest else bugs)(src, lo, hi)]
n, notes = {}, 0
with cf.ThreadPoolExecutor(4) as ex:
    for kind, noted, what in ex.map(judge, jobs):
        n[kind] = n.get(kind, 0) + 1
        notes += noted
        if a.show and kind not in (("accepted", "invalid") if a.honest else ("refuted", "invalid")):
            print(what)
got = lambda k: n.get(k, 0)
all_ = got("accepted") + got("refuted") + got("untested")
noted = f" ({notes} with a note that huge numbers overflow)" if notes else ""
if a.honest:
    print(f"harmless edits: {all_}, accepted {got('accepted')}{noted}, wrongly refuted {got('refuted')}, sent back as untested {got('untested')}")
else:
    print(f"planted bugs: {all_}, refused {got('refuted') + got('untested')} ({got('refuted')} by a counterexample, {got('untested')} as untested), accepted {got('accepted')}{noted}; not counted: {got('invalid')} that do not compile")
