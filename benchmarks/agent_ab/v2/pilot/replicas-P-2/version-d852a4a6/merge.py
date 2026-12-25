"""Puts the edits of all devices in order."""
from dataclasses import dataclass, field

from edit import Edit, newer

KEEP = 64       # versions of a key


@dataclass
class History:
    key: str
    versions: list[Edit] = field(default_factory=list)      # the newest first


def insert(history: History, e: Edit) -> None:
    """Add an edit in its place. One that is there already is not added again."""
    at = 0
    while at < len(history.versions) and newer(history.versions[at], e):
        at += 1
    if at < len(history.versions) and history.versions[at] == e:
        return
    history.versions.insert(at, e)
    if len(history.versions) > KEEP:
        history.versions.pop()


def merge(edits: list[Edit]) -> list[History]:
    """The history of each key, in the order in which the keys first appear."""
    out: list[History] = []
    for e in edits:
        for history in out:
            if history.key == e.key:
                insert(history, e)
                break
        else:
            out.append(History(e.key, [e]))
    return out
