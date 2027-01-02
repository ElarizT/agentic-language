#!/usr/bin/env python3
"""Pilot 4: blind holdout test of Oopsie with `edit` against Python that compares on 5 fresh v3 tasks.

The pre-registered plan and decision criteria are in PILOT4.md.

usage: pilot4.py plan                               the 30 runs in their order, and both prompts; starts nothing
       pilot4.py selftest                           verifies starters, jail grading, and cap/approval guards; no model
       pilot4.py run --approved [--first 4]         costs money. Never starts a run twice, and stops before the cap
       pilot4.py read --name RUN                    prints a transcript, long steps shortened
       pilot4.py report                             grades the saved programs, writes graded.json and table.md
"""
import argparse, concurrent.futures as cf, functools, glob, json, os, random, re, shutil, statistics, subprocess, sys, tempfile, threading

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cases, check, gen

sys.path.append(cases.V2)
import grade as g, pilot as v2, same

TASKS = ("rooms", "league", "sheet", "query", "wrap")
CAP = 2.50      # hard dollar cap for everything together
SPARE = 0.30    # kept free for each run under way: its own limit is $0.25, and its last step may pass that
START = "Always start it as `python3 main.py`, never with `-I`: with `-I`, Python doesn't find the program's own modules. "
ARMS = {
    "P+": {**v2.ARMS["P+"], "tools": START + v2.ARMS["P+"]["tools"]},
    "O": dict(
        lang="oopsie",
        language="Oopsie, which you haven't seen before",
        run="oopsie run --native main.oopsie",
        tools="Begin with `oopsie spec`: it prints the whole language and how to work on a program. Read the program with `oopsie show main.oopsie` and change it with `oopsie edit main.oopsie`, not in another way.",
    ),
}
TITLES = {"P+": "Python that compares", "O": "Oopsie with `edit`"}
old_load = v2.load


def load(path):
    more = {os.path.relpath(f, path): open(f, errors="replace").read() for f in glob.glob(path + "/**/*.oopsie", recursive=True) if os.path.isfile(f)}
    return {**old_load(path), **more}


def start_oopsie(task):
    d = f"{HERE}/tasks/{task}/oopsie"
    return {f: open(f"{d}/{f}").read() for f in sorted(os.listdir(d)) if f.endswith(".oopsie")}


def to_rat(program):
    """The grader knows the old name."""
    return {re.sub(r"\.oopsie$", ".rat", f): re.sub(r'^(\s*use ".*)\.oopsie"', r'\1.rat"', s, flags=re.M) for f, s in program.items()}


def prompt(task, arm):
    return open(f"{v2.HERE}/prompt.md").read().format(
        task=open(f"{HERE}/tasks/{task}/task.md").read().strip(),
        turns=v2.TURNS,
        **{k: ARMS[arm][k] for k in ("language", "run", "tools")},
    )


def folder(task, arm, work):
    start = gen.program(task, False) if arm == "P+" else start_oopsie(task)
    for f, s in start.items():
        g.put(f"{work}/{f}", s)
    shutil.copytree(f"{HERE}/tasks/{task}/tests", f"{work}/tests")
    shutil.copy(f"{v2.HERE}/run.sh", f"{work}/tests/run.sh")


g.EXT["oopsie"] = ".oopsie"
v2.ARMS, v2.prompt, v2.folder, v2.load = ARMS, prompt, folder, load


def plan(a):
    """Paired order per repetition: the two arms of a task follow each other, so any stop leaves balanced pairs."""
    out = []
    for rep in range(1, a.reps + 1):
        r = random.Random(400 + rep)
        for t in r.sample(list(a.tasks), len(a.tasks)):
            out += [(t, arm, rep) for arm in r.sample(list(ARMS), 2)]
    return out


def name(x):
    return "{}-{}-{}".format(*x)


def cost(a, n):
    """Of a run that was started. What isn't known counts as the most it can be."""
    f = f"{a.out}/{n}/run.json"
    d = json.load(open(f))["dollars"] if os.path.exists(f) else None
    return SPARE if d is None else d


