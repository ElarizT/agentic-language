"""The rooms and when they are taken."""
from dataclasses import dataclass, field

from command import Refused

CLEANING = 15               # minutes


@dataclass(frozen=True)
class Slot:
    """A part of a day."""
    day: int                # 1 is a Monday
    start: int              # in minutes
    end: int

    def meets(self, other: "Slot", gap: int) -> bool:
        """Is there less than so many minutes between the two?"""
        return self.day == other.day and self.start < other.end + gap and other.start < self.end + gap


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

    def is_free(self, when: Slot, who: str | None, but: "Booking | None" = None) -> bool:
        """Can somebody, or everybody, have the room at this time? One booking can be left out."""
        return not any(b.when.meets(when, 0 if b.who == who else CLEANING) for b in self.bookings if b is not but)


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

    def free(self, when: Slot, seats: int, who: str | None = None) -> list[Room]:
        """The rooms that have enough seats and that somebody, or everybody, can have."""
        return [r for r in self.rooms.values() if r.seats >= seats and r.is_free(when, who)]
