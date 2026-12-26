"""What a room costs."""
from plan import Room, Slot

HALF = 30
EVENING = 18 * 60        # a half hour from this time on costs more


def halves(when: Slot) -> int:
    """How many half hours are begun."""
    return (when.end - when.start + HALF - 1) // HALF


def price(room: Room, when: Slot) -> int:
    """In cents, rounded up. A half hour that begins at 18:00 or later, or on a Saturday or Sunday, costs half as much again."""
    units = 0                                   # in half cents: 2 for a normal half hour, 3 for a dearer one
    for k in range(halves(when)):
        start = when.start + k * HALF
        dear = start >= EVENING or (when.day - 1) % 7 >= 5
        units += 3 if dear else 2
    return -(-room.rate * units // 2)


def euros(cents: int) -> str:
    return f"{cents // 100}.{cents % 100:02}"
