"""Takes the lines of the input apart."""
from dataclasses import dataclass


class Refused(Exception):
    """A command that can't be carried out; the text is the reason."""


@dataclass(frozen=True)
class Command:
    verb: str
    words: list[str]


# How many words follow each verb.
WORDS = {"room": 3, "book": 5, "find": 5, "move": 4, "cancel": 1,
         "show": 1, "day": 1, "free": 4, "bill": 1, "usage": 0}


def parse(line: str) -> Command:
    verb, *words = line.split(" ")
    if verb not in WORDS:
        raise Refused("unknown")
    if len(words) != WORDS[verb] or "" in words:
        raise Refused("syntax")
    return Command(verb, words)


def number(text: str) -> int:
    """A whole number above 0, of at most 5 digits."""
    if not 1 <= len(text) <= 5 or any(c not in "0123456789" for c in text) or int(text) == 0:
        raise Refused("syntax")
    return int(text)


def clock(text: str) -> int:
    """`HH:MM`, from 00:00 to 24:00, in minutes."""
    if len(text) != 5 or text[2] != ":" or any(c not in "0123456789" for c in text[:2] + text[3:]):
        raise Refused("syntax")
    minutes = int(text[:2]) * 60 + int(text[3:])
    if int(text[3:]) > 59 or minutes > 24 * 60:
        raise Refused("syntax")
    return minutes


def written(minutes: int) -> str:
    return f"{minutes // 60:02}:{minutes % 60:02}"
