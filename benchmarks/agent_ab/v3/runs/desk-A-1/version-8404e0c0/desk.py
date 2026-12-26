"""The tickets, and what the events do to them."""
from collections.abc import Callable
from dataclasses import dataclass

from clock import DAY, Refused, number, show
from event import Event
from hours import WEEKDAYS, Calendar, shift


@dataclass
class Ticket:
    name: str
    limit: int              # it has to be answered within so many seconds of working time
    used: int               # working time that it has taken up to `since`
    since: int | None       # its clock has run since then; None: it waits for the customer
    due: int                # when the limit is reached, unless it waits
    person: str             # who has it; "" is nobody
    seen: int = 0           # how many changes of the hours the due time already takes into account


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
        self.cal = Calendar()
        self.changed: list[int] = []            # the time of each change of the hours or of a holiday

    def ticket(self, name: str) -> Ticket:
        if name not in self.tickets:
            raise Refused("ticket")
        return self.tickets[name]

    def left(self, k: Ticket, t: int) -> int:
        """The working time that a ticket still has at the time t; below 0 it is late."""
        return k.limit - k.used - (0 if k.since is None else self.cal.between(k.since, t))

    def refresh(self, k: Ticket) -> None:
        """Make the due time of a running ticket follow the changes of the hours.

        A change at time T only affects the days after T's day, so a due time up to T stays.
        Otherwise the due time is worked out again from the time since which the clock has run."""
        if k.since is None or k.seen == len(self.changed):
            return
        if k.due > self.changed[k.seen]:
            k.due = self.cal.after(k.since, k.limit - k.used)
        k.seen = len(self.changed)

    def book(self, k: Ticket, t: int) -> None:
        """Bring the working time of a ticket, and of the person who has it, up to the time t."""
        if k.since is None:
            return
        self.refresh(k)
        n = self.cal.between(k.since, t)
        k.used += n
        k.since = t
        if k.person:
            self.spent[k.person] = self.spent.get(k.person, 0) + n

    def apply(self, e: Event) -> str:
        """Carry out an event that changes something, and return the answer."""
        name, t = e.words[0], e.time
        if e.verb == "hours":
            w = WEEKDAYS.index(name)
            shifts = [shift(x) for x in e.words[1:]]
            latest = self.cal.latest()
            latest[w] = shifts
            if not any(latest):
                raise Refused("hours")
            self.changed.append(t)
            self.cal.set_hours(t, w, shifts)
            return "ok"
        if e.verb == "closed":
            day = number(name, 5)
            if day <= t // DAY:
                raise Refused("day")
            self.changed.append(t)
            self.cal.close(t, day)
            return "ok"
        if e.verb == "open":
            limit = seconds(e.words[1])
            if name in self.tickets:
                raise Refused("exists")
            self.tickets[name] = Ticket(name, limit, 0, t, self.cal.after(t, limit), "", len(self.changed))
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
        k.due = self.cal.after(t, k.limit - k.used)
        k.seen = len(self.changed)
        return f"due {show(k.due)}"
