#!/usr/bin/env python3
"""The Python test: runs agents on the twelve tasks in two setups, and decides by the rule in the README.

usage: trial.py plan                               the runs in their order, and both prompts; starts nothing
       trial.py run --approved [--first 4]         costs money. Never starts a run twice, and stops before the cap
       trial.py read --name RUN                    prints a transcript, long steps shortened
       trial.py report                             grades the saved programs, writes graded.json and table.md
"""
import argparse, collections, concurrent.futures as cf, functools, json, os, random, shutil, statistics, sys, threading

sys.dont_write_bytecode = True
import cases, check, gen, rule

sys.path.append(cases.V2)
import grade as g, pilot as v2, same

HERE = gen.HERE
CAP = 6.00              # dollars for everything together
SPARE = 0.30            # kept free for each run under way: its own limit is $0.25, and its last step may pass that
# The `claude` command tells agents to run Python with `-I`, and with that these programs can't start. Both setups get this.
START = "Always start it as `python3 main.py`, never with `-I`: with `-I`, Python doesn't find the program's own modules. "
PYTHON = v2.ARMS["P+"]
GATE = """`pytest`, `mypy` and `hypothesis` are installed.

Read and change the program with `gate`, not in another way:

gate show [FILE | FILE:A-B | FUNCTION]...    lines with their addresses, which stay the same when other lines change
gate edit <<'END'         any number of changes, all or none
@orders 80-82             the lines below replace 80 to 82 (no lines: they are deleted)
@orders 90+               the lines below go in after 90
@prices new               a new file
END
gate try <<'END'          answers of the old and the new program to this input, which is used from then on
gate want 'CONDITION' 'WHY' [ID]...    where the program has to answer differently now
gate kinds [COMMAND]      more examples
gate check                to finish with

After an edit, `gate` runs the tests, and compares the program with the one you were given on many inputs made from the tests. Repair the differences that the task doesn't ask for. For the others, say where they are wanted, as narrowly as you can: gate want "verb == 'price' and any(w[0] == 'tax' for w in before)" 'prices include tax'. If a condition holds for more than a third of all commands, look at the kinds inside, and add the IDs of those that are wanted. A condition is Python with verb, words, line, before (the words of each earlier line), old and new. Give inputs with what is new to `gate try`. Finish when `gate check` says OK."""
ARMS = {"A": {**PYTHON, "tools": START + PYTHON["tools"], "env": {"AB_GATE": "0"}}, "B": {**PYTHON, "tools": START + GATE, "env": {"AB_GATE": "1"}}}
TITLES = {"A": "A: told to compare", "B": "B: `gate`"}
ALL = list(cases.TASKS)


def prompt(task, arm):
    return open(f"{v2.HERE}/prompt.md").read().format(task=open(f"{gen.folders(task)[2]}/task.md").read().strip(), turns=v2.TURNS, **{k: ARMS[arm][k] for k in ("language", "run", "tools")})


def folder(task, arm, work):
    """What the agent finds in its folder: the same in both arms."""
    for f, s in gen.program(task, False).items():
        g.put(f"{work}/{f}", s)
    shutil.copytree(f"{gen.folders(task)[2]}/tests", f"{work}/tests")
    shutil.copy(f"{v2.HERE}/run.sh", f"{work}/tests/run.sh")


# The part that starts an agent and writes down what it does is the one of v2.
v2.ARMS, v2.prompt, v2.folder = ARMS, prompt, folder


def plan(a):
    """In each repetition every task and arm once, in random order. The two arms of a task follow each other, so that
    a stop at the cap leaves pairs."""
    out = []
    for rep in range(1, a.reps + 1):
        r = random.Random(rep)
        for t in r.sample(a.tasks, len(a.tasks)):
            out += [(t, arm, rep) for t, arm in zip((t, t), r.sample("AB", 2))]
    return out


def name(x):
    return "{}-{}-{}".format(*x)


def cost(a, n):
    """Of a run that was started. What isn't known counts as the most it can be."""
    f = f"{a.out}/{n}/run.json"
    d = json.load(open(f))["dollars"] if os.path.exists(f) else None
    return SPARE if d is None else d


def before(a):
    """What the runs cost that were thrown away. It counts towards the cap."""
    old = f"{HERE}/discarded"
    return sum(cost(argparse.Namespace(out=old), n) for n in open(f"{old}/started.txt").read().split()) if a.out == f"{HERE}/runs" else 0


