"""The answer of the gate: short, in full, and for programs."""
import json

from .cases import visible
from .check import spans


def cut(s, n=90):
    s = visible(s)
    return s if len(s) <= n else s[:n - 3] + "..."


def example(k, lines=6):
    """The input of a kind on one line: its end, because that's where the difference is."""
    if k.case.call or k.case.argv or k.case.env:
        return cut(k.case.show(), 260)
    ls = [cut(l, 70) for l in k.case.lines()]
    files = "".join(f"<{cut(f, 40)}> " for f, _ in k.case.files[:3])
    return files + ("... | " if len(ls) > lines else "") + " | ".join(ls[-lines:]) or "(no input)"


def asked(k):
    """The line of the input that got the other answer. Lines without a difference may follow it."""
    return k.diff.line or (k.case.lines() or [k.case.show()])[-1]


def brief(r, groups=6, claim="Claim", gaps=4):
    """One example for each command, at most `groups` of them, and the rest as numbers."""
    bad, out = [k for k in r.kinds if not k.fine], []
    nowhere = [k for k in bad if k.claim is None]
    by = {}
    for k in nowhere:
        by.setdefault(k.diff.key[0], []).append(k)
    count = lambda n, what: f"{n} {what}{'' if n == 1 else 's'}"
    head = {"differences": f"DIFFERENCES: {count(len(bad), 'kind')} not claimed" + (f", in {count(len(by), 'command')}" if by else "") if bad else "DIFFERENCES: the new version is not faster",
            "incomplete": f"NOT COVERED: {count(len(r.open_gaps), 'thing')} could not be compared. This is not a pass",
            "ok": "OK: every difference is claimed" if r.kinds else "OK: no difference found"}[r.verdict]
    out.append(f"{head} ({r.tried:,} inputs in {r.seconds:.0f} s)")
    for verb, ks in list(by.items())[:groups]:
        k = min(ks[:5], key=lambda k: len(k.case.stdin + k.case.args))
        out.append(f"{verb}: {count(len(ks), 'kind')}, such as {k.diff.id}" + (f" in the {k.diff.where}" if k.diff.where not in ("answer", "end") else "") + f"\n  {example(k)}\n  old: {cut(k.diff.old)}\n  new: {cut(k.diff.new)}")
    if len(by) > groups:
        out.append("and in: " + ", ".join(f"{v} ({len(ks)})" for v, ks in list(by.items())[groups:]))
    for i, c in enumerate(r.claims.change):
        mine = [k for k in r.kinds if k.claim == i]
        new = [k for k in mine if not k.fine]
        line = f"{claim} {i + 1} ({r.width[i]:.0%} of all commands): "
        if c.failed:
            line += f"its condition fails: {c.failed}"
        elif not mine:
            line += "nothing that was found lies inside"
        elif new:
            line += f"{count(len(new), 'kind')} inside to look at" + (", because it covers more than a third" if r.claims.narrow else "") + "".join(f"\n  {k.diff.id}  {cut(asked(k), 50)}: {cut(k.diff.old, 50)} -> {cut(k.diff.new, 50)}" for k in new[:8]) + (f"\n  and {len(new) - 8} more" if len(new) > 8 else "")
        else:
            k = mine[0]
            line += f"{count(len(mine), 'kind')} inside, such as {cut(asked(k), 50)}: {cut(k.diff.old, 50)} -> {cut(k.diff.new, 50)}"
        out.append(line)
    out += [f"Faster ({why}): {'yes' if holds else 'NO'}, {what}" for why, holds, what in r.faster]
    open_ = list(r.open_gaps.items())
    out += [f"Not covered: {cut(v if k == v or k in v else f'{k}: {v}', 300)}" for k, v in open_[:gaps]] + ([f"and {len(open_) - gaps} more things that are not covered"] if len(open_) > gaps else [])
    if r.unreached and "changed lines" not in r.gaps:
        out.append(f"Changed lines that no input reached: {spans(r.unreached, r.name)}")
    if r.unshown:
        out.append(f"In no test, so hardly compared: {cut(', '.join(r.unshown), 200)}")
    return "\n".join(out)


def text(r):
    """Every kind."""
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
        out.append(f"\nChanged lines that no input reached: {spans(r.unreached, r.name, 100)}")
    if r.unshown:
        out.append(f"\nThe program compares its input with these words, and no test has them, so what they do was hardly compared: {', '.join(r.unshown)}")
    return "\n".join(out)


def data(r):
    return {"verdict": r.verdict, "tried": r.tried, "seconds": round(r.seconds, 2), "looked_at": {k: {"varied": n, "what": w} for k, (n, w) in r.channels.items()}, "not_looked_at": r.unused, "counts": r.counts,
            "kinds": [{"id": k.diff.id, "title": visible(k.diff.title()), "claim": None if k.claim is None else k.claim + 1, "listed": k.listed, "seen": k.seen, "found_after_inputs": k.after, "found_after_seconds": round(k.seconds, 2),
                       "input": k.case.show(400), "line": visible(k.diff.line), "old": visible(k.diff.old), "new": visible(k.diff.new)} for k in r.kinds],
            "claims": [{"why": c.why, "where": c.where, "covers": round(w, 3), "error": c.failed} for c, w in zip(r.claims.change, r.width)],
            "not_covered": r.open_gaps, "explained": {k: v for k, v in r.gaps.items() if k in r.claims.gaps},
            "faster": [{"why": a, "holds": b, "measured": c} for a, b, c in r.faster], "unreached": [f"{f}:{r.name(f, n)}" for f, n in r.unreached], "in_no_test": list(r.unshown)}
