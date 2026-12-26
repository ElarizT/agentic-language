"""What a room costs."""
from plan import Room, Slot

HALF = 30


def price(room: Room, when: Slot) -> int:
    """In cents, rounded up. Half hours that begin at 18:00 or later, and all half hours on a weekend, cost half as much again."""
    weekend = (when.day - 1) % 7 >= 5          # day 1 is a Monday
    units = sum(room.rate * (3 if weekend or start >= 18 * 60 else 2) for start in range(when.start, when.end, HALF))
    return -(-units // 2)                       # units are half cents


def euros(cents: int) -> str:
    return f"{cents // 100}.{cents % 100:02}"