def run(a):
    if not a.approved:
        sys.exit("This starts agents and costs money. It needs --approved, which is only for after the user has said yes")
    if a.total > CAP:
        sys.exit(f"The cap is ${CAP:.2f}")
    os.makedirs(a.out, exist_ok=True)
    book, lock, busy = f"{a.out}/started.txt", threading.Lock(), 0
    started = set(open(book).read().split()) if os.path.exists(book) else set()
    spent = before(a) + sum(cost(a, n) for n in started)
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
        return f"{n}: {r['end']}, {r['turns']} turns, {r['seconds']} s, tokens {r['tokens'] or 'MISSING'}, ${r['dollars']}; all ${spent:.2f}"
    with cf.ThreadPoolExecutor(a.jobs) as ex:
        for s in ex.map(one, plan(a)[:a.first]):
            print(s, flush=True)


# The report

@functools.lru_cache(None)
def steady(task, n):
    """Random inputs on which nothing may change, as tests: the starting program and the reference answer the same."""
    out, make = [], {**gen.GEN, **same.GEN}[task]
    two = [cases.program_folder(task), check.put(f"{TEMP}/{task}", gen.program(task, True))]
    for seed in range(500_000, 500_000 + 30 * n):
        ls, files = make(random.Random(seed))
        x, y = (gen.did(d, ls, files) for d in two)
        if x == y and x[0] == 0:
            out.append(cases.case(f"random input {len(out)}", "", *[("write", files)] * bool(files), cases.run("".join(l + "\n" for l in ls), x[1]), *[("files", x[2])] * bool(files)))
            if len(out) == n:
                break
    return out


def around(task, out):
    """How often the program was changed in another way than with `gate edit`."""
    was, n = gen.program(task, False), 0
    for t in v2.lines(f"{out}/tools.jsonl"):
        now = v2.load(f"{out}/version-{t['before']}")
        n += now != was
        was = v2.load(f"{out}/version-{t['after']}") if t["tool"] == "gate" else now
    return n + (v2.load(f"{out}/program") != was)


def report(a):
    names = [n for n in map(name, plan(a)) if os.path.exists(f"{a.out}/{n}/run.json")]
    tests = {t: (cases.TASKS[t](), check.visible(t), steady(t, a.inputs)) for t in {n.split("-")[0] for n in names}}
    def one(n):
        r, out = json.load(open(f"{a.out}/{n}/run.json")), f"{a.out}/{n}"
        said = [m["says"] for m in v2.lines(f"{out}/transcript.jsonl") if v2.re.search(r"^\W*(NOT )?DONE\b", m.get("says", ""), v2.re.M)]
        r["says"] = said[-1] if said else r["says"]
        program = v2.load(f"{out}/program")
        hidden, seen, old = (g.grade(r["task"], "python", program, x, limit=l) for x, l in zip(tests[r["task"]], (20, 20, 3)))
        r["failed"], r["tests"] = {k: v for k, v in hidden.items() if v}, len(hidden)
        r["visible tests fail"] = [k for k, v in seen.items() if v]
        broken = {k: v for k, v in old.items() if v}
        r["breaks old"], r["breaks old, examples"] = [len(broken), len(old)], dict(list(broken.items())[:3])
        r["outcome"] = v2.outcome(r)
        calls = [t for t in v2.lines(f"{out}/tools.jsonl") if t["tool"] == "gate"]
        if r["arm"] == "B":
            r["gate"] = {**collections.Counter(t["args"].split(" ")[0] for t in calls), "seconds": round(sum(t["ms"] for t in calls) / 1000, 1), "changed in another way": around(r["task"], out),
                         "last check": next((t["exit"] for t in reversed(calls) if t["args"].startswith("check")), None)}
        return r
    with cf.ThreadPoolExecutor(4) as ex:
        rows = list(ex.map(one, names))
    json.dump(rows, open(f"{a.out}/graded.json", "w"), indent=1, ensure_ascii=False)
    text = table(rows)
    open(f"{a.out}/table.md", "w").write(text)
    print(text)


