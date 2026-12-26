"""The working hours. At the start they are Monday to Friday, from 09:00 to 17:00; `hours` and `closed` change them.

Working time is counted by day: for each day its working seconds are kept as merged spans, and the total of the days
before each day is kept too, so that no second is looked at one by one."""
from bisect import bisect_left, bisect_right

from clock import DAY, HOUR, MINUTE, Refused, number

FROM = 9 * HOUR
TO = 17 * HOUR
WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")

Span = tuple[tuple[int, ...], tuple[int, ...], tuple[int, ...]]


def clock_of(text: str, end: bool) -> int:
    """`HH:MM` in a shift, in seconds from the start of the day; an end may also be `24:00`."""
    if len(text) != 5 or text[2] != ":":
        raise Refused("syntax")
    hours, minutes = number(text[:2], 2), number(text[3:], 2)
    if end and hours == 24 and minutes == 0:
        return DAY
    if hours > 23 or minutes > 59:
        raise Refused("syntax")
    return hours * HOUR + minutes * MINUTE


def shift(text: str) -> tuple[int, int]:
    """A shift `HH:MM-HH:MM`: where it begins and where it ends, in seconds from the start of the day it begins on."""
    parts = text.split("-")
    if len(parts) != 2:
        raise Refused("syntax")
    begin, end = clock_of(parts[0], False), clock_of(parts[1], True)
    return (begin, end if end > begin else end + DAY)


class Hours:
    def __init__(self) -> None:
        self.froms: list[list[int]] = [[0] for _ in range(7)]        # per weekday: the days from which each list holds
        self.lists: list[list[tuple[tuple[int, int], ...]]] = [[((FROM, TO),) if w < 5 else ()] for w in range(7)]
        self.closed: set[int] = set()
        self.days: list[Span] = []      # per day worked out: the starts and ends of its working spans, and their running sums
        self.total: list[int] = [0]     # total[d]: the working seconds in the days before day d
        self.memo: dict[tuple[tuple[tuple[int, int], ...], tuple[tuple[int, int], ...]], Span] = {}

    def holds(self, d: int) -> tuple[tuple[int, int], ...]:
        """The shifts that begin on day d."""
        if d in self.closed:
            return ()
        w = d % 7
        return self.lists[w][bisect_right(self.froms[w], d) - 1]

    def any_shift(self, w: int, shifts: tuple[tuple[int, int], ...]) -> bool:
        """Would some weekday have a shift, if the weekday w had these shifts?"""
        return bool(shifts) or any(self.lists[x][-1] for x in range(7) if x != w)

    def set_shifts(self, w: int, shifts: tuple[tuple[int, int], ...], day: int) -> None:
        """From the day after `day` on, the weekday w has these shifts."""
        self.forget(day + 1)
        self.froms[w].append(day + 1)
        self.lists[w].append(shifts)

    def close(self, day: int) -> None:
        """No shift begins on the day."""
        self.closed.add(day)
        self.forget(day)

    def forget(self, day: int) -> None:
        """The days from `day` on are to be worked out again."""
        del self.days[day:]
        del self.total[day + 1:]

    def work_day(self, d: int) -> Span:
        """The working spans of day d, relative to its start. Shifts of the day before can run into it."""
        before = self.holds(d - 1) if d > 0 else ()
        key = (before, self.holds(d))
        got = self.memo.get(key)
        if got is None:
            spans = [(a, min(b, DAY)) for a, b in key[1]]
            spans += [(0, b - DAY) for a, b in before if b > DAY]
            merged: list[list[int]] = []
            for a, b in sorted(spans):
                if merged and a <= merged[-1][1]:
                    merged[-1][1] = max(merged[-1][1], b)
                else:
                    merged.append([a, b])
            sums = [0]
            for a, b in merged:
                sums.append(sums[-1] + b - a)
            got = (tuple(a for a, _ in merged), tuple(b for _, b in merged), tuple(sums))
            self.memo[key] = got
        return got

    def grow(self, d: int) -> None:
        """Work out the days up to the day d, and the total up to the day after it."""
        while len(self.total) <= d + 1:
            self.days.append(self.work_day(len(self.days)))
            self.total.append(self.total[-1] + self.days[-1][2][-1])

    def until(self, t: int) -> int:
        """The working seconds from the start of day 0 up to the time t."""
        d, r = divmod(t, DAY)
        self.grow(d)
        starts, ends, sums = self.days[d]
        i = bisect_left(starts, r)
        part = sums[i] - (max(0, ends[i - 1] - r) if i else 0)
        return self.total[d] + part

    def between(self, a: int, b: int) -> int:
        """How many seconds of working time there are from a to b."""
        return self.until(b) - self.until(a) if a < b else 0

    def after(self, t: int, n: int) -> int:
        """The time at which n seconds of working time have gone by since t."""
        if n <= 0:
            return t
        goal = self.until(t) + n
        while self.total[-1] < goal:
            self.grow(len(self.total))
        d = bisect_left(self.total, goal) - 1
        k = goal - self.total[d]
        starts, _, sums = self.days[d]
        i = bisect_left(sums, k) - 1
        return d * DAY + starts[i] + k - sums[i]
