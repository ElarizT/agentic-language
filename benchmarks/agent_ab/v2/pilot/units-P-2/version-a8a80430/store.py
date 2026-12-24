"""The file with the balances: `book 2` (or the older `book 1`, in cents), then a line `NAME AMOUNT` for each."""
import os

from money import Refused, digits

FILE = "book.txt"


def load() -> dict[str, int]:
    book: dict[str, int] = {}
    if not os.path.exists(FILE):
        return book
    with open(FILE, encoding="utf-8", newline="\n") as f:
        lines = f.read().split("\n")
    if lines[0] not in ("book 1", "book 2") or lines[-1] != "":
        raise Refused("file")
    scale = 10 if lines[0] == "book 1" else 1
    for line in lines[1:-1]:
        name, _, amount = line.partition(" ")
        if not digits(amount.removeprefix("-")) or len(amount) > 12 or name == "" or name in book:
            raise Refused("file")
        book[name] = int(amount) * scale
    return book


def save(book: dict[str, int]) -> None:
    with open(FILE, "w", encoding="utf-8", newline="\n") as f:
        f.write("book 2\n")
        for name, units in book.items():
            f.write(f"{name} {units}\n")