def check_jail_tools():
    """Verify P+ tooling (python3, pytest, mypy, hypothesis) and O tooling/isolation inside jail.sh."""
    jail = f"{os.path.dirname(v2.HERE)}/jail.sh"
    with tempfile.TemporaryDirectory(prefix="pilot4-tools-") as d:
        work, log, tmp = f"{d}/work", f"{d}/log", f"{d}/tmp"
        for p in (work, log, tmp):
            os.mkdir(p)
        base_env = {k: v for k, v in os.environ.items() if k != "AB_INSIDE"}
        py_env = {**base_env, "AB_LANG": "python", "AB_WORK": work, "AB_LOG": log, "AB_TMP": tmp, "AB_FOLDER": "1"}
        r = subprocess.run(
            [jail, "python3 --version && pytest --version && mypy --version && python3 -c 'import hypothesis'"],
            env=py_env, capture_output=True, text=True, timeout=30,
        )
        if r.returncode != 0:
            raise RuntimeError(f"P+ jail tooling check failed (exit {r.returncode}): {r.stdout}{r.stderr}")
        oo_env = {**base_env, "AB_LANG": "oopsie", "AB_WORK": work, "AB_LOG": log, "AB_TMP": tmp, "AB_RATCHET": v2.RATCHET, "AB_FOLDER": "1"}
        r2 = subprocess.run(
            [jail, "oopsie spec >/dev/null && ! python3 --version >/dev/null 2>&1 && ! pytest --version >/dev/null 2>&1 && ! mypy --version >/dev/null 2>&1"],
            env=oo_env, capture_output=True, text=True, timeout=30,
        )
        if r2.returncode != 0:
            raise RuntimeError(f"O jail tooling/isolation check failed (exit {r2.returncode}): {r2.stdout}{r2.stderr}")


def run(a):
    if not a.approved:
        sys.exit("This starts agents and costs money. It needs --approved, which is only for after the user has said yes")
    if a.total > CAP:
        sys.exit(f"The cap is ${CAP:.2f}")
    check_jail_tools()
    os.makedirs(a.out, exist_ok=True)
    book, lock, busy = f"{a.out}/started.txt", threading.Lock(), 0
    started = set(open(book).read().split()) if os.path.exists(book) else set()
    spent = a.before + sum(cost(a, n) for n in started)

    def one(x):
        nonlocal spent, busy
        n = name(x)
        with lock:
            if n in started:
                return f"{n}: started before, not again"
            if spent + (busy + 1) * SPARE > a.total:
                return f"{n}: NOT STARTED, the total of ${a.total} could be passed"
            open(book, "a").write(n + "\n")  # before it starts, so no run is ever paid for twice
            started.add(n)
            busy += 1
        try:
            r = v2.agent(*x, a)
        finally:
            with lock:
                busy -= 1
                spent += cost(a, n)
        return f"{n}: {r['end']}, {r['turns']} turns, {r['seconds']} s, tokens {r['tokens'] or 'MISSING'}, ${r['dollars']}, never ended: {len(r['never ended'])}; all ${spent:.2f}"

    with cf.ThreadPoolExecutor(a.jobs) as ex:
        for s in ex.map(one, plan(a)[:a.first]):
            print(s, flush=True)


def around(task, out):
    """How often the program was changed in another way than with `oopsie edit`."""
    was, n = start_oopsie(task), 0
    for t in v2.lines(f"{out}/tools.jsonl"):
        now = load(f"{out}/version-{t['before']}")
        n += now != was
        was = load(f"{out}/version-{t['after']}")
    return n + (load(f"{out}/program") != was)


