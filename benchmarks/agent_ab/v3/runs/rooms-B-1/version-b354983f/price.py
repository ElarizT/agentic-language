"""What a room costs."""
from plan import Room, Slot

HALF = 30


def halves(when: Slot) -> int:
    """How many half hours are begun."""
    return (when.end - when.start + HALF - 1) // HALF


def price(room: Room, when: Slot) -> int:
    """In cents."""
    return halves(when) * room.rate


def euros(cents: int) -> str:
    return f"{cents // 100}.{cents % 100:02}"
