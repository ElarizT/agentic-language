"""Answers questions about the merged document."""
from bisect import bisect_right

from edit import Edit, Refused, number
from merge import KEEP, History


class Index:
    """The document, ready to answer questions quickly."""

    def __init__(self, doc: list[History]) -> None:
        self.by_key: dict[str, list[Edit]] = {}
        for history in doc:
            self.by_key.setdefault(history.key, history.versions)
        # The keys whose newest edit is not a delete, the one that changed last first, then by key.
        live = [h for h in doc if not h.versions[-1].gone]
        live.sort(key=lambda h: (-h.versions[-1].time, h.key))
        self.recent_rows = [f"{h.versions[-1].time} {h.key}" for h in live]


def when(e: Edit) -> int:
    return e.time


def show(e: Edit) -> str:
    return "deleted" if e.gone else f"= {e.value}"


def versions(ix: Index, key: str) -> list[Edit]:
    return ix.by_key.get(key, [])


def get(ix: Index, key: str) -> str:
    """The newest value of a key."""
    found = versions(ix, key)
    return show(found[-1]) if found else "none"


def at(ix: Index, key: str, time: int) -> str:
    """The value that a key had at a time."""
    found = versions(ix, key)
    # The edits up to that time come first; the last of them is the newest.
    n = bisect_right(found, time, key=when)
    if n:
        return show(found[n - 1])
    # There may have been older versions than those that are kept.
    return "forgotten" if len(found) == KEEP else "none"


def recent(ix: Index, n: int) -> list[str]:
    """The n keys that changed last, without deleted ones; at the same time in the order of the keys."""
    return ix.recent_rows[:n]


def ask(ix: Index, line: str) -> list[str]:
    """`get KEY`, `at KEY TIME` or `recent N`."""
    words = line.split(" ")
    if words[0] == "get" and len(words) == 2:
        return [get(ix, words[1])]
    if words[0] == "at" and len(words) == 3:
        return [at(ix, words[1], number(words[2]))]
    if words[0] == "recent" and len(words) == 2:
        return recent(ix, number(words[1])) + ["."]
    raise Refused("question")
