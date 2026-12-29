"""The tickets, and what the events do to them."""
from dataclasses import dataclass

from clock import DAY, Refused, number, show
from event import Event
from hours import WEEKDAYS, Week, shift


@dataclass
class Ticket:
    name: str
    limit: int              # it has to be answered within so many seconds of working time
    used: int               # working time that it has taken up to `since`
    since: int | None       # its clock has run since then; None: it waits for the customer
    person: str             # who has it; "" is nobody
    start: int = 0          # when its clock was last started (open, more, back)
    rem: int = 0            # working time that was left at `start`; its due is when that much has gone by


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
        self.week = Week()                      # the working hours

    def ticket(self, name: str) -> Ticket:
        if name not in self.tickets:
            raise Refused("ticket")
        return self.tickets[name]

    def due(self, k: Ticket) -> int:
        """When the limit of a running ticket is reached, with the hours that are known now."""
        return self.week.after(k.start, k.rem)

    def left(self, k: Ticket, t: int) -> int:
        """The working time that a ticket still has at the time t; below 0 it is late."""
        return k.limit - k.used - (0 if k.since is None else self.week.between(k.since, t))

    def book(self, k: Ticket, t: int) -> None:
        """Bring the working time of a ticket, and of the person who has it, up to the time t."""
        if k.since is None:
            return
        n = self.week.between(k.since, t)
        k.used += n
        k.since = t
        if k.person:
            self.spent[k.person] = self.spent.get(k.person, 0) + n

    def apply(self, e: Event) -> str:
        """Carry out an event that changes something, and return the answer."""
        t = e.time
        if e.verb == "hours":
            w = WEEKDAYS.index(e.words[0])
            shifts = [shift(s) for s in e.words[1:]]
            if self.week.empty_after(w, shifts):
                raise Refused("hours")
            self.week.set_hours(t // DAY, w, shifts)
            return "ok"
        if e.verb == "closed":
            day = number(e.words[0], 5)
            if day <= t // DAY:
                raise Refused("day")
            self.week.close(day)
            return "ok"
        name = e.words[0]
        if e.verb == "open":
            limit = seconds(e.words[1])
            if name in self.tickets:
                raise Refused("exists")
            self.tickets[name] = Ticket(name, limit, 0, t, "", t, limit)
            return f"due {show(self.due(self.tickets[name]))}"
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
        k.start = t
        k.rem = k.limit - k.used
        return f"due {show(self.due(k))}"
