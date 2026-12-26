"""Amounts of money. Inside the program they are cents."""
from command import Refused


def amount(text: str) -> int:
    """The amount that is written as `12.50`."""
    whole, _, cents = text.partition(".")
    if not 1 <= len(whole) <= 6 or len(cents) != 2 or any(c not in "0123456789" for c in whole + cents):
        raise Refused("syntax")
    return int(whole + cents)


def euros(n: int) -> str:
    return f"{'-' if n < 0 else ''}{abs(n) // 100}.{abs(n) % 100:02}"


def less(n: int, percent: int) -> int:
    """An amount without the rebate, which is rounded to a whole cent, and up if it is half a cent."""
    return n - (n * percent + 50) // 100
