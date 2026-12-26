"""What a room costs."""
from plan import Room, Slot

HALF = 30
EVENING = 18 * 60


def halves(when: Slot) -> int:
    """How many half hours are begun."""
    return (when.end - when.start + HALF - 1) // HALF


def price(room: Room, when: Slot) -> int:
    """In cents. In the evening and at the weekend, a half hour costs half as much again."""
    starts = range(when.start, when.end, HALF)
    late = len(starts) if when.day % 7 in (6, 0) else sum(s >= EVENING for s in starts)
    return halves(when) * room.rate + (late * room.rate + 1) // 2


def euros(cents: int) -> str:
    return f"{cents // 100}.{cents % 100:02}"
