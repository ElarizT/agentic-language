"""The working hours: the shifts of each weekday, from which day on they hold, and the closed days."""
from bisect import bisect_left

from clock import DAY, HOUR, MINUTE, Refused, number

WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


def clock_of(text: str, end: bool) -> int:
    """A time `HH:MM` inside the day; as an end it may be 24:00."""
    parts = text.split(":")
    if len(parts) != 2 or [len(p) for p in parts] != [2, 2]:
        raise Refused("syntax")
    hours, minutes = (number(p, 2) for p in parts)
    if minutes > 59 or hours > (24 if end else 23) or (hours == 24 and minutes > 0):
        raise Refused("syntax")
    return hours * HOUR + minutes * MINUTE


def shift_of(text: str) -> tuple[int, int]:
    """A shift `HH:MM-HH:MM` as (beginning, end) counted from the beginning of its day.
    An end that is not later than the beginning is on the next day."""
    parts = text.split("-")
    if len(parts) != 2:
        raise Refused("syntax")
    start = clock_of(parts[0], False)
    end = clock_of(parts[1], True)
    if end <= start:
        end += DAY
    return start, end


def merge(ivs: list[tuple[int, int]]) -> tuple[tuple[tuple[int, int], ...], int]:
    """Sorted, disjoint pieces and their total length."""
    out: list[list[int]] = []
    for a, b in sorted(ivs):
        if out and a <= out[-1][1]:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    pieces = tuple((a, b) for a, b in out)
    return pieces, sum(b - a for a, b in pieces)


class Hours:
    def __init__(self) -> None:
        # For each weekday: the days after which each entry holds, and the shifts of that entry.
        self.starts: list[list[int]] = [[-1] for _ in range(7)]
        self.shifts: list[list[list[tuple[int, int]]]] = [
            [[(9 * HOUR, 17 * HOUR)] if w < 5 else []] for w in range(7)]
        self.closed: set[int] = set()
        # days[d] = (working pieces of day d relative to its start, total); cum[d] = working time before day d
        self.days: list[tuple[tuple[tuple[int, int], ...], int]] = []
        self.cum: list[int] = [0]
        self.memo: dict[tuple[tuple[tuple[int, int], ...], tuple[int, ...]], tuple[tuple[tuple[int, int], ...], int]] = {}

    def current(self, d: int) -> list[tuple[int, int]]:
        """The shifts that the day d has, if it is not closed."""
        w = d % 7
        i = bisect_left(self.starts[w], d) - 1
        return self.shifts[w][i]

    def invalidate(self, frm: int) -> None:
        """Forget what is known about the days from frm on."""
        del self.days[frm:]
        del self.cum[frm + 1:]

    def build(self, d: int) -> tuple[tuple[tuple[int, int], ...], int]:
        own = () if d in self.closed else tuple(self.current(d))
        prev: tuple[int, ...] = ()
        if d > 0 and (d - 1) not in self.closed:
            prev = tuple(e for _, e in self.current(d - 1) if e > DAY)
        key = (own, prev)
        r = self.memo.get(key)
        if r is None:
            ivs = [(s, min(e, DAY)) for s, e in own] + [(0, e - DAY) for e in prev]
            r = merge(ivs)
            self.memo[key] = r
        return r

    def grow(self, n: int) -> None:
        """Make sure that the days 0 to n-1 are known."""
        while len(self.days) < n:
            r = self.build(len(self.days))
            self.days.append(r)
            self.cum.append(self.cum[-1] + r[1])

    def worked(self, t: int) -> int:
        """Working seconds from day 0 up to the time t."""
        d, x = divmod(t, DAY)
        self.grow(d + 1)
        n = self.cum[d]
        for a, b in self.days[d][0]:
            if a >= x:
                break
            n += min(b, x) - a
        return n

    def between(self, a: int, b: int) -> int:
        """How many seconds of working time there are from a to b."""
        if b <= a:
            return 0
        return self.worked(b) - self.worked(a)

    def after(self, t: int, n: int) -> int:
        """The time at which n seconds of working time have gone by since t."""
        if n <= 0:
            return t
        target = self.worked(t) + n
        while self.cum[-1] < target:
            self.grow(len(self.days) + 1)
        d = bisect_left(self.cum, target) - 1
        k = target - self.cum[d]
        for a, b in self.days[d][0]:
            if b - a >= k:
                return d * DAY + a + k
            k -= b - a
        raise AssertionError("unreachable")

    def change(self, today: int, w: int, shifts: list[tuple[int, int]]) -> bool:
        """The weekday w has these shifts after the day `today`. False if no weekday would have a shift."""
        latest = [self.shifts[x][-1] for x in range(7)]
        latest[w] = shifts
        if not any(latest):
            return False
        self.starts[w].append(today)
        self.shifts[w].append(shifts)
        self.invalidate(today + 1)
        return True

    def close(self, day: int) -> None:
        """No shift begins on this day."""
        self.closed.add(day)
        self.invalidate(day)
