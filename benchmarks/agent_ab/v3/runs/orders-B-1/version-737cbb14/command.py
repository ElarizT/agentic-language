"""Takes the lines of the input apart."""
from dataclasses import dataclass


class Refused(Exception):
    """A command that can't be carried out; the text is the reason."""


@dataclass(frozen=True)
class Command:
    verb: str
    words: list[str]


# How many words follow each verb. `order`, `send` and `back` take other counts too: see `fits`.
WORDS = {"item": 2, "offer": 3, "rebate": 2, "limit": 2, "pay": 2, "order": 0, "send": 0, "back": 0, "merge": 2,
         "drop": 1, "show": 1, "open": 0, "account": 1, "customers": 0, "sales": 1}


def fits(verb: str, count: int) -> bool:
    if verb == "order":                 # a customer, then an item and its pieces, once or more
        return count >= 3 and count % 2 == 1
    if verb in ("send", "back"):        # with the item, or without it when the order has only one
        return count in (2, 3)
    return count == WORDS[verb]


def parse(line: str) -> Command:
    verb, *words = line.split(" ")
    if verb not in WORDS:
        raise Refused("unknown")
    if not fits(verb, len(words)) or "" in words:
        raise Refused("syntax")
    return Command(verb, words)


def number(text: str, least: int, most: int = 999999) -> int:
    """A whole number of at most 6 digits."""
    if not 1 <= len(text) <= 6 or any(c not in "0123456789" for c in text) or not least <= int(text) <= most:
        raise Refused("syntax")
    return int(text)