@functools.lru_cache(None)
def steady(task, n):
    """Random inputs on which nothing may change: starting program and reference answer the same."""
    out, make = [], gen.GEN[task]
    with tempfile.TemporaryDirectory(prefix="ab-steady-") as d:
        two = [cases.program_folder(task), check.put(f"{d}/{task}", gen.program(task, True))]
        for seed in range(500_000, 500_000 + 30 * n):
            ls, files = make(random.Random(seed))
            x, y = (gen.did(folder_path, ls, files) for folder_path in two)
            if x == y and x[0] == 0:
                out.append(cases.case(
                    f"random input {len(out)}", "",
                    *[("write", files)] * bool(files),
                    cases.run("".join(l + "\n" for l in ls), x[1]),
                    *[("files", x[2])] * bool(files),
                ))
                if len(out) == n:
                    break
    return out


def hit_100k_step(r):
    """Heuristic check for the >100K-token prompt pricing step based on average prompt size per turn."""
    toks = r.get("tokens") or {}
    if not toks:
        return False
    return toks.get("in", 0) / max(1, r.get("turns", 1)) >= 80_000


def report(a):
    names = [n for n in map(name, plan(a)) if os.path.exists(f"{a.out}/{n}/run.json")]
    tests = {t: (cases.TASKS[t](), check.visible(t), steady(t, a.inputs)) for t in {n.split("-")[0] for n in names}}

    def one(n):
        d = f"{a.out}/{n}"
        r = json.load(open(f"{d}/run.json"))
        said = [m["says"] for m in v2.lines(f"{d}/transcript.jsonl") if re.search(r"^\W*(NOT )?DONE\b", m.get("says", ""), re.M)]
        r["says"] = said[-1] if said else r["says"]
        lang, program = ("python", load(f"{d}/program")) if r["arm"] == "P+" else ("ratchet", to_rat(load(f"{d}/program")))
        hidden, vis, old = (g.grade(r["task"], lang, program, x, limit=lim) for x, lim in zip(tests[r["task"]], (20, 20, 3)))
        r["failed"] = {k: v for k, v in hidden.items() if v}
        r["visible tests fail"] = [k for k, v in vis.items() if v]
        broken = {k: v for k, v in old.items() if v}
        r["old inputs changed"] = len(broken)
        r["outcome"] = v2.outcome(r)
        r["over_100k_step"] = hit_100k_step(r)
        if r["arm"] == "O":
            calls = [t for t in v2.lines(f"{d}/tools.jsonl") if t["patch"]]
            answers = [open(f"{d}/patch-{t['patch']}.out", errors="replace").read() for t in calls]
            r["edits"] = {
                "sent": len(calls),
                "not applied": sum("NOT applied" in x or '"usage"' in x for x in answers),
                "did not compile": sum("does NOT compile" in x for x in answers),
                "bytes sent": sum(os.path.getsize(f"{d}/patch-{t['patch']}") for t in calls),
                "bytes back": sum(map(len, answers)),
                "seconds": round(sum(t["ms"] for t in calls) / 1000, 1),
            }
            r["changed in another way"] = around(r["task"], d)
        return r

    with cf.ThreadPoolExecutor(4) as ex:
        rows = list(ex.map(one, names))
    json.dump(rows, open(f"{a.out}/graded.json", "w"), indent=1, ensure_ascii=False)
    out = ["| | " + " | ".join(TITLES.values()) + " |", "|---" * 3 + "|"]
    arm = {k: [r for r in rows if r["arm"] == k] for k in ARMS}
    line = lambda what, f: out.append(f"| {what} | " + " | ".join(f(arm[k]) if arm[k] else "-" for k in ARMS) + " |")
    of = lambda what: lambda rs: f"{sum(r['outcome'] == what for r in rs)} of {len(rs)}"
    for w in ("right", "silent bug", "known failure", "out of budget"):
        line(w.capitalize(), of(w))
    line("Something old broken", lambda rs: f"{sum(bool(r['old inputs changed']) for r in rs)} of {len(rs)}")
    line("Runs hitting >100K-token step", lambda rs: f"{sum(bool(r['over_100k_step']) for r in rs)} of {len(rs)}")
    paid = lambda rs: sum(r["dollars"] or SPARE for r in rs)
    line("Dollars per right program", lambda rs: f"${paid(rs) / max(1, sum(r['outcome'] == 'right' for r in rs)):.3f}")
    line("Dollars per run", lambda rs: f"${paid(rs) / len(rs):.4f}")
    mean = lambda f: lambda rs: f"{statistics.mean([f(r) for r in rs if r['tokens']] or [0]):,.1f}"
    line("Turns", mean(lambda r: r["turns"]))
    line("Tokens written", mean(lambda r: r["tokens"]["out"]))
    line("Tokens read", mean(lambda r: r["tokens"]["in"]))
    line("Seconds", mean(lambda r: r["seconds"]))
    line("No token count", lambda rs: str(sum(not r["tokens"] for r in rs)))
    out += ["", "| Run | Outcome | Dollars | Turns | Written | >100K | Hidden tests failed | Old inputs changed | Edits: sent, not applied, not compiling |", "|---" * 9 + "|"]
    for r in rows:
        e = r.get("edits")
        out.append(
            f"| {r['task']} {r['arm']} {r['rep']} | {r['outcome']} | {r['dollars']} | {r['turns']} | "
            f"{(r['tokens'] or {}).get('out', 'missing')} | {'yes' if r['over_100k_step'] else 'no'} | "
            f"{', '.join(r['failed']) or '-'} | {r['old inputs changed']} | "
            + (f"{e['sent']}, {e['not applied']}, {e['did not compile']}" if e else "-")
            + " |"
        )
    open(f"{a.out}/table.md", "w").write("\n".join(out) + "\n")
    print("\n".join(out))


