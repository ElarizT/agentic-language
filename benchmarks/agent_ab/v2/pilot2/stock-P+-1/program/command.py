"""Takes the lines of the input apart."""
from dataclasses import dataclass


class Refused(Exception):
    """A command that can't be carried out; the text is the reason."""


@dataclass(frozen=True)
class Command:
    verb: str
    words: list[str]


# How many words follow each verb.
WORDS = {"buy": 3, "sell": 4, "back": 2, "lose": 2, "min": 2,
         "stock": 1, "sale": 1, "profit": 1, "buyer": 1, "top": 1, "short": 0, "value": 0, "total": 0, "cancel": 1}


def parse(line: str) -> Command:
    verb, *words = line.split(" ")
    if verb not in WORDS:
        raise Refused("unknown")
    if len(words) != WORDS[verb] or "" in words:
        raise Refused("syntax")
    return Command(verb, words)


def number(text: str, least: int) -> int:
    """A whole number of at most 6 digits."""
    if not 1 <= len(text) <= 6 or any(c not in "0123456789" for c in text) or int(text) < least:
        raise Refused("syntax")
    return int(text)
