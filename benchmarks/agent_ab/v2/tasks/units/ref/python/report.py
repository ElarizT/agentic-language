"""What `show` and `export` print."""
from money import show, to_cents


def rows(book: dict[str, int]) -> list[str]:
    """A line for each balance, with a mark if it is a debt of 10.00 or more, and the total."""
    out = []
    for name, balance in book.items():
        mark = " !" if balance <= -10_000 else ""
        out.append(f"{name} {show(balance)}{mark}")
    out.append(f"total {show(sum(book.values()))}")
    return out


def export(book: dict[str, int]) -> list[str]:
    """Each balance in whole cents, and what the rounding left over."""
    cents = {name: to_cents(balance) for name, balance in book.items()}
    return [f"{name} {n}" for name, n in cents.items()] + [f"rest {sum(book.values()) - 10 * sum(cents.values())}"]
