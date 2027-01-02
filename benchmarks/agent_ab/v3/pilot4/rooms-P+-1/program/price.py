"""What a room costs."""
from plan import Room, Slot

HALF = 30
EVENING = 18 * 60


def halves(when: Slot) -> int:
    """How many half hours are begun."""
    return (when.end - when.start + HALF - 1) // HALF


def price(room: Room, when: Slot) -> int:
    """In cents, rounded up. Half hours in the evening or at the weekend cost half as much again."""
    count = halves(when)
    weekend = when.day % 7 in (6, 0)        # day 1 is a Monday
    dear = sum(weekend or when.start + i * HALF >= EVENING for i in range(count))
    return ((2 * count + dear) * room.rate + 1) // 2


def euros(cents: int) -> str:
    return f"{cents // 100}.{cents % 100:02}"
