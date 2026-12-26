"""Takes the lines of the input apart."""
from dataclasses import dataclass


class Refused(Exception):
    """A command that can't be carried out; the text is the reason."""


@dataclass(frozen=True)
class Command:
    verb: str
    words: list[str]


# How many words follow each verb: the numbers that are allowed. `order` takes a customer and then
# any number of pairs of an item and a quantity, so it is handled in `parse`.
WORDS = {"item": {2}, "offer": {3}, "rebate": {2}, "limit": {2}, "pay": {2}, "send": {2, 3}, "back": {2, 3},
         "drop": {1}, "show": {1}, "open": {0}, "account": {1}, "customers": {0}, "sales": {1}, "merge": {2}}


def parse(line: str) -> Command:
    verb, *words = line.split(" ")
    if verb == "order":
        fits = len(words) >= 3 and len(words) % 2 == 1
    elif verb in WORDS:
        fits = len(words) in WORDS[verb]
    else:
        raise Refused("unknown")
    if not fits or "" in words:
        raise Refused("syntax")
    return Command(verb, words)


def number(text: str, least: int, most: int = 999999) -> int:
    """A whole number of at most 6 digits."""
    if not 1 <= len(text) <= 6 or any(c not in "0123456789" for c in text) or not least <= int(text) <= most:
        raise Refused("syntax")
    return int(text)
