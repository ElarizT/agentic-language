#!/usr/bin/env python3
"""Checks the tasks and their hidden tests, without a model.

usage: check.py visible                          writes the outputs of the visible tests from the starting programs
       check.py tasks   [--tasks returns,rooms]  rules 1, 2, 4 and 5 of the README
       check.py planted [--tasks returns,rooms]  rule 6: one planted bug at a time in the reference solutions
"""
import argparse, concurrent.futures as cf, glob, os, random, subprocess, sys, tempfile

sys.dont_write_bytecode = True
import cases, gen

sys.path.append(cases.V2)
import grade as g


def visible(task):
    """The tests that agents see, in the form of the hidden ones."""
    out = []
    for d in sorted(glob.glob(f"{gen.folders(task)[2]}/tests/*/")):
        tree = lambda x: {os.path.relpath(f, d + x): open(f, newline="").read() for f in glob.glob(d + x + "/**", recursive=True) if os.path.isfile(f)}
        steps = [("write", tree("before"))] if os.path.exists(d + "before") else []
        steps.append(("run", open(d + "in", newline="").read(), open(d + "out", newline="").read()))
        out.append(cases.Case(os.path.basename(d[:-1]), "visible", "", steps + ([("files", tree("after"))] if os.path.exists(d + "after") else [])))
    return out


def put(folder, program):
    os.makedirs(folder, exist_ok=True)
    for f, s in program.items():
        open(f"{folder}/{f}", "w").write(s)
    return folder


def write_visible():
    for t in gen.MODELS:
        with tempfile.TemporaryDirectory() as d:
            put(d, gen.program(t, False))
            for w in glob.glob(f"{gen.HERE}/tasks/{t}/tests/*/"):
                have = {os.path.relpath(f, w + "before"): open(f, newline="").read() for f in glob.glob(w + "before/**", recursive=True) if os.path.isfile(f)}
                end, out, left = gen.did(d, open(w + "in", newline="").read().split("\n")[:-1], have)
                assert end == 0, w
                open(w + "out", "w", newline="").write(out)
                for f, s in left.items() if have else ():
                    os.makedirs(os.path.dirname(f"{w}after/{f}"), exist_ok=True)
                    open(f"{w}after/{f}", "w", newline="").write(s)


def tasks(names):
    bad = 0
    def say(ok, *what):
        nonlocal bad
        bad += not ok
        print("ok " if ok else "BAD", *what, flush=True)
    ready = {t: cases.TASKS[t]() for t in names}
    def one(t):
        text, hidden, seen = open(f"{gen.folders(t)[2]}/task.md").read(), ready[t], visible(t)
        runs = {(k, w): g.grade(t, "python", gen.program(t, k == "reference"), x) for k in ("start", "reference") for w, x in (("hidden", hidden), ("visible", seen))}
        return t, text, hidden, seen, runs
    with cf.ThreadPoolExecutor(4) as ex:
        for t, text, hidden, seen, runs in ex.map(one, names):
            lost = [c.name for c in hidden if c.cites not in text]
            say(not lost, t, f"each of the {len(hidden)} hidden tests cites a sentence of the task", lost or "")
            shown = text + "".join(s[1] + s[2] for c in seen for s in c.steps if s[0] == "run")
            told = [c.name for c in hidden if any(s[0] == "run" and s[1].count("\n") > 2 and s[1] in shown for s in c.steps)]
            say(not told, t, "nothing that an agent sees holds the input of a hidden test", told or "")
            fails = {(k, w): {a: b for a, b in r.items() if b} for (k, w), r in runs.items()}
            say(not fails["reference", "hidden"], t, "the reference passes all hidden tests", *[f"\n      {a}: {b}" for a, b in fails["reference", "hidden"].items()])
            still = [c.name for c in hidden if c.name not in fails["start", "hidden"]]
            say(len(still) < len(hidden) and "what there was before" not in fails["start", "hidden"], t, f"the starting program fails {len(fails['start', 'hidden'])} of {len(hidden)}; it passes:", ", ".join(still))
            say(not fails["reference", "visible"] and not fails["start", "visible"], t, f"both pass the {len(seen)} visible tests", {**fails["reference", "visible"], **fails["start", "visible"]} or "")
    return bad


def fate(job):
    """What happens to a planted bug: (does it compile, does a hidden test notice it, a visible one, a random input that shows it)."""
    t, (f, line, what, program), ref, seeds = job
    try:
        compile(program[f], f, "exec")
    except SyntaxError:
        return None
    with tempfile.TemporaryDirectory(prefix="ab-bug-") as d:
        put(d, program)
        def right(tests):
            for c in tests:
                have = {}
                for s in c.steps:
                    if s[0] == "write":
                        have.update(s[1])
                    elif s[0] == "run":
                        end, out, have = gen.did(d, s[1].split("\n")[:-1], have, 3 if not c.name.startswith("fast") else 20)
                        if out != s[2]:
                            return False
                    elif any(have.get(k) != v for k, v in s[1].items()):
                        return False
            return True
        hidden, seen = not right(TESTS[t][0]), not right(TESTS[t][1])
        other = None
        if not hidden:
            for seed in range(seeds):
                lines, files = gen.GEN[t](random.Random(seed))
                if gen.did(d, lines, files, 2) != gen.did(ref, lines, files, 2):
                    other = lines, files
                    break
    return hidden, seen, other


TESTS = {}


def planted(names):
    bad = 0
    with tempfile.TemporaryDirectory(prefix="ab-ref-") as d:
        for t in names:
            TESTS[t] = cases.TASKS[t](), visible(t)
            put(f"{d}/{t}", gen.program(t, True))
        with cf.ProcessPoolExecutor(os.cpu_count()) as ex:
            for t in names:
                bugs = list(g.planted(gen.program(t, True), "python"))
                got = list(ex.map(fate, [(t, b, f"{d}/{t}", 250) for b in bugs], chunksize=2))
                real = [(b, x) for b, x in zip(bugs, got) if x and (x[0] or x[2])]
                print(f"{t}: {sum(x[0] for _, x in real)} of {len(real)} planted bugs noticed by the hidden tests, {sum(x[0] and not x[1] for _, x in real)} of them pass the visible ones; {sum(bool(x) and not x[0] and not x[2] for x in got)} change nothing that 250 random inputs show", flush=True)
                for (f, line, what, program), (hidden, _, other) in real:
                    if not hidden:
                        bad += 1
                        print(f"  BAD: not noticed: {f}:{line} {what}   {program[f].splitlines()[line - 1].strip()[:100]}\n       {' / '.join(other[0])[:600]}", flush=True)
    return bad


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("do", choices=["visible", "tasks", "planted"])
    p.add_argument("--tasks", default=",".join(cases.TASKS))
    a = p.parse_args()
    sys.exit(write_visible() if a.do == "visible" else {"tasks": tasks, "planted": planted}[a.do](a.tasks.split(",")) > 0)
