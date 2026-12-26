"""The working hours: for each weekday its shifts from some day on, and the days that are closed."""
from bisect import bisect_left, bisect_right, insort
from itertools import accumulate, cycle, islice

from clock import DAY, HOUR, MINUTE, Refused, number

WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
START = ((9 * HOUR, 17 * HOUR),)     # Monday to Friday, from 09:00 to 17:00


def weekday(text: str) -> int:
    if text not in WEEKDAYS:
        raise Refused("syntax")
    return WEEKDAYS.index(text)


def clock_time(text: str, end: bool) -> int:
    """HH:MM within a day; the end of a shift can also be 24:00."""
    if len(text) != 5 or text[2] != ":":
        raise Refused("syntax")
    hours, minutes = number(text[:2], 2), number(text[3:], 2)
    if minutes > 59 or hours > (24 if end else 23) or (hours == 24 and minutes):
        raise Refused("syntax")
    return hours * HOUR + minutes * MINUTE


def shift(text: str) -> tuple[int, int]:
    """A shift `HH:MM-HH:MM`, in seconds from the beginning of the day on which it begins."""
    if len(text) != 11 or text[5] != "-":
        raise Refused("syntax")
    begin, end = clock_time(text[:5], False), clock_time(text[6:], True)
    return begin, end if end > begin else end + DAY


class Hours:
    """The shifts of each weekday from a day on, the closed days, and the working time before each day."""

    def __init__(self) -> None:
        self.froms: list[list[int]] = [[0] for _ in WEEKDAYS]       # the first day on which a value holds
        self.values: list[list[tuple[tuple[int, int], ...]]] = [[START if w < 5 else ()] for w in range(7)]
        self.closed: set[int] = set()
        self.sums: list[int] = [0]      # sums[k]: the working time of the days before k, if known
        self.marks: list[int] = []      # the days on which the hours change, and the days after a closed day

    def change(self, day: int, w: int, shifts: tuple[tuple[int, int], ...]) -> None:
        """After the day `day`, the weekday w has these shifts."""
        if not shifts and not any(self.values[x][-1] for x in range(7) if x != w):
            raise Refused("hours")
        first = day + 1
        if self.froms[w][-1] == first:
            self.values[w][-1] = shifts
        else:
            self.froms[w].append(first)
            self.values[w].append(shifts)
        insort(self.marks, first)
        del self.sums[first + 1:]

    def close(self, day: int, d: int) -> None:
        """The day d is closed, the day `day` being before it."""
        self.closed.add(d)
        insort(self.marks, d)
        insort(self.marks, d + 1)
        del self.sums[d + 1:]

    def own(self, k: int) -> tuple[tuple[int, int], ...]:
        """The shifts that begin on the day k."""
        if k < 0 or k in self.closed:
            return ()
        w = k % 7
        return self.values[w][bisect_right(self.froms[w], k) - 1]

    def pieces(self, k: int) -> list[tuple[int, int]]:
        """The working time of the day k: merged intervals, in seconds from the beginning of the day."""
        found = [(s, min(e, DAY)) for s, e in self.own(k)]
        found += [(0, e - DAY) for s, e in self.own(k - 1) if e > DAY]
        found.sort()
        merged: list[tuple[int, int]] = []
        for s, e in found:
            if merged and s <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(e, merged[-1][1]))
            else:
                merged.append((s, e))
        return merged

    def total(self, k: int) -> int:
        """The working time of the day k."""
        return sum(e - s for s, e in self.pieces(k))

    def extend(self, k: int) -> None:
        """Make the sums known up to the day k. Between two marks the days repeat every week, so such stretches are added at once."""
        sums = self.sums
        while len(sums) <= k:
            last = len(sums) - 1
            sums.append(sums[-1] + self.total(last))
            i = bisect_right(self.marks, last)
            end = min(k, self.marks[i] if i < len(self.marks) else k)
            n = end - last - 1
            if n >= 7:
                week = [self.total(last + 1 + i) for i in range(7)]
                sums.extend(islice(accumulate(islice(cycle(week), n), initial=sums[-1]), 1, None))
            else:
                for j in range(last + 1, end):
                    sums.append(sums[-1] + self.total(j))

    def upto(self, t: int) -> int:
        """The working time from the beginning of day 0 up to the time t."""
        k, r = divmod(t, DAY)
        self.extend(k)
        return self.sums[k] + sum(min(e, r) - s for s, e in self.pieces(k) if s < r)

    def between(self, a: int, b: int) -> int:
        """How many seconds of working time there are from a to b."""
        return self.upto(b) - self.upto(a) if a < b else 0

    def after(self, t: int, n: int) -> int:
        """The time at which n seconds of working time have gone by since t."""
        if n <= 0:
            return t
        target = self.upto(t) + n
        while self.sums[-1] < target:
            self.extend(len(self.sums) + 1023)
        k = bisect_left(self.sums, target) - 1
        left = target - self.sums[k]
        for s, e in self.pieces(k):
            if left <= e - s:
                return k * DAY + s + left
            left -= e - s
        raise AssertionError("no time found")
