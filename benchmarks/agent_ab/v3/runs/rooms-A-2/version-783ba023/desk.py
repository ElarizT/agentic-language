"""Carries out the commands that change something."""
from command import Command, Refused, clock, number
from plan import Booking, Plan, Room, Slot, slot
from price import euros, price, price_new


def book(plan: Plan, who: str, room: Room, when: Slot) -> str:
    if not room.is_free(when, who):
        raise Refused("taken")
    plan.made += 1
    b = Booking(plan.made, who, room, when, price_new(room, when))
    plan.bookings[b.number] = b
    room.bookings.append(b)
    return f"booking {b.number}: {room.name}, {euros(b.price)}"


def find(plan: Plan, who: str, seats: int, when: Slot) -> str:
    """Book the room with the fewest seats that is free and big enough; of two with the same seats, the cheaper one, and then the one that was added first."""
    rooms = plan.free(when, seats, who)
    if not rooms:
        raise Refused("none")
    return book(plan, who, min(rooms, key=lambda r: (r.seats, price_new(r, when))), when)


def move(plan: Plan, n: int, when: Slot) -> str:
    """The same room at another time."""
    b = plan.booking(n)
    if not b.room.is_free(when, b.who, but=b):
        raise Refused("taken")
    # A booking never becomes cheaper by moving: it keeps its price if the new time would cost less.
    b.when, b.price = when, max(b.price, price_new(b.room, when))
    return f"booking {n}: {b.room.name}, {euros(b.price)}"


def cancel(plan: Plan, n: int) -> str:
    b = plan.booking(n)
    del plan.bookings[n]
    b.room.bookings.remove(b)
    return "ok"


def apply(plan: Plan, c: Command) -> str:
    w = c.words
    if c.verb == "room":
        plan.add_room(w[0], number(w[1]), number(w[2]))
        return "ok"
    if c.verb == "book":
        when = slot(number(w[2]), clock(w[3]), clock(w[4]))
        return book(plan, w[0], plan.room(w[1]), when)
    if c.verb == "find":
        seats, when = number(w[1]), slot(number(w[2]), clock(w[3]), clock(w[4]))
        return find(plan, w[0], seats, when)
    if c.verb == "move":
        n, when = number(w[0]), slot(number(w[1]), clock(w[2]), clock(w[3]))
        return move(plan, n, when)
    return cancel(plan, number(w[0]))
