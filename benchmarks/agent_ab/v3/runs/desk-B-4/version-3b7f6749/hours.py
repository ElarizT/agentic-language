"""The working hours: Monday to Friday from 09:00 to 17:00, until the log changes them.

Each weekday keeps its history of hours, so that a day gets the hours that were in force on it.
The working time of the days is worked out once, as spans within each day, and kept in a table
that is cut back when the hours change, so that a day is never counted in a second way.
"""
from bisect import bisect_left, bisect_right

from clock import DAY, HOUR, MINUTE, Refused, number

WEEKDAYS = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}


def clock_of(text: str, end: bool) -> int:
    """A time of day as a shift writes it: HH:MM, and 24:00 only as the end of a shift."""
    parts = text.split(":")
    if len(parts) != 2 or [len(p) for p in parts] != [2, 2]:
        raise Refused("syntax")
    hours, minutes = number(parts[0], 2), number(parts[1], 2)
    if minutes > 59 or (hours > 23 and not (end and hours == 24 and minutes == 0)):
        raise Refused("syntax")
    return hours * HOUR + minutes * MINUTE


def shift(text: str) -> tuple[int, int]:
    """A shift, HH:MM-HH:MM, as its beginning and its end in seconds from the start of its day."""
    parts = text.split("-")
    if len(parts) != 2:
        raise Refused("syntax")
    begin, end = clock_of(parts[0], False), clock_of(parts[1], True)
    return (begin, end if end > begin else end + DAY)


def merge(spans: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """The spans in order, with those that overlap counted as one."""
    out: list[tuple[int, int]] = []
    for s, e in sorted(spans):
        if out and s <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], e))
        else:
            out.append((s, e))
    return out


class Hours:
    def __init__(self) -> None:
        # Per weekday: the days from which each table of shifts is in force, and the tables.
        self.froms = {w: [0] for w in range(7)}
        self.tables = {w: [[shift("09:00-17:00")] if w < 5 else []] for w in range(7)}
        self.closed: set[int] = set()
        self.days: list[list[tuple[int, int]]] = []     # the working spans of each day, measured from its start
        self.pre = [0]                                  # pre[d]: the working seconds before day d

    def shifts(self, d: int) -> list[tuple[int, int]]:
        """The shifts that begin on day d."""
        if d in self.closed:
            return []
        w = d % 7
        return self.tables[w][bisect_right(self.froms[w], d) - 1]

    def truncate(self, today: int) -> None:
        """A change on day `today` only alters the days after it: forget the days that come later."""
        del self.days[today + 1:]
        del self.pre[today + 2:]

    def set_hours(self, today: int, w: int, spans: list[tuple[int, int]]) -> None:
        if not spans and all(not self.tables[v][-1] for v in range(7) if v != w):
            raise Refused("hours")
        self.froms[w].append(today + 1)
        self.tables[w].append(spans)
        self.truncate(today)

    def close(self, today: int, day: int) -> None:
        if day <= today:
            raise Refused("day")
        self.closed.add(day)
        self.truncate(today)

    def make_day(self, d: int) -> list[tuple[int, int]]:
        spans = [(b, min(e, DAY)) for b, e in self.shifts(d)]
        if d > 0:    # the part after midnight of the shifts of the day before
            spans += [(0, e - DAY) for _, e in self.shifts(d - 1) if e > DAY]
        return merge(spans)

    def ensure(self, d: int) -> None:
        """Work out the days up to and including d."""
        while len(self.days) <= d:
            spans = self.make_day(len(self.days))
            self.days.append(spans)
            self.pre.append(self.pre[-1] + sum(e - s for s, e in spans))

    def seconds_before(self, t: int) -> int:
        """The working seconds from day 0 up to the time t."""
        d, r = divmod(t, DAY)
        self.ensure(d)
        return self.pre[d] + sum(max(0, min(e, r) - s) for s, e in self.days[d])

    def between(self, a: int, b: int) -> int:
        """How many seconds of working time there are from a to b."""
        return max(0, self.seconds_before(b) - self.seconds_before(a))

    def after(self, t: int, n: int) -> int:
        """The time at which n seconds of working time have gone by since t."""
        if n <= 0:
            return t
        goal = self.seconds_before(t) + n
        while self.pre[-1] < goal:
            self.ensure(len(self.days))
        d = bisect_left(self.pre, goal) - 1
        r = goal - self.pre[d]
        spans = self.days[d]
        k = 0
        while r > spans[k][1] - spans[k][0]:
            r -= spans[k][1] - spans[k][0]
            k += 1
        return d * DAY + spans[k][0] + r
