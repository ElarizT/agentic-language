"""The working hours. A day has the shifts that were set for its weekday before it began."""
from clock import DAY, HOUR, MINUTE, Refused, number

WEEK = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")

# From and to, in seconds since the midnight at which its day begins. It can end on the next day.
Shift = tuple[int, int]


def point(text: str) -> int:
    parts = text.split(":")
    if [len(p) for p in parts] != [2, 2]:
        raise Refused("syntax")
    hours, minutes = (number(p, 2) for p in parts)
    if hours > 23 or minutes > 59:
        raise Refused("syntax")
    return hours * HOUR + minutes * MINUTE


def shift(text: str) -> Shift:
    """The shift that is written as `08:00-12:00`."""
    ends = text.split("-")
    if len(ends) != 2:
        raise Refused("syntax")
    a, b = point(ends[0]), DAY if ends[1] == "24:00" else point(ends[1])
    return a, b if b > a else b + DAY


class Hours:
    def __init__(self) -> None:
        # For each weekday: from which day on, and what. Later entries go before earlier ones.
        self.sets: list[list[tuple[int, list[Shift]]]] = [[(0, [(9 * HOUR, 17 * HOUR)] if d < 5 else [])] for d in range(7)]
        self.closed: set[int] = set()
        self.known: dict[int, list[Shift]] = {}     # what `pieces` has found out already

    def change(self, weekday: str, shifts: list[Shift], today: int) -> None:
        if weekday not in WEEK:
            raise Refused("syntax")
        d = WEEK.index(weekday)
        if not shifts and not any(s[-1][1] for i, s in enumerate(self.sets) if i != d):
            raise Refused("hours")
        self.sets[d].append((today + 1, shifts))
        self.known.clear()

    def close(self, day: int, today: int) -> None:
        if day <= today:
            raise Refused("day")
        self.closed.add(day)
        self.known.clear()

    def begun(self, day: int) -> list[Shift]:
        """The shifts that begin on a day."""
        if day < 0 or day in self.closed:
            return []
        return next(shifts for first, shifts in reversed(self.sets[day % 7]) if first <= day)

    def pieces(self, day: int) -> list[Shift]:
        """The working time of a day, in order and without overlaps."""
        if day not in self.known:
            found = [(a, min(b, DAY)) for a, b in self.begun(day)] + [(0, b - DAY) for _, b in self.begun(day - 1) if b > DAY]
            out: list[Shift] = []
            for a, b in sorted(found):
                if out and a <= out[-1][1]:
                    out[-1] = out[-1][0], max(b, out[-1][1])
                else:
                    out.append((a, b))
            self.known[day] = out
        return self.known[day]

    def between(self, a: int, b: int) -> int:
        """How many seconds of working time there are from a to b."""
        n = 0
        for day in range(a // DAY, b // DAY + 1):
            for x, y in self.pieces(day):
                n += max(0, min(b, day * DAY + y) - max(a, day * DAY + x))
        return n

    def after(self, t: int, n: int) -> int:
        """The time at which n seconds of working time have gone by since t."""
        day = t // DAY
        while n > 0:
            for x, y in self.pieces(day):
                start, end = max(t, day * DAY + x), day * DAY + y
                if 0 < n <= end - start:
                    return start + n
                n -= max(0, end - start)
            day += 1
        return t
