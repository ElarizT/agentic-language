"""Takes the lines of the log apart: the time, a verb, and the words that belong to it."""
from dataclasses import dataclass

from clock import Refused, moment, number
from hours import WEEKDAYS, shift

# How many words follow each verb; None: one weekday and any number of shifts.
WORDS = {"open": 2, "give": 2, "wait": 1, "back": 1, "more": 2, "left": 1, "done": 1,
         "list": 0, "next": 1, "work": 1, "sum": 0, "closed": 1, "hours": None}


@dataclass(frozen=True)
class Event:
    time: int
    verb: str
    words: list[str]


def parse(line: str) -> Event:
    parts = line.split(" ")
    if len(parts) < 3 or "" in parts:
        raise Refused("syntax")
    time, verb, words = moment(parts[0], parts[1]), parts[2], parts[3:]
    if verb not in WORDS:
        raise Refused("unknown")
    if WORDS[verb] is None:
        if not words or words[0] not in WEEKDAYS:
            raise Refused("syntax")
        for text in words[1:]:
            shift(text)
    elif len(words) != WORDS[verb]:
        raise Refused("syntax")
    elif verb == "closed":
        number(words[0], 5)
    return Event(time, verb, words)
