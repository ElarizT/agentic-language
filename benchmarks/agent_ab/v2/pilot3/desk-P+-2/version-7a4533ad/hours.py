"""The working hours. At first Monday to Friday from 09:00 to 17:00; the log can change them.

A Week keeps the rules (per weekday: from which day on which shifts hold, and the closed days) and
builds, day by day and only when needed, the working seconds of each day, with prefix sums, so that
no second is looked at one by one.
"""
from bisect import bisect_left, bisect_right

from clock import DAY, HOUR, MINUTE, Refused, number

WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
START: list[list[tuple[int, int]]] = [[(9 * HOUR, 17 * HOUR)] if w < 5 else [] for w in range(7)]


def clock_of(text: str, end: bool) -> int:
    """A time of day as HH:MM; as an end, 24:00 is allowed."""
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


def shift(text: str) -> tuple[int, int]:
    """A shift HH:MM-HH:MM: seconds from the start of its day to its beginning and to its end.
    If the end is not later than the beginning, the end is on the next day (so it can be above DAY)."""
    if len(text) != 11 or text[5] != "-":
        raise Refused("syntax")
    b, e = clock_of(text[:5], False), clock_of(text[6:], True)
    return b, (e if e > b else e + DAY)


class Week:
    def __init__(self) -> None:
        self.days: list[list[int]] = [[0] for _ in range(7)]          # per weekday: from which day a rule holds
        self.shifts: list[list[list[tuple[int, int]]]] = [[START[w]] for w in range(7)]
        self.closed: set[int] = set()
        self.prof: list[tuple[list[int], list[int], list[int]]] = []  # per day: starts, ends, prefix sums
        self.cum: list[int] = [0]                                      # cum[D]: working seconds before day D
        self.version = 0
        self._period: tuple[int, int, list[tuple[list[int], list[int], list[int]]], list[int]] | None = None

    def setting(self, w: int, day: int) -> list[tuple[int, int]]:
        return self.shifts[w][bisect_right(self.days[w], day) - 1]

    def empty_after(self, w: int, shifts: list[tuple[int, int]]) -> bool:
        """Would no weekday have a shift, if weekday w got these shifts?"""
        return all(not (shifts if x == w else self.shifts[x][-1]) for x in range(7))

    def set_hours(self, day: int, w: int, shifts: list[tuple[int, int]]) -> None:
        """From the day after `day` on, weekday w has these shifts."""
        self.days[w].append(day + 1)
        self.shifts[w].append(shifts)
        del self.prof[day + 1:]
        del self.cum[day + 2:]
        self.version += 1

    def close(self, day: int) -> None:
        """No shift begins on this day."""
        self.closed.add(day)
        del self.prof[day:]
        del self.cum[day + 1:]
        self.version += 1

    def build(self, d: int) -> tuple[list[int], list[int], list[int]]:
        ivs: list[tuple[int, int]] = []
        if d >= 1 and d - 1 not in self.closed:          # shifts of the day before that run past midnight
            for b, e in self.setting((d - 1) % 7, d - 1):
                lo, hi = max(b - DAY, 0), min(e - DAY, DAY)
                if hi > lo:
                    ivs.append((lo, hi))
        if d not in self.closed:
            for b, e in self.setting(d % 7, d):
                if min(e, DAY) > b:
                    ivs.append((b, min(e, DAY)))
        ivs.sort()
        merged: list[list[int]] = []
        for lo, hi in ivs:
            if merged and lo <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], hi)
            else:
                merged.append([lo, hi])
        starts = [lo for lo, _ in merged]
        ends = [hi for _, hi in merged]
        prefix = [0]
        for lo, hi in merged:
            prefix.append(prefix[-1] + hi - lo)
        return starts, ends, prefix

    def extend(self, d: int) -> None:
        """Build the days up to and including d (only days before the periodic part are kept)."""
        while len(self.prof) <= d:
            p = self.build(len(self.prof))
            self.prof.append(p)
            self.cum.append(self.cum[-1] + p[2][-1])

    def period(self) -> tuple[int, list[tuple[list[int], list[int], list[int]]], list[int]]:
        """From the day P0 on, the days repeat every week: returns P0, the days of one week, and the
        working seconds before each of them (the last entry is the total of a week)."""
        if self._period is None or self._period[0] != self.version:
            last = max(max(d) for d in self.days)                # no rule changes from here on
            p0 = max(last, max(self.closed) + 1 if self.closed else 0) + 1
            week = [self.build(p0 + i) for i in range(7)]
            cum7 = [0]
            for p in week:
                cum7.append(cum7[-1] + p[2][-1])
            self._period = (self.version, p0, week, cum7)
        return self._period[1], self._period[2], self._period[3]

    @staticmethod
    def part(p: tuple[list[int], list[int], list[int]], r: int) -> int:
        """Working seconds before the offset r in the day with the profile p."""
        starts, ends, prefix = p
        i = bisect_left(starts, r) - 1
        return 0 if i < 0 else prefix[i] + min(ends[i], r) - starts[i]

    def count(self, t: int) -> int:
        """Working seconds before the time t."""
        d, r = divmod(t, DAY)
        p0, week, cum7 = self.period()
        if d < p0:
            self.extend(d)
            return self.cum[d] + self.part(self.prof[d], r)
        self.extend(p0 - 1)
        q, i = divmod(d - p0, 7)
        return self.cum[p0] + q * cum7[7] + cum7[i] + self.part(week[i], r)

    def between(self, a: int, b: int) -> int:
        """How many seconds of working time there are from a to b."""
        return self.count(b) - self.count(a) if b > a else 0

    def after(self, t: int, n: int) -> int:
        """The time at which n seconds of working time have gone by since t."""
        if n <= 0:
            return t
        target = self.count(t) + n
        p0, week, cum7 = self.period()
        while self.cum[-1] < target and len(self.prof) < p0:
            self.extend(min(len(self.prof) + 256, p0 - 1))     # only as many days as needed
        base = self.cum[-1]
        if target <= base:
            d = bisect_left(self.cum, target) - 1      # cum[d] < target <= cum[d + 1]
            r = target - self.cum[d]
            starts, _, prefix = self.prof[d]
            j = bisect_left(prefix, r) - 1             # prefix[j] < r <= prefix[j + 1]
            return d * DAY + starts[j] + (r - prefix[j])
        q, rest = divmod(target - base - 1, cum7[7])
        rest += 1                                      # 1 .. the working seconds of a week
        i = bisect_left(cum7, rest) - 1
        r = rest - cum7[i]
        starts, _, prefix = week[i]
        j = bisect_left(prefix, r) - 1
        return (p0 + 7 * q + i) * DAY + starts[j] + (r - prefix[j])


# The first version, with the fixed hours, second by second; kept to compare with.
def fixed_works(t: int) -> bool:
    return t // DAY % 7 < 5 and 9 * HOUR <= t % DAY < 17 * HOUR


def fixed_between(a: int, b: int) -> int:
    return sum(1 for t in range(a, b) if fixed_works(t))


def fixed_after(t: int, n: int) -> int:
    while n > 0:
        if fixed_works(t):
            n -= 1
        t += 1
    return t
