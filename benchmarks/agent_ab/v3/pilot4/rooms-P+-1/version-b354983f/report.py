"""The answers to questions. They change nothing."""
from command import Command, clock, number, written
from plan import Booking, Plan, slot
from price import euros


def times(b: Booking) -> str:
    return f"{written(b.when.start)}-{written(b.when.end)}"


def show(plan: Plan, n: int) -> str:
    b = plan.booking(n)
    return f"{b.who} in {b.room.name}, day {b.when.day} {times(b)}, {euros(b.price)}"


def day(plan: Plan, n: int) -> list[str]:
    """All bookings of a day, by the time at which they begin, and then by their numbers."""
    found = sorted((b for b in plan.bookings.values() if b.when.day == n), key=lambda b: (b.when.start, b.number))
    return [f"{times(b)} {b.room.name} {b.who} ({b.number})" for b in found]


def bill(plan: Plan, who: str) -> str:
    """What somebody has to pay."""
    mine = [b for b in plan.bookings.values() if b.who == who]
    return f"{len(mine)} bookings, {euros(sum(b.price for b in mine))}"


def usage(plan: Plan) -> list[str]:
    """How long the rooms are booked, and for how much."""
    return [f"{r.name}: {sum(b.when.end - b.when.start for b in r.bookings)} minutes, {euros(sum(b.price for b in r.bookings))}" for r in plan.rooms.values()]


def answer(plan: Plan, c: Command) -> list[str]:
    w = c.words
    if c.verb == "show":
        return [show(plan, number(w[0]))]
    if c.verb == "day":
        return day(plan, number(w[0])) or ["nothing"]
    if c.verb == "free":
        when, seats = slot(number(w[0]), clock(w[1]), clock(w[2])), number(w[3])
        return [f"{r.name} {r.seats}" for r in plan.free(when, seats)] or ["none"]
    if c.verb == "bill":
        return [bill(plan, w[0])]
    return usage(plan)
