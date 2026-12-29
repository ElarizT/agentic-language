#!/usr/bin/env python3
"""The third pilot: Oopsie with `edit` against Python that compares. The six tasks of pilot 2, the plan is in PILOT3.md.

usage: pilot3.py plan                               the runs in their order, and both prompts; starts nothing
       pilot3.py run --approved [--first 4]         costs money. Never starts a run twice, and stops before the cap
       pilot3.py read --name RUN                    prints a transcript, long steps shortened
       pilot3.py report                             grades the saved programs, writes graded.json and table.md
"""
import argparse, concurrent.futures as cf, glob, json, os, random, re, shutil, statistics, sys, threading

sys.dont_write_bytecode = True
import grade as g, pilot as v2

HERE = g.HERE
CAP = 2.50      # dollars for everything together
SPARE = 0.30    # kept free for each run under way: its own limit is $0.25, and its last step may pass that
START = "Always start it as `python3 main.py`, never with `-I`: with `-I`, Python doesn't find the program's own modules. "
ARMS = {
    "P+": {**v2.ARMS["P+"], "tools": START + v2.ARMS["P+"]["tools"]},
    "O": dict(lang="oopsie", language="Oopsie, which you haven't seen before", run="oopsie run --native main.oopsie",
              tools="Begin with `oopsie spec`: it prints the whole language and how to work on a program. Read the program with `oopsie show main.oopsie` and change it with `oopsie edit main.oopsie`, not in another way."),
}
TITLES = {"P+": "Python that compares", "O": "Oopsie with `edit`"}
old_load = v2.load


def load(path):
    more = {os.path.relpath(f, path): open(f, errors="replace").read() for f in glob.glob(path + "/**/*.oopsie", recursive=True) if os.path.isfile(f)}
    return {**old_load(path), **more}


def prompt(task, arm):
    return open(f"{HERE}/prompt.md").read().format(task=open(f"{HERE}/tasks/{task}/task.md").read().strip(), turns=v2.TURNS, **{k: ARMS[arm][k] for k in ("language", "run", "tools")})


def to_oopsie(program):
    return {re.sub(r"\.rat$", ".oopsie", f): re.sub(r'^(use ".*)\.rat"', r'\1.oopsie"', s, flags=re.M) for f, s in program.items()}


def to_rat(program):
    """The grader knows the old name."""
    return {re.sub(r"\.oopsie$", ".rat", f): re.sub(r'^(\s*use ".*)\.oopsie"', r'\1.rat"', s, flags=re.M) for f, s in program.items()}


def folder(task, arm, work):
    start = g.start(task, "python") if arm == "P+" else to_oopsie(g.start(task, "ratchet"))
    for f, s in start.items():
        g.put(f"{work}/{f}", s)
    shutil.copytree(f"{HERE}/tasks/{task}/tests", f"{work}/tests")
    shutil.copy(f"{HERE}/run.sh", f"{work}/tests/run.sh")


# The part that starts an agent and writes down what it does is the one of pilot 2.
g.EXT["oopsie"] = ".oopsie"
v2.ARMS, v2.prompt, v2.folder, v2.load = ARMS, prompt, folder, load


def plan(a):
    """The two arms of a task follow each other, so that a stop at the cap leaves pairs."""
    out = []
    for rep in range(1, a.reps + 1):
        r = random.Random(100 + rep)
        for t in r.sample(list(g.hidden.TASKS), len(g.hidden.TASKS)):
            out += [(t, arm, rep) for arm in r.sample(list(ARMS), 2)]
    return out


def name(x):
    return "{}-{}-{}".format(*x)


def cost(a, n):
    """Of a run that was started. What isn't known counts as the most it can be."""
    f = f"{a.out}/{n}/run.json"
    d = json.load(open(f))["dollars"] if os.path.exists(f) else None
    return SPARE if d is None else d


def run(a):
    if not a.approved:
        sys.exit("This starts agents and costs money. It needs --approved, which is only for after the user has said yes")
    if a.total > CAP:
        sys.exit(f"The cap is ${CAP:.2f}")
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
            open(book, "a").write(n + "\n")         # before it starts, so that no run is ever paid for twice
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
    """How often the program was changed in another way than with `oopsie edit` or `patch`."""
    was, n = to_oopsie(g.start(task, "ratchet")), 0
    for t in v2.lines(f"{out}/tools.jsonl"):
        now = load(f"{out}/version-{t['before']}")
        n += now != was
        was = load(f"{out}/version-{t['after']}")
    return n + (load(f"{out}/program") != was)


