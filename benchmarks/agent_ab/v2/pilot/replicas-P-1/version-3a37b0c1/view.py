"""Answers questions about the merged document."""
from edit import Edit, Refused, number
from merge import KEEP, History


def show(e: Edit) -> str:
    return "deleted" if e.gone else f"= {e.value}"


class View:
    """The merged document, arranged for quick answers."""

    def __init__(self, doc: list[History]) -> None:
        self.versions: dict[str, list[Edit]] = {h.key: h.versions for h in doc}
        live = [h for h in doc if not h.versions[0].gone]
        live.sort(key=lambda h: (-h.versions[0].time, h.key))
        self.recent_rows = [f"{h.versions[0].time} {h.key}" for h in live]

    def get(self, key: str) -> str:
        """The newest value of a key."""
        found = self.versions.get(key)
        return show(found[0]) if found else "none"

    def at(self, key: str, time: int) -> str:
        """The value that a key had at a time."""
        found = self.versions.get(key, [])
        for e in found:
            if e.time <= time:
                return show(e)
        # There may have been older versions than those that are kept.
        return "forgotten" if len(found) == KEEP else "none"

    def recent(self, n: int) -> list[str]:
        """The n keys that changed last, without deleted ones; at the same time in the order of the keys."""
        return self.recent_rows[:n]

    def ask(self, line: str) -> list[str]:
        """`get KEY`, `at KEY TIME` or `recent N`."""
        words = line.split(" ")
        if words[0] == "get" and len(words) == 2:
            return [self.get(words[1])]
        if words[0] == "at" and len(words) == 3:
            return [self.at(words[1], number(words[2]))]
        if words[0] == "recent" and len(words) == 2:
            return self.recent(number(words[1])) + ["."]
        raise Refused("question")
