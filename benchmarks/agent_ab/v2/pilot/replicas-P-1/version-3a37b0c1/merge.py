"""Puts the edits of all devices in order."""
from dataclasses import dataclass, field

from edit import Edit

KEEP = 64       # versions of a key


@dataclass
class History:
    key: str
    versions: list[Edit] = field(default_factory=list)      # the newest first


def rank(e: Edit) -> tuple[int, bool, str, str]:
    """Sorting key that agrees with `newer`: a larger rank counts more."""
    return (e.time, e.gone, e.device, e.value)


def merge(edits: list[Edit]) -> list[History]:
    """The history of each key, in the order in which the keys first appear.

    Each key keeps its KEEP newest distinct edits, newest first."""
    groups: dict[str, set[Edit]] = {}
    for e in edits:
        group = groups.get(e.key)
        if group is None:
            group = groups[e.key] = set()
        group.add(e)
    return [History(key, sorted(group, key=rank, reverse=True)[:KEEP])
            for key, group in groups.items()]
