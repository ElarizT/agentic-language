"""Puts the edits of all devices in order."""
from dataclasses import dataclass, field

from edit import Edit

KEEP = 64       # versions of a key


@dataclass
class History:
    key: str
    versions: list[Edit] = field(default_factory=list)      # the newest first


def rank(e: Edit) -> tuple[int, bool, str, str]:
    """Bigger means newer: by time, then a delete over a set, then device, then value."""
    return (e.time, e.gone, e.device, e.value)


def merge(edits: list[Edit]) -> list[History]:
    """The history of each key, in the order in which the keys first appear.

    Each key keeps its KEEP newest distinct edits, which is what adding the edits one by one would keep.
    """
    groups: dict[str, dict[Edit, None]] = {}
    for e in edits:
        groups.setdefault(e.key, {})[e] = None
    return [History(key, sorted(seen, key=rank, reverse=True)[:KEEP])
            for key, seen in groups.items()]
