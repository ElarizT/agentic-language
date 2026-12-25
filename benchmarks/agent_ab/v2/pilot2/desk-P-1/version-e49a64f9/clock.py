"""Times: in the log a day and a time of day, inside the seconds since day 0 began. Day 0 is a Monday."""

MINUTE = 60
HOUR = 60 * MINUTE
DAY = 24 * HOUR


class Refused(Exception):
    """An event that can't be carried out; the text is the reason."""


def number(text: str, digits: int) -> int:
    """A whole number with at most so many digits."""
    if not 1 <= len(text) <= digits or any(c not in "0123456789" for c in text):
        raise Refused("syntax")
    return int(text)


def moment(day: str, time: str) -> int:
    """The time that is written as `12 09:30:00`."""
    parts = time.split(":")
    if [len(p) for p in parts] != [2, 2, 2]:
        raise Refused("syntax")
    hours, minutes, seconds = (number(p, 2) for p in parts)
    if hours > 23 or minutes > 59 or seconds > 59:
        raise Refused("syntax")
    return number(day, 5) * DAY + hours * HOUR + minutes * MINUTE + seconds


def show(t: int) -> str:
    """A time as it stands in the log."""
    return f"{t // DAY} {t % DAY // HOUR:02}:{t % HOUR // MINUTE:02}:{t % MINUTE:02}"
