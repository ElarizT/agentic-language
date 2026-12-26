"""The working hours: for each weekday its shifts, and the days that are closed; and the working time between two times."""
from bisect import bisect_left

from clock import DAY, HOUR, MINUTE, Refused, number

WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


def clock_of(text: str, end: bool) -> int:
    """A time of day as HH:MM; as an end, also 24:00."""
    if len(text) != 5 or text[2] != ":":
        raise Refused("syntax")
    hours, minutes = number(text[:2], 2), number(text[3:], 2)
    if minutes > 59 or (hours > 23 and not (end and hours == 24 and minutes == 0)):
        raise Refused("syntax")
    return hours * HOUR + minutes * MINUTE


def shift(text: str) -> tuple[int, int]:
    """A shift as HH:MM-HH:MM; an end that is not later than the beginning is on the next day."""
    begin, sep, end = text.partition("-")
    if not sep:
        raise Refused("syntax")
    start, stop = clock_of(begin, False), clock_of(end, True)
    return (start, stop if stop > start else stop + DAY)


def merge(parts: list[tuple[int, int]]) -> list[list[int]]:
    """The union of the intervals, as sorted disjoint [start, end]."""
    merged: list[list[int]] = []
    for s, e in sorted(parts):
        if merged and s <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    return merged


class Schedule:
    """Which seconds work. Day d has `shifts[d]`, the shifts that begin on it, and `spans[d]`, its working
    spans as offsets from its midnight (a shift that runs past midnight counts after it). `cum[k]` is the
    working time of the days before day k. Days are worked out when they are needed; a change drops the days it touches."""

    def __init__(self) -> None:
        self.table: list[list[tuple[int, int]]] = [[(9 * HOUR, 17 * HOUR)] for _ in range(5)] + [[] for _ in range(2)]
        self.closed: set[int] = set()
        self.shifts: list[list[tuple[int, int]]] = []
        self.spans: list[list[list[int]]] = []
        self.cum: list[int] = [0]

    def _spans(self, d: int) -> list[list[int]]:
        parts = [(s, min(e, DAY)) for s, e in self.shifts[d]]
        if d > 0:
            parts += [(0, e - DAY) for _, e in self.shifts[d - 1] if e > DAY]
        return merge(parts)

    def _extend(self, n: int) -> None:
        """Work out the days 0 up to n - 1."""
        while len(self.spans) < n:
            d = len(self.spans)
            self.shifts.append([] if d in self.closed else self.table[d % 7])
            self.spans.append(self._spans(d))
            self.cum.append(self.cum[-1] + sum(e - s for s, e in self.spans[d]))

    def _cut(self, day: int) -> None:
        """Drop the days from `day` on; they have to be worked out again."""
        del self.shifts[day:]
        del self.spans[day:]
        del self.cum[day + 1:]

    def upto(self, t: int) -> int:
        """The working seconds from the start of day 0 up to the time t."""
        d, o = divmod(t, DAY)
        self._extend(d + 1)
        return self.cum[d] + sum(max(0, min(e, o) - s) for s, e in self.spans[d])

    def between(self, a: int, b: int) -> int:
        """How many seconds of working time there are from a to b."""
        return self.upto(b) - self.upto(a) if a < b else 0

    def after(self, t: int, n: int) -> int:
        """The time at which n seconds of working time have gone by since t."""
        if n <= 0:
            return t
        target = self.upto(t) + n
        while self.cum[-1] < target:
            self._extend(2 * len(self.spans) + 1)
        d = bisect_left(self.cum, target) - 1
        left = target - self.cum[d]
        for s, e in self.spans[d]:
            if left <= e - s:
                return d * DAY + s + left
            left -= e - s
        raise AssertionError("the day has no working time")

    def set_hours(self, day: int, weekday: int, shifts: list[tuple[int, int]]) -> None:
        """From the day after `day` on, the weekday has these shifts; the days up to `day` keep theirs."""
        self._extend(day + 1)
        self.table[weekday] = shifts
        self._cut(day + 1)

    def close(self, day: int) -> None:
        """No shift begins on this day from now on."""
        self.closed.add(day)
        self._cut(day)


SCHEDULE = Schedule()


def between(a: int, b: int) -> int:
    return SCHEDULE.between(a, b)


def after(t: int, n: int) -> int:
    return SCHEDULE.after(t, n)
