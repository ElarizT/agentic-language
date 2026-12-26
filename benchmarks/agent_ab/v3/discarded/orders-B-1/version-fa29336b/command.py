"""Takes the lines of the input apart."""
from dataclasses import dataclass


class Refused(Exception):
    """A command that can't be carried out; the text is the reason."""


@dataclass(frozen=True)
class Command:
    verb: str
    words: list[str]


# How many words follow each verb. `order`, `send` and `back` take as many as they need, as checked below.
WORDS = {"item": 2, "offer": 3, "rebate": 2, "limit": 2, "pay": 2, "merge": 2, "drop": 1,
         "show": 1, "open": 0, "account": 1, "customers": 0, "sales": 1}


def parse(line: str) -> Command:
    verb, *words = line.split(" ")
    if verb not in WORDS and verb not in ("order", "send", "back"):
        raise Refused("unknown")
    if "" in words:
        raise Refused("syntax")
    if verb == "order":
        ok = len(words) >= 3 and len(words) % 2 == 1        # a customer, then item and pieces
    elif verb in ("send", "back"):
        ok = len(words) in (2, 3)                            # N QTY, or N ITEM QTY
    else:
        ok = len(words) == WORDS[verb]
    if not ok:
        raise Refused("syntax")
    return Command(verb, words)


def number(text: str, least: int, most: int = 999999) -> int:
    """A whole number of at most 6 digits."""
    if not 1 <= len(text) <= 6 or any(c not in "0123456789" for c in text) or not least <= int(text) <= most:
        raise Refused("syntax")
    return int(text)
