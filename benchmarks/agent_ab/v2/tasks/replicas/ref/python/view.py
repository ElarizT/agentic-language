"""Answers questions about the merged document."""
from edit import Edit, Refused, number
from merge import KEEP

Doc = dict[str, list[Edit]]


def show(e: Edit) -> str:
    return "deleted" if e.gone else f"= {e.value}"


def versions(doc: Doc, key: str) -> list[Edit]:
    return doc.get(key, [])


def get(doc: Doc, key: str) -> str:
    """The newest value of a key."""
    found = versions(doc, key)
    return show(found[0]) if found else "none"


def at(doc: Doc, key: str, time: int) -> str:
    """The value that a key had at a time."""
    found = versions(doc, key)
    for e in found:
        if e.time <= time:
            return show(e)
    # There may have been older versions than those that are kept.
    return "forgotten" if len(found) == KEEP else "none"


def by_time(doc: Doc) -> list[str]:
    """The keys, those that changed last first, without deleted ones; at the same time in the order of the keys."""
    alive = [(-v[0].time, key) for key, v in doc.items() if not v[0].gone]
    return [f"{-t} {key}" for t, key in sorted(alive)]


def ask(doc: Doc, order: list[str], line: str) -> list[str]:
    """`get KEY`, `at KEY TIME` or `recent N`."""
    words = line.split(" ")
    if words[0] == "get" and len(words) == 2:
        return [get(doc, words[1])]
    if words[0] == "at" and len(words) == 3:
        return [at(doc, words[1], number(words[2]))]
    if words[0] == "recent" and len(words) == 2:
        return order[:number(words[1])] + ["."]
    raise Refused("question")
