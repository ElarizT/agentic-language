"""The working hours. At first Monday to Friday from 09:00 to 17:00; the log changes them.

A shift belongs to the day on which it begins; its part after midnight counts too. The work of a
day is the union of its own shifts and of the part after midnight of the shifts of the day before.
A day is only changed by the log for days after the day of the change, so the past never changes.
"""
import bisect

from clock import DAY, HOUR, MINUTE, Refused, number

WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
FROM = 9 * HOUR         # the old, fixed hours
TO = 17 * HOUR

Shift = tuple[int, int]         # begin, and end as seconds after the begin of the day it starts on
Week = tuple[tuple[Shift, ...], ...]    # the shifts of each weekday, Monday first


def works_fixed(t: int) -> bool:
    """Old version: does somebody work in the second that begins at t, with the fixed hours?"""
    return t // DAY % 7 < 5 and FROM <= t % DAY < TO


def between_fixed(a: int, b: int) -> int:
    """Old version: seconds of working time from a to b, counted one by one."""
    n = 0
    for t in range(a, b):
        if works_fixed(t):
            n += 1
    return n


def after_fixed(t: int, n: int) -> int:
    """Old version: the time at which n seconds of working time have gone by since t."""
    while n > 0:
        if works_fixed(t):
            n -= 1
        t += 1
    return t


def hhmm(text: str, end: bool) -> int:
    """A time of day `HH:MM` in seconds; an end may be 24:00."""
    if len(text) != 5 or text[2] != ":":
        raise Refused("syntax")
    hours, minutes = number(text[:2], 2), number(text[3:], 2)
    if minutes > 59:
        raise Refused("syntax")
    if end and hours == 24 and minutes == 0:
        return DAY
    if hours > 23:
        raise Refused("syntax")
    return hours * HOUR + minutes * MINUTE


def shift(text: str) -> Shift:
    """A shift `HH:MM-HH:MM`; if the end is not later than the begin, it ends on the next day."""
    parts = text.split("-")
    if len(parts) != 2:
        raise Refused("syntax")
    begin, end = hhmm(parts[0], False), hhmm(parts[1], True)
    if end <= begin:
        end += DAY
    return begin, end


def initial_week() -> Week:
    return tuple(((FROM, TO),) if w < 5 else () for w in range(7))


class Schedule:
    """The working hours from the start of the log on. Day d has the hours of its weekday as they
    were set by the last change on a day before d; closed days have no shift beginning on them.

    marks: the days whose work may differ from the day before in a way that is not a weekly
    pattern (an epoch starts, a day is closed or the day after one). Between two marks the
    work of a day depends only on its weekday. totals[i] is the work before marks[i]."""

    def __init__(self) -> None:
        self.starts: list[int] = [0]            # the first day of each stretch of hours
        self.weeks: list[Week] = [initial_week()]
        self.closed: set[int] = set()
        self.marks: list[int] = [0]
        self.totals: list[int] = [0]
        self.profiles: dict[int, list[int]] = {}
        self.version = 0                        # goes up with every change of the hours

    def shifts(self, d: int) -> tuple[Shift, ...]:
        """The shifts that begin on day d."""
        if d < 0 or d in self.closed:
            return ()
        i = bisect.bisect_right(self.starts, d) - 1
        return self.weeks[i][d % 7]

    def day(self, d: int) -> list[tuple[int, int]]:
        """The working seconds of day d, as sorted disjoint intervals within the day."""
        found = [(b, min(e, DAY)) for b, e in self.shifts(d)]
        found += [(0, e - DAY) for _, e in self.shifts(d - 1) if e > DAY]
        found.sort()
        merged: list[tuple[int, int]] = []
        for lo, hi in found:
            if merged and lo <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(hi, merged[-1][1]))
            else:
                merged.append((lo, hi))
        return merged

    def m(self, d: int) -> int:
        return sum(hi - lo for lo, hi in self.day(d))

    def profile(self, a: int) -> list[int]:
        """The work of the seven days from a, which has no mark in between."""
        p = self.profiles.get(a)
        if p is None:
            p = [self.m(a + i) for i in range(7)]
            self.profiles[a] = p
        return p

    def blocksum(self, a: int, b: int) -> int:
        """The work of the days from a up to b, which have no mark in between."""
        n = b - a
        if n <= 0:
            return 0
        if n < 7:
            return sum(self.m(d) for d in range(a, b))
        prof = self.profile(a)
        full, rem = divmod(n, 7)
        return full * sum(prof) + sum(prof[:rem])

    def total_at(self, i: int) -> int:
        """The work before marks[i]."""
        while len(self.totals) <= i:
            j = len(self.totals) - 1
            s, nxt = self.marks[j], self.marks[j + 1]
            self.totals.append(self.totals[j] + self.m(s) + self.blocksum(s + 1, nxt))
        return self.totals[i]

    def total(self, d: int) -> int:
        """The work of all days before the day d."""
        if d <= 0:
            return 0
        i = bisect.bisect_right(self.marks, d) - 1
        s = self.marks[i]
        base = self.total_at(i)
        if s == d:
            return base
        return base + self.m(s) + self.blocksum(s + 1, d)

    def upto(self, t: int) -> int:
        """The working seconds from time 0 up to the time t."""
        d, r = divmod(t, DAY)
        n = self.total(d)
        for lo, hi in self.day(d):
            if r > lo:
                n += min(hi, r) - lo
        return n

    def between(self, a: int, b: int) -> int:
        """How many seconds of working time there are from a to b."""
        return self.upto(b) - self.upto(a) if b > a else 0

    def after(self, t: int, n: int) -> int:
        """The time at which n seconds of working time have gone by since t."""
        if n <= 0:
            return t
        target = self.upto(t) + n
        lo = hi = t // DAY
        step = 1
        while self.total(hi + 1) < target:
            lo = hi + 1
            hi += step
            step *= 2
        while lo < hi:
            mid = (lo + hi) // 2
            if self.total(mid + 1) >= target:
                hi = mid
            else:
                lo = mid + 1
        need = target - self.total(lo)
        cum = 0
        for a, b in self.day(lo):
            if cum + (b - a) >= need:
                return lo * DAY + a + (need - cum)
            cum += b - a
        raise AssertionError("the day has less work than the total says")

    def changed(self, d: int) -> None:
        """The work of the days from d on may be different now."""
        self.version += 1
        n = bisect.bisect_right(self.marks, d)
        del self.totals[n:]
        for key in [k for k in self.profiles if k >= d - 7]:
            del self.profiles[key]

    def mark(self, d: int) -> None:
        if d not in self.marks:
            bisect.insort(self.marks, d)

    def set_hours(self, day: int, w: int, shifts: tuple[Shift, ...]) -> None:
        """From the day after `day` on, the weekday w has these shifts."""
        week = list(self.weeks[-1])
        week[w] = shifts
        if not any(week):
            raise Refused("hours")
        d = day + 1
        if self.starts[-1] == d:
            self.weeks[-1] = tuple(week)
        else:
            self.starts.append(d)
            self.weeks.append(tuple(week))
        self.changed(d)
        self.mark(d)

    def close(self, x: int) -> None:
        """No shift begins on the day x any more."""
        self.closed.add(x)
        self.changed(x)
        self.mark(x)
        self.mark(x + 1)
