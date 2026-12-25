"""Answers questions about the merged document."""
from edit import Edit, Refused, number
from merge import KEEP, History


def show(e: Edit) -> str:
    return "deleted" if e.gone else f"= {e.value}"


class Index:
    """The merged document, looked up by key, with the keys ranked by their newest edit."""

    def __init__(self, doc: list[History]) -> None:
        self.by_key: dict[str, History] = {h.key: h for h in doc}
        live = [(h.versions[0].time, h.key) for h in doc if not h.versions[0].gone]
        live.sort(key=lambda p: (-p[0], p[1]))
        self.ranked: list[str] = [f"{time} {key}" for time, key in live]


def versions(index: Index, key: str) -> list[Edit]:
    history = index.by_key.get(key)
    return history.versions if history is not None else []


def get(index: Index, key: str) -> str:
    """The newest value of a key."""
    found = versions(index, key)
    return show(found[0]) if found else "none"


def at(index: Index, key: str, time: int) -> str:
    """The value that a key had at a time."""
    found = versions(index, key)
    for e in found:
        if e.time <= time:
            return show(e)
    # There may have been older versions than those that are kept.
    return "forgotten" if len(found) == KEEP else "none"


def recent(index: Index, n: int) -> list[str]:
    """The n keys that changed last, without deleted ones; at the same time in the order of the keys."""
    return index.ranked[:n]


def ask(index: Index, line: str) -> list[str]:
    """`get KEY`, `at KEY TIME` or `recent N`."""
    words = line.split(" ")
    if words[0] == "get" and len(words) == 2:
        return [get(index, words[1])]
    if words[0] == "at" and len(words) == 3:
        return [at(index, words[1], number(words[2]))]
    if words[0] == "recent" and len(words) == 2:
        return recent(index, number(words[1])) + ["."]
    raise Refused("question")
