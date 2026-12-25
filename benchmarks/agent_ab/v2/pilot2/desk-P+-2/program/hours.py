"""The working hours: the shifts of each weekday from some day on, and the days that are closed.

Working time is counted per day, with prefix sums over the days, so that no second is visited one by one.
"""
from bisect import bisect_right

from clock import DAY, HOUR, MINUTE, Refused, number

WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
Shift = tuple[int, int]     # seconds after the start of the day the shift belongs to; the end can pass midnight
DEFAULT: tuple[tuple[Shift, ...], ...] = tuple(((9 * HOUR, 17 * HOUR),) if w < 5 else () for w in range(7))


def clock_time(text: str) -> int:
    """A time of day as it is written in a shift: `HH:MM`."""
    parts = text.split(":")
    if [len(p) for p in parts] != [2, 2]:
        raise Refused("syntax")
    hours, minutes = (number(p, 2) for p in parts)
    if hours > 23 or minutes > 59:
        raise Refused("syntax")
    return hours * HOUR + minutes * MINUTE


def shift(text: str) -> Shift:
    """A shift as it is written: `HH:MM-HH:MM`, the end may be `24:00`."""
    parts = text.split("-")
    if len(parts) != 2:
        raise Refused("syntax")
    begin = clock_time(parts[0])
    end = DAY if parts[1] == "24:00" else clock_time(parts[1])
    return (begin, end if end > begin else end + DAY)


class Schedule:
    def __init__(self) -> None:
        self.changed: list[list[int]] = [[] for _ in range(7)]          # per weekday: the days of the changes
        self.shifts: list[list[tuple[Shift, ...]]] = [[] for _ in range(7)]
        self.closed: set[int] = set()
        self.last = -1                  # no day after this one has a change of its own
        self.sums: list[int] = [0]      # sums[d]: working seconds before the day d
        self.days: dict[tuple[tuple[Shift, ...], tuple[Shift, ...]], tuple[tuple[Shift, ...], int]] = {}

    def latest(self, w: int) -> tuple[Shift, ...]:
        return self.shifts[w][-1] if self.shifts[w] else DEFAULT[w]

    def possible(self, w: int, shifts: list[Shift]) -> bool:
        """Would some weekday still have a shift if weekday w got these shifts?"""
        return bool(shifts) or any(self.latest(v) for v in range(7) if v != w)

    def config(self, d: int) -> tuple[Shift, ...]:
        """The shifts that begin on day d."""
        if d < 0 or d in self.closed:
            return ()
        w = d % 7
        i = bisect_right(self.changed[w], d)    # the changes that reach day d
        return DEFAULT[w] if i == 0 else self.shifts[w][i - 1]

    def _changed(self, first: int) -> None:
        """Days from `first` on may have new hours: the sums up to there stay."""
        del self.sums[first + 1:]
        self.last = max(self.last, first)

    def set_hours(self, d0: int, w: int, shifts: list[Shift]) -> None:
        self.changed[w].append(d0 + 1)
        self.shifts[w].append(tuple(shifts))
        self._changed(d0 + 1)

    def close_day(self, day: int) -> None:
        self.closed.add(day)
        self._changed(day)

    def _day(self, d: int) -> tuple[tuple[Shift, ...], int]:
        """The working shifts of day d, within the day, and their length in seconds."""
        key = (self.config(d - 1), self.config(d))
        found = self.days.get(key)
        if found is None:
            parts: list[Shift] = []
            for a, b in key[0]:
                if max(a - DAY, 0) < min(b - DAY, DAY):
                    parts.append((max(a - DAY, 0), min(b - DAY, DAY)))
            for a, b in key[1]:
                if max(a, 0) < min(b, DAY):
                    parts.append((max(a, 0), min(b, DAY)))
            merged: list[Shift] = []
            for lo, hi in sorted(parts):
                if merged and lo <= merged[-1][1]:
                    merged[-1] = (merged[-1][0], max(merged[-1][1], hi))
                else:
                    merged.append((lo, hi))
            found = (tuple(merged), sum(hi - lo for lo, hi in merged))
            self.days[key] = found
        return found

    def _extend(self, d: int) -> None:
        while len(self.sums) <= d:
            k = len(self.sums) - 1
            self.sums.append(self.sums[k] + self._day(k)[1])

    def before_day(self, d: int) -> int:
        """Working seconds before the day d begins."""
        start = self.last + 2           # from here on the days repeat every week
        if d < start:
            self._extend(d)
            return self.sums[d]
        self._extend(start + 7)
        q, r = divmod(d - start, 7)
        s = self.sums
        return s[start] + q * (s[start + 7] - s[start]) + s[start + r] - s[start]

    def upto(self, t: int) -> int:
        """Working seconds before the time t."""
        d, x = divmod(t, DAY)
        return self.before_day(d) + sum(max(0, min(hi, x) - lo) for lo, hi in self._day(d)[0])

    def between(self, a: int, b: int) -> int:
        """How many seconds of working time there are from a to b."""
        if b <= a:
            return 0
        return self.upto(b) - self.upto(a)

    def after(self, t: int, n: int) -> int:
        """The time at which n seconds of working time have gone by since t."""
        if n <= 0:
            return t
        target = self.upto(t) + n
        lo = t // DAY                   # before_day(lo) < target
        hi = lo + 1
        step = 1
        while self.before_day(hi) < target:
            lo = hi
            step *= 2
            hi = lo + step
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if self.before_day(mid) < target:
                lo = mid
            else:
                hi = mid
        rest = target - self.before_day(lo)
        acc = 0
        for a, b in self._day(lo)[0]:
            if acc + b - a >= rest:
                return lo * DAY + a + rest - acc
            acc += b - a
        raise AssertionError("the day has less working time than it counted")
