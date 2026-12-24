"""What `show` prints."""
from money import show


def rows(book: dict[str, int]) -> list[str]:
    """A line for each balance, with a mark if it is a debt of 10.00 or more, and the total."""
    out = []
    for name, balance in book.items():
        mark = " !" if balance <= -1000 else ""
        out.append(f"{name} {show(balance)}{mark}")
    out.append(f"total {show(sum(book.values()))}")
    return out
