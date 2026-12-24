"""Puts the edits of all devices in order."""
from edit import Edit

KEEP = 64       # versions of a key


def merge(edits: list[Edit]) -> dict[str, list[Edit]]:
    """The history of each key, the newest version first."""
    groups: dict[str, set[tuple[int, bool, str, str]]] = {}
    for e in edits:
        groups.setdefault(e.key, set()).add((e.time, e.gone, e.device, e.value))
    return {key: [Edit(t, d, key, g, v) for t, g, d, v in sorted(group, reverse=True)[:KEEP]] for key, group in groups.items()}
