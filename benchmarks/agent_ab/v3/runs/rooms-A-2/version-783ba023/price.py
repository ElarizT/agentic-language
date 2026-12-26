"""What a room costs."""
from plan import Room, Slot

HALF = 30
EVENING = 18 * 60


def halves(when: Slot) -> int:
    """How many half hours are begun."""
    return (when.end - when.start + HALF - 1) // HALF


def price(room: Room, when: Slot) -> int:
    """In cents."""
    return halves(when) * room.rate


def price_new(room: Room, when: Slot) -> int:
    """In cents, rounded up. A half hour that begins at 18:00 or later, or any half hour on a Saturday or Sunday, costs half as much again (once)."""
    plain = extra = 0
    weekend = (when.day - 1) % 7 >= 5          # day 1 is a Monday
    for k in range(halves(when)):
        begins = when.start + HALF * k
        if weekend or begins >= EVENING:
            extra += 1
        else:
            plain += 1
    half_cents = room.rate * (2 * plain + 3 * extra)     # twice the price, which is a whole number of cents
    return (half_cents + 1) // 2


def euros(cents: int) -> str:
    return f"{cents // 100}.{cents % 100:02}"