def show(a):
    runs = plan(a)
    print(f"Total runs: {len(runs)} (cap ${CAP:.2f}, spare ${SPARE:.2f}/active, first-pause 4)")
    for i, x in enumerate(runs, 1):
        print(f"{i:2d}. {name(x)}")
    for arm in ARMS:
        print(f"\n===== {arm}\n" + prompt("rooms", arm))


def selftest(a):
    """Zero-cost self-test: verifies starters in the jail, hidden tests, and cap/approval guards without running any model."""
    assert len(plan(a)) == 30, f"expected 30 runs, got {len(plan(a))}"
    # Verify paired order: every consecutive pair shares (task, rep) with both arms.
    runs = plan(a)
    for i in range(0, len(runs), 2):
        (t1, a1, r1), (t2, a2, r2) = runs[i], runs[i + 1]
        assert t1 == t2 and r1 == r2 and {a1, a2} == {"P+", "O"}, f"unpaired at {i}: {runs[i:i+2]}"
    print("1. Plan order: 30 runs in 15 matched (P+, O) pairs OK")

    # Verify all 5 starters in both arms inside the jail (visible pass, hidden fail).
    for t in TASKS:
        vis = check.visible(t)
        hid = cases.TASKS[t]()
        py_vis = {k: v for k, v in g.grade(t, "python", gen.program(t, False), vis).items() if v}
        assert not py_vis, f"{t} python starter failed visible: {py_vis}"
        oo_vis = {k: v for k, v in g.grade(t, "ratchet", to_rat(start_oopsie(t)), vis).items() if v}
        assert not oo_vis, f"{t} oopsie starter failed visible: {oo_vis}"
        oo_hid = {k: v for k, v in g.grade(t, "ratchet", to_rat(start_oopsie(t)), hid).items() if v}
        assert oo_hid, f"{t} oopsie starter unexpectedly passed all hidden tests"
        print(f"2. {t}: python & oopsie starters pass all {len(vis)} visible tests in jail; oopsie fails {len(oo_hid)}/{len(hid)} hidden tests OK")

    # Verify approval guard, cap guard, and no-double-start using a dummy stub.
    with tempfile.TemporaryDirectory(prefix="pilot4-test-") as d:
        p = subprocess.run([sys.executable, __file__, "run", "--out", d], capture_output=True, text=True)
        assert p.returncode != 0 and "--approved" in p.stderr, f"missing --approved guard: {p.returncode} {p.stderr}"
        p = subprocess.run([sys.executable, __file__, "run", "--approved", "--total", "2.51", "--out", d], capture_output=True, text=True)
        assert p.returncode != 0 and "$2.50" in p.stderr, f"missing cap guard: {p.returncode} {p.stderr}"

        stub = f"{d}/fake-claude"
        open(stub, "w").write(
            "#!/usr/bin/env python3\n"
            "import json\n"
            "print(json.dumps({'type':'system','subtype':'init','tools':['Bash'],'mcp_servers':[]}))\n"
            "print(json.dumps({'type':'result','subtype':'success','result':'DONE','num_turns':1,'total_cost_usd':0.05,'usage':{'input_tokens':100,'cache_creation_input_tokens':0,'cache_read_input_tokens':0,'output_tokens':10}}))\n"
        )
        os.chmod(stub, 0o755)
        out_dir = f"{d}/runs"
        p = subprocess.run(
            [sys.executable, __file__, "run", "--approved", "--first", "4", "--jobs", "2", "--total", "0.70", "--claude", stub, "--out", out_dir],
            capture_output=True, text=True,
        )
        assert p.returncode == 0, f"stub run failed: {p.stdout} {p.stderr}"
        started = open(f"{out_dir}/started.txt").read().split()
        # With total=$0.70, spare=$0.30, jobs=2, each run costs $0.05 -> all 4 should start safely (0.05*3 + 0.30 = 0.45 <= 0.70).
        assert len(started) == 4, f"expected 4 started, got {started}: {p.stdout}"
        # Re-running must never start the same 4 runs twice.
        p2 = subprocess.run(
            [sys.executable, __file__, "run", "--approved", "--first", "4", "--jobs", "2", "--total", "0.70", "--claude", stub, "--out", out_dir],
            capture_output=True, text=True,
        )
        assert p2.returncode == 0 and p2.stdout.count("started before, not again") == 4, f"double-start check failed: {p2.stdout}"
        # Tight cap: with $0.20 already spent + $0.30 spare = $0.50, a $0.45 cap must refuse new runs.
        p3 = subprocess.run(
            [sys.executable, __file__, "run", "--approved", "--first", "6", "--jobs", "1", "--total", "0.45", "--claude", stub, "--out", out_dir],
            capture_output=True, text=True,
        )
        assert p3.returncode == 0 and p3.stdout.count("NOT STARTED") == 2, f"cap refusal failed: {p3.stdout}"
        print("3. Approval guard, $2.50 cap, reserve enforcement, and no-double-start OK")

    check_jail_tools()
    print("4. P+ jail tooling (python3, pytest, mypy, hypothesis) and O isolation OK")
    print("ALL SELFTESTS PASSED")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("do", choices=["plan", "selftest", "run", "report", "read"])
    p.add_argument("--name")
    p.add_argument("--tasks", default=",".join(TASKS))
    p.add_argument("--reps", type=int, default=3)
    p.add_argument("--jobs", type=int, default=2)
    p.add_argument("--first", type=int, default=30, help="start at most the first N of the plan (use 4 for initial harness check)")
    p.add_argument("--total", type=float, default=CAP)
    p.add_argument("--approved", action="store_true")
    p.add_argument("--before", type=float, default=0, help="what discarded runs cost: it counts towards the cap")
    p.add_argument("--inputs", type=int, default=200, help="random unchanged inputs per task for grading")
    p.add_argument("--model", default="claude-sonnet-5-6")
    p.add_argument("--claude", default="claude", help="another command in its place, to test this script")
    p.add_argument("--out", default=f"{HERE}/pilot4")
    a = p.parse_args()
    a.tasks = tuple(a.tasks.split(","))
    {"plan": show, "selftest": selftest, "run": run, "report": report, "read": v2.read}[a.do](a)
