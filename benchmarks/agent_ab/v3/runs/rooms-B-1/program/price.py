"""What a room costs."""
from plan import Room, Slot

HALF = 30


def halves(when: Slot) -> int:
    """How many half hours are begun."""
    return (when.end - when.start + HALF - 1) // HALF


def price(room: Room, when: Slot) -> int:
    """In cents, rounded up. Half hours from 18:00 on, and all half hours on a Saturday or Sunday, cost half as much again (once at most)."""
    units = 0                   # in halves of a half-hour's rate
    for i in range(halves(when)):
        start = when.start + HALF * i
        dearer = start >= 18 * 60 or (when.day - 1) % 7 >= 5
        units += 3 if dearer else 2
    return (room.rate * units + 1) // 2



def euros(cents: int) -> str:
    return f"{cents // 100}.{cents % 100:02}"
