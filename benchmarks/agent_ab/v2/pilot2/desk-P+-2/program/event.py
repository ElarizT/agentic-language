"""Takes the lines of the log apart: the time, a verb, and the words that belong to it."""
from dataclasses import dataclass, field

from clock import Refused, moment, number
from hours import WEEKDAYS, Shift, shift

# How many words follow each verb; `hours` takes a weekday and then any number of shifts.
WORDS = {"open": 2, "give": 2, "wait": 1, "back": 1, "more": 2, "left": 1, "done": 1,
         "list": 0, "next": 1, "work": 1, "sum": 0, "closed": 1, "hours": 0}


@dataclass(frozen=True)
class Event:
    time: int
    verb: str
    words: list[str]
    shifts: list[Shift] = field(default_factory=list)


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
        return Event(time, verb, words[:1], [shift(w) for w in words[1:]])
    if len(words) != WORDS[verb]:
        raise Refused("syntax")
    if verb == "closed":
        number(words[0], 5)
    return Event(time, verb, words)
