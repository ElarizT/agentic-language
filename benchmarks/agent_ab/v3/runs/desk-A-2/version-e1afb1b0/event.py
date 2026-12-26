"""Takes the lines of the log apart: the time, a verb, and the words that belong to it."""
from dataclasses import dataclass

from clock import Refused, moment, number
from hours import WEEKDAYS, Shift, shift

# How many words follow each verb; `hours` takes a weekday and then any number of shifts.
WORDS = {"open": 2, "give": 2, "wait": 1, "back": 1, "more": 2, "left": 1, "done": 1,
         "list": 0, "next": 1, "work": 1, "sum": 0, "hours": -1, "closed": 1}


@dataclass(frozen=True)
class Event:
    time: int
    verb: str
    words: list[str]
    shifts: tuple[Shift, ...] = ()      # the shifts that `hours` sets
    day: int = 0                        # the day that `closed` makes a holiday


def parse(line: str) -> Event:
    parts = line.split(" ")
    if len(parts) < 3 or "" in parts:
        raise Refused("syntax")
    time, verb, words = moment(parts[0], parts[1]), parts[2], parts[3:]
    if verb not in WORDS:
        raise Refused("unknown")
    if verb == "hours":
        if not words or words[0] not in WEEKDAYS:
            raise Refused("syntax")
        return Event(time, verb, words, shifts=tuple(shift(s) for s in words[1:]))
    if len(words) != WORDS[verb]:
        raise Refused("syntax")
    if verb == "closed":
        return Event(time, verb, words, day=number(words[0], 5))
    return Event(time, verb, words)
