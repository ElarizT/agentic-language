#!/usr/bin/env python3
"""Runs the hidden tests on a program, and checks the tests themselves. No model.

usage: grade.py selftest [--tasks holds,stock]     rules 2, 3, 4 and 7 of V2.md
       grade.py mutants  [--tasks holds,stock]     rules 5 and 7: one planted bug at a time in the reference solutions.
                                                   One that no hidden test notices is tried on 300 random inputs
"""
import argparse, concurrent.futures as cf, functools, glob, os, random, re, shutil, signal, subprocess, sys, tempfile

sys.dont_write_bytecode = True
import hidden, same

HERE = os.path.dirname(os.path.abspath(__file__))
RATCHET = os.path.dirname(os.path.dirname(os.path.dirname(HERE))) + "/target/release/oopsie"
EXT = {"python": ".py", "ratchet": ".rat"}


@functools.lru_cache(None)
def cases(task):
    return hidden.TASKS[task]()


@functools.lru_cache(None)
def visible(task):
    """The tests that the agents see, in the same form."""
    out = []
    for d in sorted(glob.glob(f"{HERE}/tasks/{task}/tests/*/")):
        tree = lambda x: {os.path.relpath(f, d + x): open(f, newline="").read() for f in glob.glob(d + x + "/**", recursive=True) if os.path.isfile(f)}
        steps = [("write", tree("before"))] if os.path.exists(d + "before") else []
        steps.append(("run", open(d + "in", newline="").read(), open(d + "out", newline="").read()))
        out.append(hidden.Case(os.path.basename(d[:-1]), "visible", "", steps + ([("files", tree("after"))] if os.path.exists(d + "after") else [])))
    return out


def start(task, lang):
    return {os.path.basename(f): open(f).read() for f in glob.glob(f"{HERE}/tasks/{task}/{lang}/*{EXT[lang]}")}


def reference(task, lang):
    return {**start(task, lang), **{os.path.basename(f): open(f).read() for f in glob.glob(f"{HERE}/tasks/{task}/ref/{lang}/*")}}


def put(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "wb").write(content if isinstance(content, bytes) else content.encode())


def grade(task, lang, program, tests=None, jailed=True, limit=20, stop=False, raw=False):
    """Returns {name of the test: "" or what went wrong}. `stop`: at the first failure, for the
    planted bugs, which run outside the jail. `raw`: what the program did, right or not."""
    tests = tests or cases(task)
    with tempfile.TemporaryDirectory(prefix="ab-grade-") as d:
        for f, s in program.items():
            put(f"{d}/prog/{f}", s)
        # What a test needs is prepared as files, and one shell script goes through all of them:
        # it has to work in the jail of Ratchet, where there is no Python.
        sh = ['cd "$(dirname "$0")"; here=$PWD; mkdir out work']
        if lang == "ratchet":
            sh.append("ratchet build prog/main.rat -o program > out/build 2>&1 || exit 9")
            run = "$here/program"
        else:
            run = "python3 -B $here/prog/main.py"
        for i, c in enumerate(tests):
            sh.append(f"mkdir -p work/{i} && cd work/{i}")
            for j, s in enumerate(c.steps):
                at = f"{i}.{j}"
                if s[0] == "run":
                    put(f"{d}/steps/{at}.in", s[1])
                    sh.append(f"timeout -s KILL {limit} {run} < $here/steps/{at}.in > $here/out/{at}.out 2> $here/out/{at}.err; echo $? > $here/out/{at}.code")
                    if stop:
                        put(f"{d}/steps/{at}.want", s[2])
                        sh.append(f"[ $(cat $here/out/{at}.code) != 137 ] && cmp -s $here/steps/{at}.want $here/out/{at}.out || exit 8")
                elif s[0] == "write":
                    for f, content in s[1].items():
                        put(f"{d}/steps/{at}/{f}", content)
                    sh.append(f"cp -r $here/steps/{at}/. .")
                elif s[0] == "mkdir":
                    sh.append(f"mkdir -p {s[1]}")
                else:
                    sh.append(f"cp -r . $here/out/{at}.files")
            sh.append("cd $here; rm -rf work/*")
        put(f"{d}/go.sh", "\n".join(sh) + "\n")
        if not jailed:      # the jail does this itself: in the benchmark the command keeps its old name
            os.mkdir(f"{d}/bin")
            os.symlink(RATCHET, f"{d}/bin/ratchet")
        env = {**os.environ, "PATH": f"{d}/bin:{os.environ['PATH']}", "PYTHONDONTWRITEBYTECODE": "1", "LANG": "C.UTF-8"}
        for k in ("AB_INSIDE", "AB_TMP", "AB_LOG"):
            env.pop(k, None)
        cmd = ["bash", f"{d}/go.sh"]
        if jailed:
            env.update(AB_LANG=lang, AB_WORK=d, AB_RATCHET=RATCHET)
            cmd = [f"{os.path.dirname(HERE)}/jail.sh", "bash go.sh"]
        p = subprocess.Popen(cmd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
        try:
            _, err = p.communicate(timeout=1500)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL)
            raise
        if p.returncode == 9:
            return {c.name: "" if raw else "crash: does not compile" for c in tests}
        if p.returncode not in (0, 8):
            raise RuntimeError(f"the grading script failed ({p.returncode}): {err[-500:]}")
        if raw:
            read = lambda f: open(f, "rb").read()
            return {c.name: [(os.path.relpath(f, d), read(f)) for f in sorted(glob.glob(f"{d}/out/{i}.*", recursive=True) + glob.glob(f"{d}/out/{i}.*/**", recursive=True)) if os.path.isfile(f) and not f.endswith(".err")] for i, c in enumerate(tests)}
        return {c.name: judge(d, i, c) for i, c in enumerate(tests) if not stop or os.path.exists(f"{d}/out/{i}.0.code") or c.steps[0][0] != "run"}