def report(a):
    names = [n for n in map(name, plan(a)) if os.path.exists(f"{a.out}/{n}/run.json")]
    def one(n):
        d = f"{a.out}/{n}"
        r = json.load(open(f"{d}/run.json"))
        said = [m["says"] for m in v2.lines(f"{d}/transcript.jsonl") if re.search(r"^\W*(NOT )?DONE\b", m.get("says", ""), re.M)]
        r["says"] = said[-1] if said else r["says"]
        lang, program = ("python", load(f"{d}/program")) if r["arm"] == "P+" else ("ratchet", to_rat(load(f"{d}/program")))
        r["failed"] = {k: v for k, v in g.grade(r["task"], lang, program).items() if v}
        r["visible tests fail"] = [k for k, v in g.grade(r["task"], lang, program, g.visible(r["task"])).items() if v]
        broken = [k for k, v in g.grade(r["task"], lang, program, v2.old_inputs(r["task"]), limit=3).items() if v]
        r["old tests failed"] = [k for k in r["failed"] if k in v2.old_tests(r["task"])]
        r["old inputs changed"] = len(broken)
        r["outcome"] = v2.outcome(r)
        if r["arm"] == "O":
            calls = [t for t in v2.lines(f"{d}/tools.jsonl") if t["patch"]]
            answers = [open(f"{d}/patch-{t['patch']}.out", errors="replace").read() for t in calls]
            r["edits"] = {"sent": len(calls), "not applied": sum("NOT applied" in x or '"usage"' in x for x in answers), "did not compile": sum("does NOT compile" in x for x in answers),
                          "bytes sent": sum(os.path.getsize(f"{d}/patch-{t['patch']}") for t in calls), "bytes back": sum(map(len, answers)), "seconds": round(sum(t["ms"] for t in calls) / 1000, 1)}
            r["changed in another way"] = around(r["task"], d)
        return r
    with cf.ThreadPoolExecutor(4) as ex:
        list(ex.map(lambda t: (v2.old_tests(t), v2.old_inputs(t)), g.hidden.TASKS))
        rows = list(ex.map(one, names))
    json.dump(rows, open(f"{a.out}/graded.json", "w"), indent=1, ensure_ascii=False)
    out = ["| | " + " | ".join(TITLES.values()) + " |", "|---" * 3 + "|"]
    arm = {k: [r for r in rows if r["arm"] == k] for k in ARMS}
    line = lambda what, f: out.append(f"| {what} | " + " | ".join(f(arm[k]) if arm[k] else "-" for k in ARMS) + " |")
    of = lambda what: lambda rs: f"{sum(r['outcome'] == what for r in rs)} of {len(rs)}"
    for w in ("right", "silent bug", "known failure", "out of budget"):
        line(w.capitalize(), of(w))
    line("Something old broken", lambda rs: f"{sum(bool(r['old tests failed'] or r['old inputs changed']) for r in rs)} of {len(rs)}")
    paid = lambda rs: sum(r["dollars"] or SPARE for r in rs)
    line("Dollars per right program", lambda rs: f"${paid(rs) / max(1, sum(r['outcome'] == 'right' for r in rs)):.3f}")
    line("Dollars per run", lambda rs: f"${paid(rs) / len(rs):.4f}")
    mean = lambda f: lambda rs: f"{statistics.mean([f(r) for r in rs if r['tokens']] or [0]):,.1f}"
    line("Turns", mean(lambda r: r["turns"]))
    line("Tokens written", mean(lambda r: r["tokens"]["out"]))
    line("Tokens read", mean(lambda r: r["tokens"]["in"]))
    line("Seconds", mean(lambda r: r["seconds"]))
    line("No token count", lambda rs: str(sum(not r["tokens"] for r in rs)))
    out += ["", "| Run | Outcome | Dollars | Turns | Written | Hidden tests failed | Old inputs changed | Edits: sent, not applied, not compiling |", "|---" * 8 + "|"]
    for r in rows:
        e = r.get("edits")
        out.append(f"| {r['task']} {r['arm']} {r['rep']} | {r['outcome']} | {r['dollars']} | {r['turns']} | {(r['tokens'] or {}).get('out', 'missing')} | {', '.join(r['failed']) or '-'} | {r['old inputs changed']} | " + (f"{e['sent']}, {e['not applied']}, {e['did not compile']}" if e else "-") + " |")
    open(f"{a.out}/table.md", "w").write("\n".join(out) + "\n")
    print("\n".join(out))


def show(a):
    for x in plan(a):
        print(name(x))
    for arm in ARMS:
        print(f"\n===== {arm}\n" + prompt("stock", arm))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("do", choices=["plan", "run", "report", "read"])
    p.add_argument("--name"), p.add_argument("--reps", type=int, default=2), p.add_argument("--jobs", type=int, default=3)
    p.add_argument("--first", type=int, default=24, help="start at most the first N of the plan")
    p.add_argument("--total", type=float, default=CAP), p.add_argument("--approved", action="store_true")
    p.add_argument("--before", type=float, default=0, help="what discarded runs cost: it counts towards the cap")
    p.add_argument("--model", default="claude-haiku-5-5"), p.add_argument("--claude", default="claude", help="another command in its place, to test this script")
    p.add_argument("--out", default=f"{HERE}/pilot3")
    a = p.parse_args()
    {"plan": show, "run": run, "report": report, "read": v2.read}[a.do](a)
