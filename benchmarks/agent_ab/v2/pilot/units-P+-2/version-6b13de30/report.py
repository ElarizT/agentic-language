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
    """A line for each balance in whole cents, rounded half away from zero, then `rest` in tenths:
    what the rounding left out."""
    out = []
    exported = 0
    for name, balance in book.items():
        cents = (abs(balance) + 5) // 10
        if balance < 0:
            cents = -cents
        out.append(f"{name} {cents}")
        exported += cents * 10
    out.append(f"rest {sum(book.values()) - exported}")
    return out
