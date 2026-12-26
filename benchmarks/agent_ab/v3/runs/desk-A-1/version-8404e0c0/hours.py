"""The working hours. At first Monday to Friday, from 09:00 to 17:00; the log can change them.

A change of the hours of a weekday holds for the days after the day on which it was made;
the days up to then keep the hours that they had. A holiday takes away the shifts that begin on it.
"""
from bisect import bisect_left

from clock import DAY, HOUR, MINUTE, Refused, number

WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
FROM = 9 * HOUR
TO = 17 * HOUR

Shift = tuple[int, int]     # from the start on its day to the end; the end may lie past the day


def clock_of_day(text: str, end: bool) -> int:
    """HH:MM as seconds of the day; as an end, 24:00 is the end of the day."""
    if len(text) != 5 or text[2] != ":":
        raise Refused("syntax")
    h, m = number(text[:2], 2), number(text[3:], 2)
    if end and (h, m) == (24, 0):
        return DAY
    if h > 23 or m > 59:
        raise Refused("syntax")
    return h * HOUR + m * MINUTE


def shift(text: str) -> Shift:
    """HH:MM-HH:MM; an end that is not later than the start is on the next day."""
    parts = text.split("-")
    if len(parts) != 2:
        raise Refused("syntax")
    s, e = clock_of_day(parts[0], False), clock_of_day(parts[1], True)
    if e <= s:
        e += DAY
    return s, e


class Calendar:
    """The hours of every day. Day d has the hours that the latest change before it gave its weekday."""

    def __init__(self) -> None:
        # for each weekday: the days from which each setting holds (sorted), and the settings
        self.since: list[list[int]] = [[-1] for _ in range(7)]
        self.settings: list[list[list[Shift]]] = [
            [[(FROM, TO)] if w < 5 else []] for w in range(7)]
        self.closed: set[int] = set()
        self.memo: list[list[tuple[int, int]] | None] = []    # the merged working seconds of each day
        self.prefix: list[int] = [0]    # prefix[d]: working seconds of the days before d

    def latest(self) -> list[list[Shift]]:
        return [self.settings[w][-1] for w in range(7)]

    def shifts(self, d: int) -> list[Shift]:
        """The shifts that begin on day d, if it is not a holiday."""
        w = d % 7
        return self.settings[w][bisect_left(self.since[w], d) - 1]

    def intervals(self, d: int) -> list[tuple[int, int]]:
        """The working seconds of day d, as merged intervals within the day."""
        if d < len(self.memo) and self.memo[d] is not None:
            return self.memo[d]  # type: ignore[return-value]
        parts: list[tuple[int, int]] = []
        if d not in self.closed:
            parts += [(s, min(e, DAY)) for s, e in self.shifts(d)]
        if d >= 1 and d - 1 not in self.closed:
            parts += [(0, e - DAY) for s, e in self.shifts(d - 1) if e > DAY]
        parts.sort()
        merged: list[tuple[int, int]] = []
        for a, b in parts:
            if merged and a <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(b, merged[-1][1]))
            else:
                merged.append((a, b))
        self.memo += [None] * (d + 1 - len(self.memo))
        self.memo[d] = merged
        return merged

    def _ensure(self, d: int) -> None:
        p = self.prefix
        while len(p) <= d:
            n = len(p) - 1
            p.append(p[-1] + sum(b - a for a, b in self.intervals(n)))

    def _cum(self, t: int) -> int:
        """The working seconds before the time t."""
        d, s = divmod(t, DAY)
        self._ensure(d)
        return self.prefix[d] + sum(max(0, min(b, s) - a) for a, b in self.intervals(d))

    def between(self, a: int, b: int) -> int:
        """How many seconds of working time there are from a to b."""
        return self._cum(b) - self._cum(a) if b > a else 0

    def after(self, t: int, n: int) -> int:
        """The time at which n seconds of working time have gone by since t."""
        if n <= 0:
            return t
        target = self._cum(t) + n
        p = self.prefix
        while p[-1] < target:
            self._ensure(len(p))
        d = bisect_left(p, target) - 1     # p[d] < target <= p[d + 1]
        k = target - p[d]
        for a, b in self.intervals(d):
            if k <= b - a:
                return d * DAY + a + k
            k -= b - a
        raise AssertionError("no working second found")

    def _forget(self, first: int) -> None:
        """Forget what the days from `first` on have been worked out to be."""
        del self.prefix[first + 1:]
        del self.memo[first:]

    def set_hours(self, t: int, w: int, shifts: list[Shift]) -> None:
        """From the day of t on, weekday w (0 is Monday) has these shifts, after that day."""
        day = t // DAY
        self.since[w].append(day)
        self.settings[w].append(shifts)
        self._forget(day + 1)

    def close(self, t: int, day: int) -> None:
        """Day `day` is a holiday: no shift begins on it."""
        self.closed.add(day)
        self._forget(day)
