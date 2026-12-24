"""What `show` and `export` print."""
from money import show


def rows(book: dict[str, int]) -> list[str]:
    """A line for each balance, with a mark if it is a debt of 10.00 or more, and the total."""
    out = []
    for name, balance in book.items():
        mark = " !" if balance <= -10000 else ""
        out.append(f"{name} {show(balance)}{mark}")
    out.append(f"total {show(sum(book.values()))}")
    return out


def export(book: dict[str, int]) -> list[str]:
    """A line for each balance in whole cents, rounded half a cent away from zero, then `rest N`:
    the part of the total that is left over, in tenths of a cent."""
    out = []
    exported = 0
    for name, balance in book.items():
        cents = (abs(balance) + 5) // 10
        cents = -cents if balance < 0 else cents
        exported += cents * 10
        out.append(f"{name} {cents}")
    out.append(f"rest {sum(book.values()) - exported}")
    return out
