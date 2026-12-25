"""Puts the edits of all devices in order."""
from dataclasses import dataclass, field

from edit import Edit

KEEP = 64       # versions of a key


@dataclass
class History:
    key: str
    versions: list[Edit] = field(default_factory=list)      # the newest first


def rank(e: Edit) -> tuple[int, bool, str, str]:
    """Larger means newer: by time, then a delete over a set, then device, then value."""
    return (e.time, e.gone, e.device, e.value)


def merge(edits: list[Edit]) -> list[History]:
    """The history of each key, in the order in which the keys first appear."""
    groups: dict[str, list[Edit]] = {}
    for e in edits:
        group = groups.get(e.key)
        if group is None:
            groups[e.key] = [e]
        else:
            group.append(e)
    out: list[History] = []
    for key, group in groups.items():
        # Identical edits count once; only the KEEP newest distinct ones are kept.
        newest = sorted(set(group), key=rank, reverse=True)[:KEEP]
        out.append(History(key, newest))
    return out
