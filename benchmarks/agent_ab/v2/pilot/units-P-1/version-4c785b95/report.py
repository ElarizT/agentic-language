"""What `show` and `export` print."""
from money import show, to_cents


def rows(book: dict[str, int]) -> list[str]:
    """A line for each balance, with a mark if it is a debt of 10.00 or more, and the total."""
    out = []
    for name, balance in book.items():
        mark = " !" if balance <= -100000 else ""
        out.append(f"{name} {show(balance)}{mark}")
    out.append(f"total {show(sum(book.values()))}")
    return out


def export(book: dict[str, int]) -> list[str]:
    """A line for each balance in whole cents, then `rest` with what the rounding left over, in tenths of a cent."""
    out = []
    rest = sum(book.values())
    for name, balance in book.items():
        cents = to_cents(balance)
        out.append(f"{name} {cents}")
        rest -= cents * 10
    out.append(f"rest {rest}")
    return out
