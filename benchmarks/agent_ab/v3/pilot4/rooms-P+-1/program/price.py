"""What a room costs."""
from plan import Room, Slot

HALF = 30
EVENING = 18 * 60


def halves(when: Slot) -> int:
    """How many half hours are begun."""
    return (when.end - when.start + HALF - 1) // HALF


def price(room: Room, when: Slot) -> int:
    """In cents, rounded up. Half hours in the evening or at a weekend cost half as much again."""
    weekend = (when.day - 1) % 7 >= 5       # day 1 is a Monday
    dear = sum(weekend or when.start + i * HALF >= EVENING for i in range(halves(when)))
    half_cents = (2 * halves(when) + dear) * room.rate
    return (half_cents + 1) // 2


def euros(cents: int) -> str:
    return f"{cents // 100}.{cents % 100:02}"
