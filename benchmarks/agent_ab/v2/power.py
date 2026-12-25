#!/usr/bin/env python3
"""How many runs does the batch need? Fixed before the pilot ran.

usage: power.py table              chance to find a difference, for some pairs of rates and sizes
       power.py pilot [--out DIR]  the same for what the pilot saw, with how unsure those rates are

The test is the one of V2.md: two arms, the same tasks, two-sided at 5%. It is worked out as a
Cochran-Mantel-Haenszel test, which is what a permutation test within tasks comes close to.
Tasks differ in how hard they are: each task's odds are shifted by a normal number (sd 1).
"""
import argparse, collections, json, math, os, random

HERE = os.path.dirname(os.path.abspath(__file__))
TASKS = 6


def significant(tables):
    """tables: per task (failures in A, runs in A, failures in B, runs in B)."""
    diff = var = 0.0
    for a, n, b, m in tables:
        t, f = n + m, a + b
        if t > 1:
            diff += a - n * f / t
            var += n * m * f * (t - f) / (t * t * (t - 1))
    return var > 0 and max(0.0, abs(diff) - 0.5) / math.sqrt(var) > 1.95996     # with continuity correction


def shifted(p, d):
    p = min(max(p, 1e-6), 1 - 1e-6)
    return 1 / (1 + math.exp(-(math.log(p / (1 - p)) + d)))


def hard(p, shifts):
    """Rates for the tasks whose mean is p."""
    lo, hi = -12.0, 12.0
    for _ in range(40):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if sum(shifted(.5, mid + s) for s in shifts) / len(shifts) < p else (lo, mid)
    return [shifted(.5, lo + s) for s in shifts]


def power(p, q, per_arm, r, times=1500):
    n = per_arm // TASKS
    hits = 0
    for _ in range(times):
        shifts = [r.gauss(0, 1) for _ in range(TASKS)]
        draw = lambda x: sum(r.random() < x for _ in range(n))
        hits += significant([(draw(x), n, draw(y), n) for x, y in zip(hard(p, shifts), hard(q, shifts))])
    return hits / times


def needed(p, q, goal, r):
    for per_arm in (18, 24, 30, 36, 42, 48, 54, 60, 66, 72, 78, 84, 90, 102, 120, 138, 150, 180, 210, 240, 300, 420, 600):
        if power(p, q, per_arm, r, 2000) >= goal:
            return str(per_arm)
    return "over 600"


def interval(k, n):
    """Exact 95% interval for a rate (Clopper-Pearson)."""
    tail = lambda p, lo: sum(math.comb(n, i) * p**i * (1 - p)**(n - i) for i in (range(k, n + 1) if lo else range(0, k + 1)))
    def solve(lo):
        a, b = 0.0, 1.0
        for _ in range(50):
            m = (a + b) / 2
            a, b = (m, b) if (tail(m, True) < .025 if lo else tail(m, False) > .025) else (a, m)
        return a
    return (0.0 if k == 0 else solve(True)), (1.0 if k == n else solve(False))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("do", choices=["table", "pilot"])
    p.add_argument("--out", default=f"{HERE}/pilot")
    a = p.parse_args()
    r = random.Random(1)
    if a.do == "table":
        print("| Rates | " + " | ".join(f"{n} per arm" for n in (60, 90, 120, 180)) + " |\n" + "|---" * 5 + "|")
        for x, y in ((.3, .1), (.4, .15), (.3, .15), (.5, .3), (.5, .2), (.6, .4), (.2, .1)):
            print(f"| {x:.0%} against {y:.0%} | " + " | ".join(f"{power(x, y, n, r):.0%}" for n in (60, 90, 120, 180)) + " |")
        return
    rows = json.load(open(f"{a.out}/graded.json"))
    by = collections.defaultdict(list)
    for x in rows:
        by[x["arm"]].append(x)
    for what, f in (("silent bugs", lambda x: x["outcome"] == "silent bug"), ("silent bugs, without tests that the text doesn't settle", lambda x: x.get("settled outcome", x["outcome"]) == "silent bug"), ("failures of any kind", lambda x: x["outcome"] != "right")):
        k = {arm: (sum(map(f, rs)), len(rs)) for arm, rs in by.items()}
        print(f"\n{what}: " + ", ".join(f"{arm} {x} of {n} (95%: {interval(x, n)[0]:.0%} to {interval(x, n)[1]:.0%})" for arm, (x, n) in k.items()))
        for one in ("P+", "P"):
            if one in k and "R" in k:
                p, q = k[one][0] / k[one][1], k["R"][0] / k["R"][1]
                if p == q:
                    print(f"  R against {one}: the same rate, so there is no size that follows from it")
                else:
                    print(f"  R against {one}, if the rates were {q:.0%} and {p:.0%}: {needed(p, q, .8, r)} per arm for 80%, {needed(p, q, .9, r)} for 90%")


if __name__ == "__main__":
    main()
