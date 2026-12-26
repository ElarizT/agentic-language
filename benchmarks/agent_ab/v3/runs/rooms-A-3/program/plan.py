"""The rooms and when they are taken."""
from dataclasses import dataclass, field

from command import Refused


@dataclass(frozen=True)
class Slot:
    """A part of a day."""
    day: int                # 1 is a Monday
    start: int              # in minutes
    end: int

    def meets(self, other: "Slot") -> bool:
        return self.day == other.day and self.start < other.end and other.start < self.end


def slot(day: int, start: int, end: int) -> Slot:
    if end <= start:
        raise Refused("time")
    return Slot(day, start, end)


GAP = 15                    # minutes between two bookings of a room by different people


def clashes(b: "Booking", when: "Slot", who: "str | None") -> bool:
    """Would `who` at `when` clash with booking `b`? The same person may follow directly;
    anybody else (and `who` None, meaning everybody) needs GAP minutes between."""
    if b.when.day != when.day:
        return False
    if b.who == who:
        return b.when.start < when.end and when.start < b.when.end
    return b.when.start < when.end + GAP and when.start < b.when.end + GAP


@dataclass
class Room:
    name: str
    seats: int
    rate: int               # cents for half an hour
    bookings: "list[Booking]" = field(default_factory=list)

    def is_free(self, when: Slot, who: "str | None", but: "Booking | None" = None) -> bool:
        """Can `who` have it at this time, ignoring the booking `but`?"""
        return not any(clashes(b, when, who) for b in self.bookings if b is not but)


@dataclass
class Booking:
    number: int
    who: str
    room: Room
    when: Slot
    price: int


class Plan:
    def __init__(self) -> None:
        self.rooms: dict[str, Room] = {}            # in the order in which they were added
        self.bookings: dict[int, Booking] = {}      # by their numbers
        self.made = 0                               # how many there have been

    def room(self, name: str) -> Room:
        if name not in self.rooms:
            raise Refused("room")
        return self.rooms[name]

    def booking(self, n: int) -> Booking:
        if n not in self.bookings:
            raise Refused("booking")
        return self.bookings[n]

    def add_room(self, name: str, seats: int, rate: int) -> None:
        if name in self.rooms:
            raise Refused("exists")
        self.rooms[name] = Room(name, seats, rate)

    def free(self, when: Slot, seats: int, who: "str | None" = None) -> list[Room]:
        """The rooms that have enough seats and are free for `who` (for everybody if None)."""
        return [r for r in self.rooms.values() if r.seats >= seats and r.is_free(when, who)]
