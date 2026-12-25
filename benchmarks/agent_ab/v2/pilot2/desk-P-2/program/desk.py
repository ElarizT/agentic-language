"""The tickets, and what the events do to them."""
from dataclasses import dataclass

from clock import DAY, Refused, number, show
from event import Event
from hours import SCHEDULE, after, between, parse_hours


@dataclass
class Ticket:
    name: str
    limit: int              # it has to be answered within so many seconds of working time
    used: int               # working time that it has taken up to `since`
    since: int | None       # its clock has run since then; None: it waits for the customer
    anchor: int             # the time at which it was last restarted
    left_then: int          # the working time that it had left at the anchor
    person: str             # who has it; "" is nobody

    @property
    def due(self) -> int:
        """When the limit is reached, unless it waits; the working hours are those that hold now."""
        return after(self.anchor, self.left_then)


def seconds(text: str) -> int:
    n = number(text, 7)
    if n == 0:
        raise Refused("syntax")
    return n


def verdict(left: int) -> str:
    return f"{left} left" if left >= 0 else f"late by {-left}"


class Desk:
    def __init__(self) -> None:
        self.tickets: dict[str, Ticket] = {}    # those that are open, in the order in which they came
        self.spent: dict[str, int] = {}         # working time that a person has had tickets, up to their `since`
        self.done = 0
        self.late = 0

    def ticket(self, name: str) -> Ticket:
        if name not in self.tickets:
            raise Refused("ticket")
        return self.tickets[name]

    def left(self, k: Ticket, t: int) -> int:
        """The working time that a ticket still has at the time t; below 0 it is late."""
        return k.limit - k.used - (0 if k.since is None else between(k.since, t))

    def book(self, k: Ticket, t: int) -> None:
        """Bring the working time of a ticket, and of the person who has it, up to the time t."""
        if k.since is None:
            return
        n = between(k.since, t)
        k.used += n
        k.since = t
        if k.person:
            self.spent[k.person] = self.spent.get(k.person, 0) + n

    def apply(self, e: Event) -> str:
        """Carry out an event that changes something, and return the answer."""
        name, t = e.words[0], e.time
        if e.verb == "hours":
            w, shifts = parse_hours(e.words)
            if not shifts and all(not SCHEDULE.latest(v) for v in range(7) if v != w):
                raise Refused("hours")
            SCHEDULE.set_hours(t // DAY, w, shifts)
            return "ok"
        if e.verb == "closed":
            day = number(name, 5)
            if day <= t // DAY:
                raise Refused("day")
            SCHEDULE.close(t // DAY, day)
            return "ok"
        if e.verb == "open":
            limit = seconds(e.words[1])
            if name in self.tickets:
                raise Refused("exists")
            self.tickets[name] = Ticket(name, limit, 0, t, t, limit, "")
            return f"due {show(self.tickets[name].due)}"
        if e.verb == "more":
            n = seconds(e.words[1])
            k = self.ticket(name)
            self.book(k, t)
            k.limit += n
            return self.restart(k, t) if k.since is not None else verdict(self.left(k, t))
        k = self.ticket(name)
        if e.verb == "give":
            self.book(k, t)
            k.person = e.words[1]
        elif e.verb == "wait":
            if k.since is None:
                raise Refused("waiting")
            self.book(k, t)
            k.since = None
        elif e.verb == "back":
            if k.since is not None:
                raise Refused("not waiting")
            return self.restart(k, t)
        elif e.verb == "done":
            self.book(k, t)
            del self.tickets[name]
            self.done += 1
            self.late += self.left(k, t) < 0
            return verdict(self.left(k, t))
        return "ok"

    def restart(self, k: Ticket, t: int) -> str:
        """From the time t on, the clock of the ticket runs with what is left."""
        k.since = t
        k.anchor = t
        k.left_then = k.limit - k.used
        return f"due {show(k.due)}"
