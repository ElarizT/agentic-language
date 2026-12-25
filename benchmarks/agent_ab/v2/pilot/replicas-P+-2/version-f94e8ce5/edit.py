"""Takes the lines of the input apart."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Edit:
    time: int
    device: str
    key: str
    gone: bool          # the edit deleted the key
    value: str


class Refused(Exception):
    """A line that can't be read; the text is the reason."""


def number(text: str) -> int:
    """A number of 1 to 12 digits."""
    if not 1 <= len(text) <= 12 or any(c not in "0123456789" for c in text):
        raise Refused("number")
    return int(text)


def parse(line: str) -> Edit:
    """`TIME DEVICE set KEY VALUE`, where the value can have spaces, or `TIME DEVICE del KEY`."""
    words = line.split(" ")
    if len(words) >= 5 and words[2] == "set":
        return Edit(number(words[0]), words[1], words[3], False, " ".join(words[4:]))
    if len(words) == 4 and words[2] == "del":
        return Edit(number(words[0]), words[1], words[3], True, "")
    raise Refused("edit")


def rank(e: Edit) -> tuple[int, bool, str, str]:
    """A key that orders the edits of one key: the bigger counts more."""
    return (e.time, e.gone, e.device, e.value)


def newer(a: Edit, b: Edit) -> bool:
    """Does `a` count more than `b`? At the same time a delete counts more than a set."""
    if a.time != b.time:
        return a.time > b.time
    if a.gone != b.gone:
        return a.gone
    if a.device != b.device:
        return a.device > b.device
    return a.value > b.value
