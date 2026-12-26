"""Takes the lines of the input apart."""
from dataclasses import dataclass


class Refused(Exception):
    """A command that can't be carried out; the text is the reason."""


@dataclass(frozen=True)
class Command:
    verb: str
    words: list[str]


# How many words follow each verb. After `order` any number of items can follow the first one.
WORDS = {"item": (2,), "offer": (3,), "rebate": (2,), "limit": (2,), "pay": (2,), "order": (3,), "send": (2, 3), "back": (2, 3),
         "drop": (1, 2), "merge": (2,), "show": (1,), "open": (0,), "account": (1,), "customers": (0,), "sales": (1,)}


def parse(line: str) -> Command:
    verb, *words = line.split(" ")
    if verb not in WORDS:
        raise Refused("unknown")
    n = 3 if verb == "order" and len(words) > 3 and len(words) % 2 == 1 else len(words)
    if n not in WORDS[verb] or "" in words:
        raise Refused("syntax")
    return Command(verb, words)


def number(text: str, least: int, most: int = 999999) -> int:
    """A whole number of at most 6 digits."""
    if not 1 <= len(text) <= 6 or any(c not in "0123456789" for c in text) or not least <= int(text) <= most:
        raise Refused("syntax")
    return int(text)
