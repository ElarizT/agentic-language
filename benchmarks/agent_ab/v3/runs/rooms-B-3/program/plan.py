"""The rooms and when they are taken."""
from dataclasses import dataclass, field

from command import Refused
REST = 15                # minutes between two bookings of a room


@dataclass(frozen=True)
class Slot:
    """A part of a day."""
    day: int                # 1 is a Monday
    start: int              # in minutes
    end: int

    def clashes(self, other: "Slot", same: bool) -> bool:
        """Do the two get in each other's way? Somebody else needs the rest in between; the same person may follow directly."""
        if self.day != other.day:
            return False
        gap = max(other.start - self.end, self.start - other.end)
        if gap < 0:
            return True
        if gap >= REST:
            return False
        return gap > 0 or not same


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
        """Is there no booking that gets in the way of this one, except perhaps this one? Without a name, the room must be free for everybody."""
        return not any(b.when.clashes(when, b.who == who) for b in self.bookings if b is not but)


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
        """The rooms that have enough seats and are free for this person (for everybody, without a name)."""
        return [r for r in self.rooms.values() if r.seats >= seats and r.is_free(when, who)]
