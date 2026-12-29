"""Takes the lines of the input apart."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Command:
    verb: str
    args: list[str]


class Refused(Exception):
    """A command that can't be carried out; the text is the reason."""


# How many words follow each verb.
WORDS = {"open": 1, "close": 1, "deposit": 2, "limit": 2, "transfer": 3}


def parse(line: str) -> Command:
    verb, *args = line.split(" ")
    if verb not in WORDS:
        raise Refused("unknown")
    if len(args) != WORDS[verb] or "" in args:
        raise Refused("syntax")
    return Command(verb, args)


def amount(text: str) -> int:
    """A number of 1 to 12 digits, above 0."""
    if not 1 <= len(text) <= 12 or any(c not in "0123456789" for c in text) or int(text) == 0:
        raise Refused("syntax")
    return int(text)
