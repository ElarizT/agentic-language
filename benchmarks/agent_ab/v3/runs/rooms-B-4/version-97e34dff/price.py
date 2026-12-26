"""What a room costs."""
from plan import Room, Slot

HALF = 30
DEAR = 18 * 60          # a half hour that begins at or after this minute costs half as much again


def halves(when: Slot) -> int:
    """How many half hours are begun."""
    return (when.end - when.start + HALF - 1) // HALF


def dear(when: Slot, i: int) -> bool:
    """Does the half hour that begins i half hours after the start cost half as much again? Saturdays and Sundays always do (day 6 and 7 of a week; day 1 is a Monday)."""
    return when.start + HALF * i >= DEAR or when.day % 7 in (0, 6)


def price(room: Room, when: Slot) -> int:
    """In cents, rounded up to a whole cent."""
    n = halves(when)
    extra = sum(dear(when, i) for i in range(n))
    doubled = room.rate * (2 * (n - extra) + 3 * extra)     # twice the price, so that half cents show
    return (doubled + 1) // 2


def euros(cents: int) -> str:
    return f"{cents // 100}.{cents % 100:02}"
