"""Answers questions about the merged document."""
from edit import Edit, Refused, number
from merge import KEEP, History


def show(e: Edit) -> str:
    return "deleted" if e.gone else f"= {e.value}"


def versions(doc: list[History], key: str) -> list[Edit]:
    for history in doc:
        if history.key == key:
            return history.versions
    return []


def get(doc: list[History], key: str) -> str:
    """The newest value of a key."""
    found = versions(doc, key)
    return show(found[0]) if found else "none"


def at(doc: list[History], key: str, time: int) -> str:
    """The value that a key had at a time."""
    found = versions(doc, key)
    for e in found:
        if e.time <= time:
            return show(e)
    # There may have been older versions than those that are kept.
    return "forgotten" if len(found) == KEEP else "none"


def recent(doc: list[History], n: int) -> list[str]:
    """The n keys that changed last, without deleted ones; at the same time in the order of the keys."""
    left = [h for h in doc if not h.versions[0].gone]
    out: list[str] = []
    while left and len(out) < n:
        best = left[0]
        for h in left:
            a, b = h.versions[0].time, best.versions[0].time
            if a > b or (a == b and h.key < best.key):
                best = h
        out.append(f"{best.versions[0].time} {best.key}")
        left.remove(best)
    return out


def ask(doc: list[History], line: str) -> list[str]:
    """`get KEY`, `at KEY TIME` or `recent N`."""
    words = line.split(" ")
    if words[0] == "get" and len(words) == 2:
        return [get(doc, words[1])]
    if words[0] == "at" and len(words) == 3:
        return [at(doc, words[1], number(words[2]))]
    if words[0] == "recent" and len(words) == 2:
        return recent(doc, number(words[1])) + ["."]
    raise Refused("question")
