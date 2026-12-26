"""What a room costs."""
from plan import Room, Slot

HALF = 30


def halves(when: Slot) -> int:
    """How many half hours are begun."""
    return (when.end - when.start + HALF - 1) // HALF


def weekend(day: int) -> bool:
    """Day 1 is a Monday, so days 6 and 7 of each week are Saturday and Sunday."""
    return (day - 1) % 7 >= 5


EVENING = 18 * 60


def price(room: Room, when: Slot) -> int:
    """In cents, rounded up. A half hour that begins at 18:00 or later, or is on a weekend,
    costs half as much again (once)."""
    half_cents = 0
    for k in range(halves(when)):
        begin = when.start + k * HALF
        dear = begin >= EVENING or weekend(when.day)
        half_cents += room.rate * (3 if dear else 2)
    return (half_cents + 1) // 2


def euros(cents: int) -> str:
    return f"{cents // 100}.{cents % 100:02}"