def table(rows):
    verdict, why = rule.decide(rows)
    out = [f"# {verdict}\n", "| | Measured | Needed | Holds |\n|---|---|---|---|"] + [f"| {a} | {b} | {c} | {'yes' if d else '**no**'} |" for a, b, c, d in why]
    by = {arm: [r for r in rows if r["arm"] == arm] for arm in ARMS}
    line = lambda what, f: out.append(f"| {what} | " + " | ".join(f(rs) if rs else "-" for rs in by.values()) + " |")
    known = lambda rs, f: [f(r) for r in rs if r["dollars"] is not None and r["tokens"]]
    mean = lambda f, s: lambda rs: s.format(statistics.mean(known(rs, f))) if known(rs, f) else "**missing**"
    out += ["\n# By setup\n", "| | " + " | ".join(TITLES.values()) + " |\n|---|---|---|"]
    line("Runs", lambda rs: str(len(rs)))
    for k in ("right", "silent bug", "known failure", "out of budget"):
        line(k.capitalize(), lambda rs: str(sum(r["outcome"] == k for r in rs)))
    line("Right by the hidden tests, but a random input shows that something old is broken", lambda rs: str(sum(r["outcome"] == "right" and r["breaks old"][0] > 0 for r in rs)))
    line("No count of tokens or dollars", lambda rs: str(len(rs) - len(known(rs, str))))
    line("Dollars, all", lambda rs: f"${sum(known(rs, lambda r: r['dollars'])):.2f}")
    line("Dollars for a run, mean", mean(lambda r: r["dollars"], "${:.4f}"))
    line("Written tokens, mean", mean(lambda r: r["tokens"]["out"], "{:,.0f}"))
    line("Tokens read, mean", mean(lambda r: r["tokens"]["in"], "{:,.0f}"))
    line("Turns, mean", mean(lambda r: r["turns"], "{:.1f}"))
    line("Seconds, mean", mean(lambda r: r["seconds"], "{:,.0f}"))
    line("Runs that changed the program without `gate`", lambda rs: str(sum(r["gate"]["changed in another way"] > 0 for r in rs)) if rs[0]["arm"] == "B" else "-")
    line("Runs that ended with `gate check` at OK", lambda rs: str(sum(r["gate"]["last check"] == 0 for r in rs)) if rs[0]["arm"] == "B" else "-")
    out += ["\n# By task: right, silent bugs, runs\n", "| | " + " | ".join(TITLES.values()) + " |\n|---|---|---|"]
    for t in dict.fromkeys(r["task"] for r in rows):
        line(t, lambda rs: "{}, {}, {}".format(*(sum(r["task"] == t and (w is None or r["outcome"] == w) for r in rs) for w in ("right", "silent bug", None))))
    out += ["\n# All runs\n", "| Run | Outcome | Hidden tests failed | Turns | Written | Dollars | Seconds |\n|---|---|---|---|---|---|---|"]
    out += [f"| {r['task']} {r['arm']} {r['rep']} | {r['outcome']} | {len(r['failed'])} of {r['tests']} | {r['turns']} | {r['tokens']['out'] if r['tokens'] else '**missing**'} | {r['dollars'] if r['dollars'] is not None else '**missing**'} | {r['seconds']:.0f} |" for r in rows]
    return "\n".join(out) + "\n"


def show(a):
    print("\n".join(map(name, plan(a))))
    for arm in ARMS:
        print(f"\n===== {arm}\n" + prompt("bills", arm))


if __name__ == "__main__":
    import tempfile
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("do", choices=["plan", "run", "report", "read"])
    p.add_argument("--name", help="for read: a run, such as bills-B-2")
    p.add_argument("--reps", type=int, default=rule.REPS), p.add_argument("--jobs", type=int, default=2)
    p.add_argument("--first", type=int, help="start at most the first N of the plan")
    p.add_argument("--total", type=float, default=CAP), p.add_argument("--approved", action="store_true")
    p.add_argument("--inputs", type=int, default=100, help="for report: random inputs on which nothing may change")
    p.add_argument("--tasks", type=lambda s: s.split(","), default=ALL)
    p.add_argument("--model", default="claude-haiku-5-5"), p.add_argument("--claude", default="claude", help="another command in its place, to test this script")
    p.add_argument("--out", default=f"{HERE}/runs")
    a = p.parse_args()
    with tempfile.TemporaryDirectory(prefix="ab-old-") as TEMP:
        {"plan": show, "run": run, "report": report, "read": v2.read}[a.do](a)
