"""The working hours. At first they are Monday to Friday, from 09:00 to 17:00; events can change them."""
import bisect

from clock import DAY, HOUR, MINUTE, Refused, number

FROM = 9 * HOUR
TO = 17 * HOUR
WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")

Shift = tuple[int, int]     # begin and end in seconds from the start of the day it belongs to; the end may pass midnight
Week = tuple[tuple[Shift, ...], ...]

START: Week = tuple(((FROM, TO),) if d < 5 else () for d in range(7))

# The state: from day _days[i] on (the day after it) the week is _weeks[i]; closed days are in _closed.
_days: list[int] = [-1]
_weeks: list[Week] = [START]
_closed: set[int] = set()
_local: dict[int, list[tuple[int, int]]] = {}    # absolute shifts that begin on a day
_cum: list[int] = [0]                            # _cum[d]: working seconds before day d
_version = 0                                    # counts the changes of the hours


def works_old(t: int) -> bool:
    """Does somebody work in the second that begins at t? (the old fixed hours)"""
    return t // DAY % 7 < 5 and FROM <= t % DAY < TO


def between_old(a: int, b: int) -> int:
    """How many seconds of working time there are from a to b, by counting the seconds (old fixed hours)."""
    n = 0
    for t in range(a, b):
        if works_old(t):
            n += 1
    return n


def after_old(t: int, n: int) -> int:
    """The time at which n seconds of working time have gone by since t, by counting (old fixed hours)."""
    while n > 0:
        if works_old(t):
            n -= 1
        t += 1
    return t


def clock_of(text: str, end: bool = False) -> int:
    """A time of day as `HH:MM`; with end, `24:00` is allowed."""
    parts = text.split(":")
    if [len(p) for p in parts] != [2, 2]:
        raise Refused("syntax")
    hours, minutes = number(parts[0], 2), number(parts[1], 2)
    if end and (hours, minutes) == (24, 0):
        return DAY
    if hours > 23 or minutes > 59:
        raise Refused("syntax")
    return hours * HOUR + minutes * MINUTE


def parse_shift(text: str) -> Shift:
    """A shift as `HH:MM-HH:MM`; if the end is not later than the beginning, it ends on the next day."""
    parts = text.split("-")
    if len(parts) != 2:
        raise Refused("syntax")
    begin, end = clock_of(parts[0]), clock_of(parts[1], end=True)
    if end <= begin:
        end += DAY
    return begin, end


def parse_weekday(text: str) -> int:
    if text not in WEEKDAYS:
        raise Refused("syntax")
    return WEEKDAYS.index(text)


def version() -> int:
    """It changes with every change of the hours."""
    return _version


def _forget(first: int) -> None:
    """The hours of the days from `first` on have changed: forget what was counted from there."""
    global _version
    _version += 1
    for k in [k for k in _local if k >= first]:
        del _local[k]
    del _cum[first + 1:]


def change(t: int, weekday: int, shifts: list[Shift]) -> None:
    """From the day after the day of t on, the shifts of this weekday are these."""
    week = list(_weeks[-1])
    week[weekday] = tuple(shifts)
    if not any(week):
        raise Refused("hours")
    day = t // DAY
    _days.append(day)
    _weeks.append(tuple(week))
    _forget(day + 1)


def close(t: int, day: int) -> None:
    """The day is a holiday: no shift begins on it."""
    if day <= t // DAY:
        raise Refused("day")
    _closed.add(day)
    _forget(day)


def _shifts(d: int) -> list[tuple[int, int]]:
    """The absolute times of the shifts that begin on the day d."""
    if d < 0:
        return []
    if d in _local:
        return _local[d]
    if d in _closed:
        res: list[tuple[int, int]] = []
    else:
        week = _weeks[bisect.bisect_left(_days, d) - 1]
        base = d * DAY
        res = [(base + b, base + e) for b, e in week[d % 7]]
    _local[d] = res
    return res


def _measure(ivs: list[tuple[int, int]], lo: int, hi: int) -> int:
    """The seconds in [lo, hi) that are covered by the intervals."""
    if hi <= lo:
        return 0
    clipped = sorted((max(a, lo), min(b, hi)) for a, b in ivs if a < hi and b > lo)
    total = 0
    cs = ce = None
    for s, e in clipped:
        if ce is None or s > ce:
            if ce is not None:
                total += ce - cs
            cs, ce = s, e
        else:
            ce = max(ce, e)
    if ce is not None:
        total += ce - cs
    return total


def _cnt(d: int) -> int:
    return _measure(_shifts(d - 1) + _shifts(d), d * DAY, (d + 1) * DAY)


def _upto(t: int) -> int:
    """The working seconds in [0, t)."""
    d = t // DAY
    while len(_cum) <= d:
        k = len(_cum) - 1
        _cum.append(_cum[k] + _cnt(k))
    return _cum[d] + _measure(_shifts(d - 1) + _shifts(d), d * DAY, t)


def between(a: int, b: int) -> int:
    """How many seconds of working time there are from a to b."""
    if b <= a:
        return 0
    return _upto(b) - _upto(a)


def after(t: int, n: int) -> int:
    """The time at which n seconds of working time have gone by since t."""
    if n <= 0:
        return t
    goal = _upto(t) + n
    lo, hi = t, t + n
    while _upto(hi) < goal:
        lo, hi = hi, t + 2 * (hi - t)
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if _upto(mid) < goal:
            lo = mid
        else:
            hi = mid
    return hi
