"""The working hours. Each weekday has shifts; a change holds for the days after the day on which it is made.
A shift belongs to the day on which it begins. Working time is counted per day, with prefix sums, so that
long spans of time are quick. `works`, `between_slow` and `after_slow` count second by second and are the reference."""
import bisect

from clock import DAY, HOUR, MINUTE, Refused, number

WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
Shift = tuple[int, int]     # begin and end, in seconds after the midnight on which the shift begins


def clock_time(text: str, end: bool) -> int:
    if len(text) != 5 or text[2] != ":":
        raise Refused("syntax")
    h, m = number(text[:2], 2), number(text[3:], 2)
    if h == 24 and m == 0 and end:
        return DAY
    if h > 23 or m > 59:
        raise Refused("syntax")
    return h * HOUR + m * MINUTE


def parse_shift(text: str) -> Shift:
    """`HH:MM-HH:MM`; an end not later than the beginning is on the next day."""
    parts = text.split("-")
    if len(parts) != 2:
        raise Refused("syntax")
    b = clock_time(parts[0], False)
    e = clock_time(parts[1], True)
    if e <= b:
        e += DAY
    return (b, e)


def merge(spans: list[tuple[int, int]]) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    for s, e in sorted(spans):
        if s >= e:
            continue
        if out and s <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], e))
        else:
            out.append((s, e))
    return out


class Hours:
    def __init__(self) -> None:
        self.effs: dict[int, list[int]] = {w: [0] for w in range(7)}
        self.tables: dict[int, list[tuple[Shift, ...]]] = {
            w: [((9 * HOUR, 17 * HOUR),) if w < 5 else ()] for w in range(7)}
        self.closed: set[int] = set()
        self.pref: list[int] = [0]          # pref[d]: working seconds in the days before d
        self.memo: dict[tuple, int] = {}
        self.hz = 1                         # horizon: the days from here on repeat every week

    def current(self, w: int) -> tuple[Shift, ...]:
        """The shifts of a weekday for the days that have not been decided yet."""
        return self.tables[w][-1]

    def set_weekday(self, w: int, day: int, shifts: list[Shift]) -> None:
        self.effs[w].append(day + 1)
        self.tables[w].append(tuple(shifts))
        del self.pref[day + 2:]             # days from day + 1 on change
        self.hz = max(self.hz, day + 2)

    def close(self, day: int) -> None:
        self.closed.add(day)
        del self.pref[day + 1:]             # no shift begins on the day, so the day and the next change
        self.hz = max(self.hz, day + 2)

    def shifts_on(self, d: int) -> tuple[Shift, ...]:
        """The shifts that begin on day d."""
        if d in self.closed:
            return ()
        w = d % 7
        i = bisect.bisect_right(self.effs[w], d) - 1
        return self.tables[w][i]

    def spans(self, prev: tuple[Shift, ...], cur: tuple[Shift, ...]) -> list[tuple[int, int]]:
        """The working time of a day, from the shifts of the day before (the part after midnight) and of the day."""
        s = [(b, min(e, DAY)) for b, e in cur]
        s += [(0, e - DAY) for b, e in prev if e > DAY]
        return merge(s)

    def seg(self, d: int) -> list[tuple[int, int]]:
        prev = self.shifts_on(d - 1) if d > 0 else ()
        return self.spans(prev, self.shifts_on(d))

    def total(self, d: int) -> int:
        prev = self.shifts_on(d - 1) if d > 0 else ()
        cur = self.shifts_on(d)
        key = (prev, cur)
        n = self.memo.get(key)
        if n is None:
            n = sum(e - b for b, e in self.spans(prev, cur))
            self.memo[key] = n
        return n

    def horizon(self) -> int:
        """From this day on, every week is like the one before: no change or closed day is due from here."""
        return self.hz

    def extend(self, d: int) -> None:
        """Make sure that pref has the index d, which is at most the horizon."""
        while len(self.pref) <= d:
            self.pref.append(self.pref[-1] + self.total(len(self.pref) - 1))

    def week(self) -> int:
        """Working seconds in a week from the horizon on."""
        return sum(self.total(self.hz + j) for j in range(7))

    def prefix(self, d: int) -> int:
        """The working seconds in the days before d."""
        if d <= self.hz:
            self.extend(d)
            return self.pref[d]
        self.extend(self.hz)
        k = d - self.hz
        return self.pref[self.hz] + (k // 7) * self.week() + sum(self.total(self.hz + j) for j in range(k % 7))

    def upto(self, t: int) -> int:
        """The working seconds before t."""
        d, r = divmod(t, DAY)
        n = self.prefix(d)
        for b, e in self.seg(d):
            if r <= b:
                break
            n += min(e, r) - b
        return n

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
        while len(self.pref) <= self.hz and self.pref[-1] < target:
            self.extend(len(self.pref))
        if self.pref[-1] >= target:
            d = bisect.bisect_left(self.pref, target) - 1
            r = target - self.pref[d]
        else:
            wk = self.week()
            r0 = target - self.pref[self.hz]
            q = (r0 - 1) // wk
            r = r0 - q * wk
            d = self.hz + 7 * q
            for j in range(7):
                if r <= self.total(self.hz + j):
                    d += j
                    break
                r -= self.total(self.hz + j)
        for b, e in self.seg(d):
            if r <= e - b:
                return d * DAY + b + r
            r -= e - b
        raise AssertionError("unreachable")

    def works(self, t: int) -> bool:
        """Does somebody work in the second that begins at t? (reference)"""
        d, r = divmod(t, DAY)
        return any(b <= r < e for b, e in self.seg(d))

    def between_slow(self, a: int, b: int) -> int:
        """Reference: second by second."""
        return sum(1 for t in range(a, b) if self.works(t))

    def after_slow(self, t: int, n: int) -> int:
        """Reference: second by second."""
        while n > 0:
            if self.works(t):
                n -= 1
            t += 1
        return t