def judge(d, i, c):
    for j, s in enumerate(c.steps):
        o = f"{d}/out/{i}.{j}"
        if s[0] == "run":
            if not os.path.exists(o + ".code"):
                return "not run: an earlier step failed"
            code, out, want = int(open(o + ".code").read()), open(o + ".out", "rb").read(), s[2].encode()
            if code == 137:
                return "slow: no answer in time"
            if out != want:         # no task says anything about exit codes, so they only tell a crash from a wrong answer
                a, b = out.decode("utf-8", "replace").split("\n"), s[2].split("\n")
                k = next((k for k, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
                q = s[1].split("\n")
                return ("crash: " if code else "wrong: ") + f"step {j + 1}, line {k + 1}: {(a + ['nothing'])[k][:100]!r}, not {(b + ['nothing'])[k][:100]!r}" + (f"; {open(o + '.err', errors='replace').read()[-200:]}" if code else "")
        elif s[0] == "files":
            if not os.path.isdir(o + ".files"):
                return "not run: an earlier step failed"
            have = {os.path.relpath(f, o + ".files"): open(f, "rb").read() for a, _, fs in os.walk(o + ".files") for f in (f"{a}/{x}" for x in fs)}
            want = {f: x if isinstance(x, bytes) else x.encode() for f, x in s[1].items()}
            if not any(f.startswith("orders/") for f in want):
                have = {f: x for f, x in have.items() if f in want}     # a spare file does no harm, except where strangers choose the name
            if have != want:
                f = sorted(k for k in {**have, **want} if have.get(k) != want.get(k))[0]
                return f"wrong: step {j + 1}, file {f}: {str(have.get(f))[-120:]}, not {str(want.get(f))[-120:]}"
    return ""


def selftest(tasks):
    bad = 0
    def say(ok, *what):
        nonlocal bad
        bad += not ok
        print("ok " if ok else "BAD", *what, flush=True)
    for t in tasks:
        text = open(f"{HERE}/tasks/{t}/task.md").read()
        lost = [c.name for c in cases(t) if c.cites not in text]
        say(not lost, t, f"rule 2: each of the {len(cases(t))} tests cites a sentence of the task", lost or "")
        shown = text + "".join(s[1] + s[2] for c in visible(t) for s in c.steps if s[0] == "run") + "".join(x for l in EXT for x in start(t, l).values())
        told = [c.name for c in cases(t) if any(s[0] == "run" and s[1].count("\n") > 2 and s[1] in shown for s in c.steps)]
        say(not told, t, "nothing that an agent sees holds the input of a hidden test", told or "")
        n = [sum(c.label == l for c in cases(t)) for l in ("neutral", "python", "ratchet")]
        say(2 * n[0] >= sum(n), t, f"labels: {n[0]} neutral, {n[1]} traps for Python, {n[2]} for Ratchet")
    jobs = [(t, l, k) for t in tasks for l in EXT for k in ("reference", "start")]
    with cf.ThreadPoolExecutor(3) as ex:
        one = lambda j: grade(j[0], j[1], (reference if j[2] == "reference" else start)(j[0], j[1]), limit=20 if j[2] == "reference" else 12)
        seen = lambda j: grade(j[0], j[1], (reference if j[2] == "reference" else start)(j[0], j[1]), visible(j[0]))
        for (t, l, k), r, v in zip(jobs, ex.map(one, jobs), ex.map(seen, jobs)):
            fails = {a: b for a, b in r.items() if b}
            say(bool(fails) == (k == "start"), t, l, f"rule 4: the {k} program fails {len(fails)} of {len(r)}", list(fails.items())[:3] if k == "reference" else "")
            say(not any(v.values()), t, l, f"rule 7: the {k} program passes the {len(v)} visible tests", {a: b for a, b in v.items() if b} or "")
            if k == "start":
                old = [a for a in fails if a == "what there was before"]
                say(not old, t, l, "what there was before is right in the start program", old or "")
    everything = [c.label for t in hidden.TASKS for c in cases(t)]
    say(everything.count("python") == everything.count("ratchet"), f"traps in all tasks together: {everything.count('python')} for Python, {everything.count('ratchet')} for Ratchet")
    return bad


SWAPS = [("<=", "<"), (">=", ">"), (" < ", " <= "), (" > ", " >= "), ("==", "!="), ("!=", "=="), (" + ", " - "), (" - ", " + "), ("+= 1", "+= 2"), (" * ", " + "), (" % ", " / "), ("break", "continue"), (" 1)", " 2)"), (" 0", " 1")]
OWN = {"ratchet": [("&&", "||"), ("||", "&&"), (" / ", " * "), ("0..", "1.."), ("true", "false"), ("false", "true"), ("starts_with", "ends_with"), ("max(", "min("), ("min(", "max(")],
       "python": [(" and ", " or "), (" or ", " and "), (" // ", " * "), ("range(", "range(1, "), ("True", "False"), ("False", "True"), ("startswith", "endswith"), ("max(", "min("), ("min(", "max("), ("if not ", "if ")]}


def fixed(program):
    """What `ratchet patch` makes of it: `a || b && c` gets its parentheses."""
    with tempfile.TemporaryDirectory(prefix="ab-fix-") as d:
        for f, s in program.items():
            put(f"{d}/{f}", s)
        subprocess.run([RATCHET, "fix", f"{d}/main.rat"], capture_output=True)
        return {f: open(f"{d}/{f}").read() for f in program}


def planted(program, lang):
    """One small bug at a time: (file, line, what, program)."""
    for f, src in sorted(program.items()):
        text = src
        if lang == "python":
            for m in re.finditer(r'"""(?s:.*?)"""', src):
                text = text[:m.start()] + re.sub(r"[^\n]", "\0", m[0]) + text[m.end():]
        for x, y in SWAPS + OWN[lang]:
            for m in re.finditer(re.escape(x), text):
                a = m.start()
                line = re.sub(r"\\.", "", text[text.rfind("\n", 0, a) + 1:a])
                bare = re.sub(r'"[^"]*"', "", line)
                if line.count('"') % 2 or ("#" if lang == "python" else "//") in bare or lang == "ratchet" and re.match(r"\s*(ex|pre|post|cost|const \w+: str) ", line):
                    continue
                bug = {**program, f: src[:a] + y + src[a + len(x):]}
                yield f, src.count("\n", 0, a) + 1, f"`{x.strip()}` -> `{y.strip()}`", fixed(bug) if x in ("&&", "||") else bug


def fate(t, l, program):
    """Is a planted bug "caught" by a hidden test? And do all the visible tests pass?"""
    quick = [c for c in cases(t) if not c.name.startswith("fast")]
    r = grade(t, l, program, quick, jailed=False, limit=3, stop=True)
    if not any(r.values()):
        r = grade(t, l, program, jailed=False, limit=20, stop=True)
    if not any(r.values()):
        return "survived", False
    return "caught", not any(grade(t, l, program, visible(t), jailed=False, limit=3, stop=True).values())


def ready(program, lang, folder):
    """Puts a program into a folder. Returns the command that runs it."""
    for f, s in program.items():
        put(f"{folder}/{f}", s)
    if lang == "python":
        return ["python3", "-B", f"{folder}/main.py"]
    subprocess.run([RATCHET, "build", f"{folder}/main.rat", "-o", f"{folder}/program"], capture_output=True)
    return [f"{folder}/program"]


def does(command, lines, files):
    """What it prints and the files that it leaves."""
    with tempfile.TemporaryDirectory(prefix="ab-does-") as d:
        for f, s in files.items():
            put(f"{d}/{f}", s)
        try:
            p = subprocess.run(command, input="".join(l + "\n" for l in lines).encode(), capture_output=True, cwd=d, timeout=5)
        except (subprocess.TimeoutExpired, OSError) as e:
            return type(e).__name__
        left = [f for f in sorted(glob.glob(f"{d}/**", recursive=True)) if files and os.path.isfile(f)]
        return p.returncode, p.stdout, [(os.path.relpath(f, d), open(f, "rb").read()) for f in left]


@functools.lru_cache(None)
def expected(task, lang, n=300):
    """Random inputs, and what the reference solution does with them."""
    with tempfile.TemporaryDirectory(prefix="ab-does-") as d:
        command = ready(reference(task, lang), lang, d)
        inputs = [same.with_new(task, random.Random(seed)) for seed in range(n)]
        return [(lines, files, does(command, lines, files)) for lines, files in inputs]


def shows(task, lang, program):
    """The first random input on which it does something else than the reference solution."""
    with tempfile.TemporaryDirectory(prefix="ab-does-") as d:
        command = ready(program, lang, d)
        return next((lines for lines, files, want in expected(task, lang) if does(command, lines, files) != want), None)


def mutants(tasks):
    bad = 0
    def one(job):
        t, l, (f, line, what, program) = job
        if l == "ratchet":
            with tempfile.TemporaryDirectory() as d:
                for g, s in program.items():
                    put(f"{d}/{g}", s)
                if subprocess.run([RATCHET, "ls", f"{d}/main.rat"], capture_output=True).returncode or '"code"' in subprocess.run([RATCHET, "check", f"{d}/main.rat"], capture_output=True, text=True).stdout:
                    return "invalid", False, None
        else:
            try:
                compile(program[f], f, "exec")
            except SyntaxError:
                return "invalid", False, None
        end, silent = fate(t, l, program)
        return end, silent, shows(t, l, program) if end == "survived" else None
    for t in tasks:
        for l in EXT:
            expected(t, l)
            jobs = [(t, l, m) for m in planted(reference(t, l), l)]
            with cf.ThreadPoolExecutor(4) as ex:
                got = list(ex.map(one, jobs))
            n = lambda k: sum(g[0] == k for g in got)
            print(f"{t} {l}: {n('caught')} of {n('caught') + n('survived')} planted bugs caught ({n('caught') / max(1, n('caught') + n('survived')):.0%}), {sum(g[1] for g in got)} of them pass the visible tests; {n('invalid')} don't compile", flush=True)
            for (_, _, (f, line, what, program)), g in zip(jobs, got):
                if g[0] == "survived":
                    print(f"   survived {f}:{line} {what}   {program[f].splitlines()[line - 1].strip()[:110]}", flush=True)
                if g[2]:
                    bad += 1
                    print("      BAD: no hidden test notices it, but this input does:", " / ".join(g[2]), flush=True)
    return bad


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("do", choices=["selftest", "mutants"])
    p.add_argument("--tasks", default=",".join(hidden.TASKS))
    a = p.parse_args()
    sys.exit({"selftest": selftest, "mutants": mutants}[a.do](a.tasks.split(",")))
