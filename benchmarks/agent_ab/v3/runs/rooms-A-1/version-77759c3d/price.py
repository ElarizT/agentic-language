"""What a room costs."""
from plan import Room, Slot

HALF = 30
EVENING = 18 * 60       # half hours that begin from this minute on cost more



def halves(when: Slot) -> int:
    """How many half hours are begun."""
    return (when.end - when.start + HALF - 1) // HALF


def extra(when: Slot, begin: int) -> bool:
    """Does the half hour that begins at this minute cost half as much again? Day 1 is a Monday."""
    return begin >= EVENING or when.day % 7 in (0, 6)


def price(room: Room, when: Slot) -> int:
    """In cents, rounded up to a whole cent."""
    dear = sum(extra(when, when.start + HALF * i) for i in range(halves(when)))
    cheap = halves(when) - dear
    half_cents = room.rate * (2 * cheap + 3 * dear)
    return -(-half_cents // 2)


def euros(cents: int) -> str:
    return f"{cents // 100}.{cents % 100:02}"
