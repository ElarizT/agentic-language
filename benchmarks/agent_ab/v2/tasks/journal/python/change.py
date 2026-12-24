"""One line of the file: `set KEY VALUE`, where the value can have spaces, or `del KEY`."""
from dataclasses import dataclass


class Refused(Exception):
    """Something that can't be done; the text is the reason."""


@dataclass(frozen=True)
class Change:
    key: str
    value: str | None       # none if the key is deleted


def parse(line: str) -> Change:
    verb, _, rest = line.partition(" ")
    if verb == "set":
        key, space, value = rest.partition(" ")
        if key and space:
            return Change(key, value)
    if verb == "del" and rest and " " not in rest:
        return Change(rest, None)
    raise Refused("command")


def text(c: Change) -> str:
    return f"del {c.key}" if c.value is None else f"set {c.key} {c.value}"
