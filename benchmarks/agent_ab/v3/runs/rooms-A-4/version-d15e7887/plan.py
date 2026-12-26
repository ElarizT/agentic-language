"""The rooms and when they are taken."""
from dataclasses import dataclass, field

from command import Refused

REST = 15               # minutes between two bookings of a room, unless they are by the same person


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


@dataclass
class Room:
    name: str
    seats: int
    rate: int               # cents for half an hour
    bookings: "list[Booking]" = field(default_factory=list)

    def is_free(self, when: Slot, who: "str | None" = None, but: "Booking | None" = None) -> bool:
        """Can `who` (None: anybody) take the room at this time, ignoring the booking `but`?"""
        for b in self.bookings:
            if b is but or b.when.day != when.day:
                continue
            if who is not None and b.who == who:
                if b.when.meets(when):
                    return False
            elif when.start < b.when.end + REST and b.when.start < when.end + REST:
                return False
        return True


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
        """The rooms that have enough seats and are free for `who` (None: for everybody)."""
        return [r for r in self.rooms.values() if r.seats >= seats and r.is_free(when, who)]
