"""The working hours: Monday to Friday, from 09:00 to 17:00, unless the log changes them.

`between` and `after` are fast: they work with the shifts of each day, not second by second.
`works`, `between_old` and `after_old` are the first version, kept to compare the two."""
from bisect import bisect_left

from clock import DAY, HOUR, MINUTE, Refused, number

FROM = 9 * HOUR
TO = 17 * HOUR
WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


def works(t: int) -> bool:
    """Does somebody work in the second that begins at t?"""
    return t // DAY % 7 < 5 and FROM <= t % DAY < TO


def between_old(a: int, b: int) -> int:
    n = 0
    for t in range(a, b):
        if works(t):
            n += 1
    return n


def after_old(t: int, n: int) -> int:
    while n > 0:
        if works(t):
            n -= 1
        t += 1
    return t


def minutes(text: str, end: bool) -> int:
    """`HH:MM` in minutes after midnight; `24:00` only as an end."""
    fields = text.split(":")
    if [len(f) for f in fields] != [2, 2]:
        raise Refused("syntax")
    hours, mins = number(fields[0], 2), number(fields[1], 2)
    if mins > 59 or hours > 24 or (hours == 24 and (mins or not end)):
        raise Refused("syntax")
    return hours * 60 + mins


def shift_of(text: str) -> tuple[int, int]:
    """A shift `HH:MM-HH:MM` as (begin, end) in seconds from the start of its day; the end may be past midnight."""
    parts = text.split("-")
    if len(parts) != 2:
        raise Refused("syntax")
    begin = minutes(parts[0], False) * MINUTE
    end = minutes(parts[1], True) * MINUTE
    if end <= begin:
        end += DAY
    return begin, end


class Schedule:
    """The shifts of each weekday from each change on, and the days that are closed.

    Day d holds the shifts that begin on it; the part of them after midnight counts on day d+1.
    `built[d]` is the working time of day d: its sorted disjoint intervals, and the prefix sums of their lengths.
    `cum[d]` is the working time before day d."""

    def __init__(self) -> None:
        # per weekday: the days of the changes, and the shifts that they set; the first is the default
        self.days: list[list[int]] = [[-1] for _ in range(7)]
        self.shifts: list[list[list[tuple[int, int]]]] = [[[(FROM, TO)] if w < 5 else []] for w in range(7)]
        self.closed: set[int] = set()
        self.built: list[tuple[list[int], list[int], list[int]]] = []
        self.cum: list[int] = [0]

    def shifts_on(self, d: int) -> list[tuple[int, int]]:
        if d in self.closed:
            return []
        w = d % 7
        return self.shifts[w][bisect_left(self.days[w], d) - 1]

    def build(self) -> None:
        d = len(self.built)
        segs = [(b, min(e, DAY)) for b, e in self.shifts_on(d)]
        if d > 0:
            segs += [(0, e - DAY) for b, e in self.shifts_on(d - 1) if e > DAY]
        merged: list[list[int]] = []
        for a, z in sorted(segs):
            if merged and a <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], z)
            else:
                merged.append([a, z])
        starts = [a for a, _ in merged]
        ends = [z for _, z in merged]
        pref = [0]
        for a, z in merged:
            pref.append(pref[-1] + z - a)
        self.built.append((starts, ends, pref))
        self.cum.append(self.cum[-1] + pref[-1])

    def ensure(self, d: int) -> None:
        while len(self.built) <= d:
            self.build()

    def before(self, t: int) -> int:
        """The working time from day 0 up to t."""
        d = t // DAY
        self.ensure(d)
        starts, ends, pref = self.built[d]
        x = t % DAY
        k = bisect_left(starts, x)
        if k == 0:
            return self.cum[d]
        return self.cum[d] + pref[k] - max(0, ends[k - 1] - x)

    def between(self, a: int, b: int) -> int:
        if b <= a:
            return 0
        return self.before(b) - self.before(a)

    def after(self, t: int, n: int) -> int:
        if n <= 0:
            return t
        target = self.before(t) + n
        while self.cum[-1] < target:
            self.build()
        d = bisect_left(self.cum, target) - 1
        r = target - self.cum[d]
        starts, ends, pref = self.built[d]
        k = bisect_left(pref, r) - 1
        return d * DAY + starts[k] + r - pref[k]

    def truncate(self, today: int) -> None:
        """Forget the days after `today`: a change on today leaves them to be built again."""
        n = min(len(self.built), today + 1)
        del self.built[n:]
        del self.cum[n + 1:]

    def set_hours(self, today: int, w: int, shifts: list[tuple[int, int]]) -> None:
        latest = [self.shifts[v][-1] for v in range(7)]
        latest[w] = shifts
        if not any(latest):
            raise Refused("hours")
        self.days[w].append(today)
        self.shifts[w].append(shifts)
        self.truncate(today)

    def close(self, today: int, day: int) -> None:
        if day <= today:
            raise Refused("day")
        self.closed.add(day)
        self.truncate(today)


SCHEDULE = Schedule()


def between(a: int, b: int) -> int:
    """How many seconds of working time there are from a to b."""
    return SCHEDULE.between(a, b)


def after(t: int, n: int) -> int:
    """The time at which n seconds of working time have gone by since t."""
    return SCHEDULE.after(t, n)
