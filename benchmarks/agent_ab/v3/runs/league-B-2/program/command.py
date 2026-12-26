"""Takes the lines of the input apart."""
from dataclasses import dataclass


class Refused(Exception):
    """A command that can't be carried out; the text is the reason."""


@dataclass(frozen=True)
class Command:
    verb: str
    words: list[str]


# How many words follow each verb.
WORDS = {"team": 1, "result": 3, "remove": 2,
          "table": 0, "form": 1, "team-info": 1, "match": 2, "best": 1, "open": 0, "leader": 0, "minus": 2}


def parse(line: str) -> Command:
    verb, *words = line.split(" ")
    if verb not in WORDS:
        raise Refused("unknown")
    if len(words) != WORDS[verb] or "" in words:
        raise Refused("syntax")
    return Command(verb, words)


def number(text: str, least: int = 0) -> int:
    """A whole number of at most 2 digits."""
    if not 1 <= len(text) <= 2 or any(c not in "0123456789" for c in text) or int(text) < least:
        raise Refused("syntax")
    return int(text)


def score(text: str) -> tuple[int, int]:
    """`3:1`, the goals of the home team first."""
    home, colon, away = text.partition(":")
    if not colon:
        raise Refused("syntax")
    return number(home), number(away)
