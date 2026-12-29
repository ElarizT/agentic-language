"""The working hours: Monday to Friday, from 09:00 to 17:00."""
from clock import DAY, HOUR

FROM = 9 * HOUR
TO = 17 * HOUR


def works(t: int) -> bool:
    """Does somebody work in the second that begins at t?"""
    return t // DAY % 7 < 5 and FROM <= t % DAY < TO


def between(a: int, b: int) -> int:
    """How many seconds of working time there are from a to b."""
    n = 0
    for t in range(a, b):
        if works(t):
            n += 1
    return n


def after(t: int, n: int) -> int:
    """The time at which n seconds of working time have gone by since t."""
    while n > 0:
        if works(t):
            n -= 1
        t += 1
    return t
