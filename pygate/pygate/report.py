"""The answer of the gate, for people and for programs."""
import json

from .cases import visible
from .check import spans


def text(r):
    out, bad = [], [k for k in r.kinds if not k.fine]
    head = {"differences": f"DIFFERENCES: {len(bad)} kinds are not claimed" if bad else "DIFFERENCES: the new version is not faster",
            "incomplete": f"NOT COVERED: {len(r.open_gaps)} things could not be compared. This is not a pass",
            "ok": "OK: every difference is claimed" if r.kinds else "OK: no difference found"}[r.verdict]
    out.append(f"{head} ({r.tried:,} inputs in {r.seconds:.1f} s)")
    out.append("Looked at by the program: " + "; ".join(f"{w}{' ' + ', '.join(what[:6]) if what else ''} ({f'varied {n:,} times' if n else 'NEVER VARIED'})" for w, (n, what) in r.channels.items())
               + (f". Never looked at: {', '.join(r.unused)}" if r.unused else ""))

    def show(k):
        out.append(f"  {k.diff.id}  {visible(k.diff.title())}   seen {k.seen} times")
        out.append(f"        {k.case.show()}")
        out.append(f"        old: {visible(k.diff.old[:150])}")
        out.append(f"        new: {visible(k.diff.new[:150])}")
    nowhere = [k for k in bad if k.claim is None]
    if nowhere:
        out.append("\nNo claim covers these. Repair the program, or claim them:")
        for k in nowhere:
            show(k)
    for i, c in enumerate(r.claims.change):
        mine = [k for k in r.kinds if k.claim == i]
        new = [k for k in mine if not k.listed]
        out.append(f"\nClaim {i + 1}: {c.why}\n  where {c.where.strip()}   ({r.width[i]:.0%} of all commands)")
        if new:
            out.append(f"  These kinds lie inside, but are not listed in `kinds`. Look at each one, then add it: {json.dumps([k.diff.id for k in new])}")
            for k in new:
                show(k)
        if len(mine) > len(new):
            out.append("  Claimed: " + "; ".join(f"{k.diff.id} {visible(k.diff.title())}" for k in mine if k.listed))
        if not mine:
            out.append("  Nothing that was found lies inside." + (f" The condition fails: {c.failed}" if c.failed else ""))
    for why, holds, what in r.faster:
        out.append(f"\nFaster ({why}): {'yes' if holds else 'NO'}, {what}")
    if r.open_gaps:
        out.append("\nNot covered. Add a test that shows it, or explain it with [[gap]]:")
        out += [f"  {k}: {v}" if k != v else f"  {k}" for k, v in r.open_gaps.items()]
    for k in r.gaps:
        if k in r.claims.gaps:
            out.append(f"\nNot covered, explained: {k} ({r.claims.gaps[k]})")
    if r.unreached and "changed lines" not in r.gaps:
        out.append(f"\nChanged lines that no input reached: {spans(r.unreached)}")
    return "\n".join(out)


def data(r):
    return {"verdict": r.verdict, "tried": r.tried, "seconds": round(r.seconds, 2), "looked_at": {k: {"varied": n, "what": w} for k, (n, w) in r.channels.items()}, "not_looked_at": r.unused, "counts": r.counts,
            "kinds": [{"id": k.diff.id, "title": visible(k.diff.title()), "claim": None if k.claim is None else k.claim + 1, "listed": k.listed, "seen": k.seen, "found_after_inputs": k.after, "found_after_seconds": round(k.seconds, 2),
                       "input": k.case.show(400), "line": visible(k.diff.line), "old": visible(k.diff.old), "new": visible(k.diff.new)} for k in r.kinds],
            "claims": [{"why": c.why, "where": c.where, "covers": round(w, 3), "error": c.failed} for c, w in zip(r.claims.change, r.width)],
            "not_covered": r.open_gaps, "explained": {k: v for k, v in r.gaps.items() if k in r.claims.gaps},
            "faster": [{"why": a, "holds": b, "measured": c} for a, b, c in r.faster], "unreached": [f"{f}:{n}" for f, n in r.unreached]}
