"""The working hours: the shifts of each weekday from a day on, the closed days, and the working time between two moments."""
from bisect import bisect_left

from clock import DAY, HOUR, MINUTE, Refused, number

WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")

# A shift: from its beginning to its end, in seconds from the start of the day on which it begins.
# The end can be past the day, up to 24:00 of the next day.
Shift = tuple[int, int]


def weekday(text: str) -> int:
    if text not in WEEKDAYS:
        raise Refused("syntax")
    return WEEKDAYS.index(text)


def clock_time(text: str, end: bool) -> int:
    """HH:MM; as an end it can also be 24:00."""
    if len(text) != 5 or text[2] != ":":
        raise Refused("syntax")
    hours, minutes = number(text[:2], 2), number(text[3:], 2)
    if end and hours == 24 and minutes == 0:
        return DAY
    if hours > 23 or minutes > 59:
        raise Refused("syntax")
    return hours * HOUR + minutes * MINUTE


def shift(text: str) -> Shift:
    """HH:MM-HH:MM; an end that is not later than the beginning is on the next day."""
    parts = text.split("-")
    if len(parts) != 2:
        raise Refused("syntax")
    begin, end = clock_time(parts[0], False), clock_time(parts[1], True)
    if end <= begin:
        end += DAY
    return begin, end


def parse_hours(words: list[str]) -> tuple[int, tuple[Shift, ...]]:
    """The weekday and the shifts of `hours WEEKDAY SHIFT...`."""
    if not words:
        raise Refused("syntax")
    return weekday(words[0]), tuple(shift(w) for w in words[1:])


def union(parts: list[Shift]) -> list[Shift]:
    """The merged intervals of some shifts."""
    merged: list[list[int]] = []
    for a, b in sorted(parts):
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    return [(a, b) for a, b in merged]


def measure(spans: list[Shift]) -> int:
    return sum(b - a for a, b in spans)


class Schedule:
    def __init__(self) -> None:
        # Per weekday: the days from which its hours hold (the first is -1: from the start), and the hours.
        self.since: list[list[int]] = [[-1] for _ in range(7)]
        self.hours: list[list[tuple[Shift, ...]]] = [
            [((9 * HOUR, 17 * HOUR),) if w < 5 else ()] for w in range(7)]
        self.closed: set[int] = set()
        # prefix[k]: the working seconds before day k; only computed as far as needed.
        self.prefix: list[int] = [0]
        self.stable = 1         # from this day on, the hours of every day are those of its weekday
        self.base: list[int] | None = None   # per weekday: the working seconds of a day from `stable` on
        self.memo: dict[int, list[Shift]] = {}   # the spans of the days, until the hours change
        self.after_memo: dict[tuple[int, int], int] = {}   # the answers of `after`, until the hours change

    def latest(self, w: int) -> tuple[Shift, ...]:
        return self.hours[w][-1]

    def set_hours(self, today: int, w: int, shifts: tuple[Shift, ...]) -> None:
        self.since[w].append(today)
        self.hours[w].append(shifts)
        self.stable = today + 2
        self.base = None
        self.memo.clear()
        self.after_memo.clear()
        del self.prefix[today + 2:]         # days from today + 1 on may change

    def close(self, today: int, day: int) -> None:
        self.closed.add(day)
        self.memo.clear()
        self.after_memo.clear()
        del self.prefix[day + 1:]

    def begins(self, d: int) -> tuple[Shift, ...]:
        """The shifts that begin on day d."""
        if d < 0 or d in self.closed:
            return ()
        w = d % 7
        return self.hours[w][bisect_left(self.since[w], d) - 1]

    def spans(self, k: int) -> list[Shift]:
        """The working seconds of day k, as merged intervals from the start of the day, within the day:
        the shifts that begin on it, and the part after midnight of those of the day before."""
        if k not in self.memo:
            own = [(a, min(b, DAY)) for a, b in self.begins(k)]
            before = [(0, b - DAY) for _, b in self.begins(k - 1) if b > DAY]
            self.memo[k] = union(own + before)
        return self.memo[k]

    def weekly(self) -> list[int]:
        if self.base is None:
            base = []
            for w in range(7):
                own = [(a, min(b, DAY)) for a, b in self.hours[w][-1]]
                before = [(0, b - DAY) for _, b in self.hours[(w - 1) % 7][-1] if b > DAY]
                base.append(measure(union(own + before)))
            self.base = base
        return self.base

    def extend(self, k: int) -> None:
        p = self.prefix
        while len(p) <= k:
            j = len(p) - 1
            if j >= self.stable and j not in self.closed and j - 1 not in self.closed:
                m = self.weekly()[j % 7]
            else:
                m = measure(self.spans(j))
            p.append(p[-1] + m)

    def upto(self, t: int) -> int:
        """The working seconds from day 0 up to the time t."""
        k, r = divmod(t, DAY)
        self.extend(k)
        return self.prefix[k] + sum(max(0, min(b, r) - a) for a, b in self.spans(k))

    def between(self, a: int, b: int) -> int:
        if b <= a:
            return 0
        return self.upto(b) - self.upto(a)

    def after(self, t: int, n: int) -> int:
        """The first time at which n seconds of working time have gone by since t."""
        if n <= 0:
            return t
        if (t, n) in self.after_memo:
            return self.after_memo[(t, n)]
        target = self.upto(t) + n
        while self.prefix[-1] < target:
            self.extend(len(self.prefix))
        k = bisect_left(self.prefix, target) - 1
        need = target - self.prefix[k]
        for a, b in self.spans(k):
            if need <= b - a:
                self.after_memo[(t, n)] = k * DAY + a + need
                return self.after_memo[(t, n)]
            need -= b - a
        raise AssertionError("unreachable")


SCHEDULE = Schedule()


def between(a: int, b: int) -> int:
    """How many seconds of working time there are from a to b."""
    return SCHEDULE.between(a, b)


def after(t: int, n: int) -> int:
    """The time at which n seconds of working time have gone by since t."""
    return SCHEDULE.after(t, n)
