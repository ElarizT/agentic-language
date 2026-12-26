"""The rooms and when they are taken."""
from dataclasses import dataclass, field

from command import Refused

GAP = 15                    # minutes between two bookings of a room, unless they are by the same person


@dataclass(frozen=True)
class Slot:
    """A part of a day."""
    day: int                # 1 is a Monday
    start: int              # in minutes
    end: int

    def meets(self, other: "Slot", gap: int = 0) -> bool:
        """Do they overlap, or come closer to each other than the gap?"""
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

    def is_free(self, when: Slot, but: "Booking | None" = None, who: "str | None" = None) -> bool:
        """Is there no booking in the way, except perhaps this one? The same person may follow directly; anybody else needs a gap. Without a person, everybody needs a gap."""
        return not any(b.when.meets(when, 0 if b.who == who else GAP) for b in self.bookings if b is not but)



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
        """The rooms that have enough seats and are free for this person."""
        return [r for r in self.rooms.values() if r.seats >= seats and r.is_free(when, who=who)]

