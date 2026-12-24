"""Puts the edits of all devices in order."""
from bisect import bisect_left
from dataclasses import dataclass, field

from edit import Edit, rank

KEEP = 64       # versions of a key


@dataclass
class History:
    key: str
    versions: list[Edit] = field(default_factory=list)      # the oldest first, in the order of `rank`


def insert(history: History, e: Edit) -> None:
    """Add an edit in its place. One that is there already is not added again."""
    v = history.versions
    at = bisect_left(v, rank(e), key=rank)
    if at < len(v) and v[at] == e:
        return
    v.insert(at, e)
    if len(v) > KEEP:
        del v[0]


def merge(edits: list[Edit]) -> list[History]:
    """The history of each key, in the order in which the keys first appear."""
    out: list[History] = []
    index: dict[str, History] = {}
    for e in edits:
        history = index.get(e.key)
        if history is None:
            history = History(e.key)
            index[e.key] = history
            out.append(history)
        insert(history, e)
    return out
