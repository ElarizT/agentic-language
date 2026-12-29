#!/usr/bin/env python3
"""Does `oopsie diff` show a planted bug? No model.

usage: shown.py [--oopsie PATH] [--n 10] [--seed 0] [--tasks holds,desk] [--missed]

Plants bugs in the reference solutions, one at a time, and keeps those that the hidden tests catch.
  refactoring   the base is the reference solution: is there any difference at all?
  new feature   the base is the program that the agents were given, so there are wanted differences too:
                does the answer list another pair of old and new behavior than for the right solution?
The second is what an agent would have to notice by reading. Whether it does is not measured."""
import argparse, concurrent.futures as cf, glob, os, random, re, shutil, subprocess, sys, tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import grade, hidden


def diff(oopsie, task, base, now):
    with tempfile.TemporaryDirectory(prefix="ab-shown-") as d:
        shutil.copytree(f"{HERE}/tasks/{task}/tests", f"{d}/tests")
        for f, s in base.items():
            grade.put(f"{d}/{f}", s)
        subprocess.run([oopsie, "accept", "main.rat"], cwd=d, capture_output=True)
        for f, s in now.items():
            grade.put(f"{d}/{f}", s)
        r = subprocess.run([oopsie, "diff", "main.rat"], cwd=d, capture_output=True, text=True)
    return r.stdout


def pairs(text):
    """Old and new behavior without the numbers and names of the example."""
    p = re.findall(r"   base: (.*)\n   now:  (.*)", text)
    bare = lambda s: re.sub(r"\b(?!error\b)\w*\d\w*\b", "_", s)
    return {(bare(a), bare(b)) for a, b in p}


def one(a, job):
    task, right, (f, line, what, program) = job
    if grade.fate(task, "ratchet", program)[0] != "caught":
        return None
    same = diff(a.oopsie, task, grade.reference(task, "ratchet"), program)
    new = diff(a.oopsie, task, grade.start(task, "ratchet"), program)
    if "does NOT compile" in same:
        return None
    example = "FAILS" in same
    return task, f"{f}:{line} {what}", example, "   base: " in same, pairs(new) != pairs(right), "no input reached" in new


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--oopsie", default=grade.RATCHET)
    p.add_argument("--n", type=int, default=10, help="planted bugs per task")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--tasks", default=",".join(hidden.TASKS))
    p.add_argument("--missed", action="store_true")
    a = p.parse_args()
    a.oopsie = os.path.abspath(a.oopsie)
    jobs = []
    for t in a.tasks.split(","):
        right = diff(a.oopsie, t, grade.start(t, "ratchet"), grade.reference(t, "ratchet"))
        all_bugs = list(grade.planted(grade.reference(t, "ratchet"), "ratchet"))
        jobs += [(t, right, m) for m in random.Random(a.seed).sample(all_bugs, min(a.n, len(all_bugs)))]
    with cf.ThreadPoolExecutor(4) as ex:
        got = [g for g in ex.map(lambda j: one(a, j), jobs) if g]
    print("task      bugs  example fails  refactoring  new feature")
    for t in a.tasks.split(",") + ["all"]:
        g = [x for x in got if t in (x[0], "all")]
        print(f"{t:9} {len(g):4} {sum(x[2] for x in g):14} {sum(x[2] or x[3] for x in g):12} {sum(x[2] or x[4] for x in g):12}")
    if a.missed:
        for x in got:
            if not x[2] and not (x[3] and x[4]):
                print(f"missed {x[0]} {x[1]}: refactoring {x[3]}, new feature {x[4]}, says that something wasn't reached: {x[5]}")


if __name__ == "__main__":
    main()
