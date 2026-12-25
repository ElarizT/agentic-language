"""Answers questions about the merged document."""
from bisect import bisect_left

from edit import Edit, Refused, number
from merge import KEEP, History


def show(e: Edit) -> str:
    return "deleted" if e.gone else f"= {e.value}"


def versions(doc: dict[str, History], key: str) -> list[Edit]:
    history = doc.get(key)
    return history.versions if history is not None else []


def get(doc: dict[str, History], key: str) -> str:
    """The newest value of a key."""
    found = versions(doc, key)
    return show(found[0]) if found else "none"


def at(doc: dict[str, History], key: str, time: int) -> str:
    """The value that a key had at a time."""
    found = versions(doc, key)
    # The times go down along the list, so the first one not after `time` is found by bisection.
    i = bisect_left(found, -time, key=lambda e: -e.time)
    if i < len(found):
        return show(found[i])
    # There may have been older versions than those that are kept.
    return "forgotten" if len(found) == KEEP else "none"


def recent(doc: dict[str, History], n: int) -> list[str]:
    """The n keys that changed last, without deleted ones; at the same time in the order of the keys."""
    live = [h for h in doc.values() if not h.versions[0].gone]
    live.sort(key=lambda h: (-h.versions[0].time, h.key))
    return [f"{h.versions[0].time} {h.key}" for h in live[:n]]


def ask(doc: dict[str, History], line: str) -> list[str]:
    """`get KEY`, `at KEY TIME` or `recent N`."""
    words = line.split(" ")
    if words[0] == "get" and len(words) == 2:
        return [get(doc, words[1])]
    if words[0] == "at" and len(words) == 3:
        return [at(doc, words[1], number(words[2]))]
    if words[0] == "recent" and len(words) == 2:
        return recent(doc, number(words[1])) + ["."]
    raise Refused("question")
