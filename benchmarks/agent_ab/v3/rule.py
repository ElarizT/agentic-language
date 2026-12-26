#!/usr/bin/env python3
"""The go/no-go rule of the README, as code. Fixed before any agent has run.

usage: rule.py power        how likely is GO, for some guesses of what is true? Asks no model
"""
import collections, random, sys

TASKS, REPS = 12, 4
DOLLARS, DOLLARS_HIGH = 0.90, 1.00      # B / A, per right program; and the upper end of its 95% interval
WRITTEN = 0.85                          # B / A, written tokens (thinking is part of them) per right program
SILENT, FEWER = 0.5, 4                  # silent bugs of B: at most this share of A's, and at least so many fewer
PAIRS = 44                              # of 48. With fewer there is no decision, and that is no GO


def pairs(rows):
    """Only runs that have a partner: the same task and repetition in the other arm, both with a count of tokens and dollars."""
    by = {(r["task"], r["rep"], r["arm"]): r for r in rows if r["dollars"] is not None and r["tokens"]}
    keys = sorted({k[:2] for k in by if (*k[:2], "A") in by and (*k[:2], "B") in by})
    return {arm: [by[(*k, arm)] for k in keys] for arm in "AB"}


def each(rs, f):
    """All that the runs of an arm took, failed ones too, divided by its right programs."""
    n = sum(r["outcome"] == "right" for r in rs)
    return sum(map(f, rs)) / n if n else float("inf")


def ratio(two, f):
    a, b = each(two["A"], f), each(two["B"], f)
    return b / a if a < float("inf") else 0.0 if b < a else 1.0


def interval(two, f, times=2000):
    """95% interval of the ratio: runs are drawn again within each task and arm."""
    r, cells, got = random.Random(1), collections.defaultdict(list), []
    for arm, rs in two.items():
        for x in rs:
            cells[arm, x["task"]].append(x)
    for _ in range(times):
        draw = {"A": [], "B": []}
        for (arm, _), xs in cells.items():
            draw[arm] += r.choices(xs, k=len(xs))
        got.append(ratio(draw, f))
    got.sort()
    return got[int(times * .025)], got[int(times * .975) - 1]


def decide(rows, times=2000):
    """(GO or NO-GO, [(what, what was measured, what is needed, holds)])"""
    two = pairs(rows)
    n = len(two["A"])
    if n < PAIRS:
        return "NO-GO", [("Pairs of runs", str(n), f"at least {PAIRS} of {TASKS * REPS}", False)]
    dollars, written = lambda r: r["dollars"], lambda r: r["tokens"]["out"]
    d, w, (low, high) = ratio(two, dollars), ratio(two, written), interval(two, dollars, times)
    count = lambda arm, what: sum(r["outcome"] == what for r in two[arm])
    a, b, x, y = count("A", "silent bug"), count("B", "silent bug"), count("A", "right"), count("B", "right")
    out = [("Pairs of runs", str(n), f"at least {PAIRS} of {TASKS * REPS}", True),
           ("Dollars per right program, B / A", f"{d:.2f} ({low:.2f} to {high:.2f})", f"at most {DOLLARS:.2f}, and the interval ends below {DOLLARS_HIGH:.2f}", d <= DOLLARS and high < DOLLARS_HIGH),
           ("Written tokens per right program, B / A", f"{w:.2f}", f"at most {WRITTEN:.2f}", w <= WRITTEN),
           ("Silent bugs, A and B", f"{a} and {b}", f"B at most half of A, and at least {FEWER} fewer", b <= SILENT * a and a - b >= FEWER),
           ("Right programs, A and B", f"{x} and {y}", "B at least as many", y >= x)]
    return "GO" if all(o[3] for o in out) else "NO-GO", out


def made_up(r, silent, cheaper):
    """96 runs. `silent`: rates of A and B. `cheaper`: what a run of B costs, A = 1. Tasks differ in cost and in how hard they are."""
    rows = []
    for t in range(TASKS):
        size, hard = r.lognormvariate(0, .5), r.uniform(.25, 1.75)
        for arm, p, cost in (("A", silent[0], 1), ("B", silent[1], cheaper)):
            for rep in range(REPS):
                c, x = .028 * size * cost * r.lognormvariate(0, .2), r.random()
                rows.append({"task": t, "arm": arm, "rep": rep, "dollars": c, "tokens": {"out": c * 1.1e6}, "outcome": "silent bug" if x < p * hard else "known failure" if x < p * hard + .04 else "right"})
    return rows


def power():
    print("| Silent bugs, A and B | A run of B costs 0.9 of A | 0.8 | 0.7 |\n|---|---|---|---|")
    for silent in ((.08, .08), (.08, .02), (.17, .17), (.17, .05), (.25, .25), (.25, .12), (.25, .06), (.35, .10)):
        r, row = random.Random(7), []
        for cheaper in (.9, .8, .7):
            row.append(sum(decide(made_up(r, silent, cheaper), 200)[0] == "GO" for _ in range(150)) / 150)
        print(f"| {silent[0]:.0%} and {silent[1]:.0%} | " + " | ".join(f"{x:.0%}" for x in row) + " |", flush=True)


if __name__ == "__main__":
    power() if sys.argv[1:] == ["power"] else sys.exit(__doc__)
