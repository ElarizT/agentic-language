"""Takes the lines of the log apart."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Event:
    time: int
    verb: str
    args: list[str]


class Refused(Exception):
    """An event that can't be; the text is the reason."""


# How many words follow each verb. `add` takes one more word optionally (TRIES).
WORDS = {"add": 1, "take": 1, "done": 2, "fail": 2, "beat": 2, "list": 0, "revive": 1}


def number(text: str) -> int:
    """A number of 1 to 9 digits."""
    if not 1 <= len(text) <= 9 or any(c not in "0123456789" for c in text):
        raise Refused("syntax")
    return int(text)


def tries(text: str) -> int:
    """A single digit from 1 to 9."""
    if len(text) != 1 or text not in "123456789":
        raise Refused("syntax")
    return int(text)


def parse(line: str) -> Event:
    """`TIME VERB WORD...`"""
    words = line.split(" ")
    if len(words) < 2 or "" in words:
        raise Refused("syntax")
    time = number(words[0])
    verb, args = words[1], words[2:]
    if verb not in WORDS:
        raise Refused("unknown")
    if verb == "add":
        if len(args) not in (1, 2):
            raise Refused("syntax")
        if len(args) == 2:
            tries(args[1])
    elif len(args) != WORDS[verb]:
        raise Refused("syntax")
    return Event(time, verb, args)
