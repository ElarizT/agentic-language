"""The rules for interest, charges and shares. Amounts are in tenths of a cent."""
from money import Refused

LIMIT = 1_000_000_000       # no balance may be further from zero (1,000,000.00)


def checked(balance: int) -> int:
    if abs(balance) > LIMIT:
        raise Refused("limit")
    return balance


def interest(balance: int, percent: int) -> int:
    """Rounded to the nearest tenth of a cent, and half a tenth away from zero. A debt grows, too."""
    size = (abs(balance) * percent + 50) // 100
    return -size if balance < 0 else size


def charge(balance: int) -> int:
    """What an account costs: 0.25, and 1.00 from a balance of 500.00 on. Never more than there is."""
    price = 10000 if balance >= 500000 else 2500
    return min(price, max(balance, 0))


def shares(balance: int, n: int) -> list[int]:
    """Split a balance into n parts that differ by a tenth at most; the larger ones come first."""
    size, more = divmod(abs(balance), n)
    parts = [size + 1 if i < more else size for i in range(n)]
    return [-p for p in parts] if balance < 0 else parts
