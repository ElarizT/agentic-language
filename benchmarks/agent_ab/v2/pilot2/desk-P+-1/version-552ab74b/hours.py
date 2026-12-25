"""The working hours. Each weekday has shifts that are set from a day on; some days are closed.
Working time is counted per day, with prefix sums, so that long spans need no second-by-second walk."""
from bisect import bisect_left, bisect_right
from functools import lru_cache

from clock import DAY, HOUR, MINUTE, Refused, number

WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
Shift = tuple[int, int]     # seconds after the start of the day on which it begins; the end may pass DAY
DEFAULT: tuple[Shift, ...] = ((9 * HOUR, 17 * HOUR),)


def clock_time(text: str, end: bool) -> int:
    """A time of day as HH:MM; as an end it may also be 24:00."""
    if len(text) != 5 or text[2] != ":":
        raise Refused("syntax")
    h, m = number(text[:2], 2), number(text[3:], 2)
    if m > 59 or h > 24 or (h == 24 and (m or not end)):
        raise Refused("syntax")
    return h * HOUR + m * MINUTE


def shift_of(text: str) -> Shift:
    """A shift as HH:MM-HH:MM. If it does not end later than it begins, it ends on the next day."""
    a, sep, b = text.partition("-")
    if sep != "-":
        raise Refused("syntax")
    begin, end = clock_time(a, False), clock_time(b, True)
    if end <= begin:
        end += DAY
    return begin, end


def weekday_of(name: str) -> int:
    if name not in WEEKDAYS:
        raise Refused("syntax")
    return WEEKDAYS.index(name)


def _covered(prev: tuple[Shift, ...], cur: tuple[Shift, ...], hi: int) -> int:
    """Working seconds in [0, hi) of a day, given the shifts of the day before (prev, which may spill
    into this day) and the shifts of this day (cur). Overlapping shifts count once."""
    spans = [(max(b - DAY, 0), min(e - DAY, hi)) for b, e in prev]
    spans += [(b, min(e, hi)) for b, e in cur]
    total = 0
    start = 0
    end: int | None = None
    for a, z in sorted(s for s in spans if s[0] < s[1]):
        if end is None or a > end:
            if end is not None:
                total += end - start
            start, end = a, z
        else:
            end = max(end, z)
    if end is not None:
        total += end - start
    return total


@lru_cache(maxsize=None)
def _day(prev: tuple[Shift, ...], cur: tuple[Shift, ...]) -> int:
    return _covered(prev, cur, DAY)


class Schedule:
    def __init__(self) -> None:
        self.days = [[-1] for _ in range(7)]                 # per weekday: from which day each setting holds
        self.shifts = [[DEFAULT if w < 5 else ()] for w in range(7)]
        self.closed: set[int] = set()
        self.prefix = [0]       # prefix[d]: working seconds before day d; only valid where nothing has changed

    def hours_of(self, d: int) -> tuple[Shift, ...]:
        """The shifts that begin on day d."""
        if d < 0 or d in self.closed:
            return ()
        w = d % 7
        return self.shifts[w][bisect_right(self.days[w], d - 1) - 1]

    def _extend(self, d: int) -> None:
        while len(self.prefix) <= d:
            k = len(self.prefix) - 1
            self.prefix.append(self.prefix[k] + _day(self.hours_of(k - 1), self.hours_of(k)))

    def upto(self, t: int) -> int:
        """Working seconds from day 0 up to the time t."""
        k = t // DAY
        self._extend(k)
        return self.prefix[k] + _covered(self.hours_of(k - 1), self.hours_of(k), t - k * DAY)

    def between(self, a: int, b: int) -> int:
        return self.upto(b) - self.upto(a) if a < b else 0

    def after(self, t: int, n: int) -> int:
        """The time at which n seconds of working time have gone by since t."""
        if n <= 0:
            return t
        target = self.upto(t) + n
        while self.prefix[-1] < target:
            self._extend(len(self.prefix))
        k = bisect_left(self.prefix, target) - 1
        prev, cur = self.hours_of(k - 1), self.hours_of(k)
        lo, hi = 1, DAY
        while lo < hi:
            mid = (lo + hi) // 2
            if self.prefix[k] + _covered(prev, cur, mid) >= target:
                hi = mid
            else:
                lo = mid + 1
        return k * DAY + lo

    def possible(self, w: int, shifts: tuple[Shift, ...]) -> bool:
        """Would some weekday have a shift if weekday w got these shifts?"""
        return any(shifts if x == w else self.shifts[x][-1] for x in range(7))

    def set_hours(self, day: int, w: int, shifts: tuple[Shift, ...]) -> None:
        """The shifts of weekday w from the days after `day` on."""
        self.days[w].append(day)
        self.shifts[w].append(shifts)
        del self.prefix[day + 2:]

    def close(self, day: int) -> None:
        """No shift begins on this day any more."""
        self.closed.add(day)
        del self.prefix[day + 1:]
