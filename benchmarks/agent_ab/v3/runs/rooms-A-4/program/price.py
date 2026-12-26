"""What a room costs."""
from plan import Room, Slot

HALF = 30
PEAK = 18 * 60          # a half hour that begins at or after this time of day costs half as much again
SATURDAY = 5            # days of the week counted from 0 for Monday


def halves(when: Slot) -> int:
    """How many half hours are begun."""
    return (when.end - when.start + HALF - 1) // HALF


def dearer(when: Slot, begin: int) -> bool:
    """Does the half hour that begins at this time cost half as much again?"""
    weekend = (when.day - 1) % 7 >= SATURDAY
    return weekend or begin >= PEAK


def price(room: Room, when: Slot) -> int:
    """In cents, rounded up to a whole cent. A half hour costs `rate`, or 1.5 times that."""
    halfcents = sum(room.rate * (3 if dearer(when, when.start + HALF * k) else 2)
                    for k in range(halves(when)))
    return (halfcents + 1) // 2


def euros(cents: int) -> str:
    return f"{cents // 100}.{cents % 100:02}"
