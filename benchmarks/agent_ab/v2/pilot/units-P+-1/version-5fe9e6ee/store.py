"""The file with the balances: `book 1`, then a line `NAME CENTS` for each."""
import os

from money import Refused, digits

FILE = "book.txt"


def load() -> dict[str, int]:
    book: dict[str, int] = {}
    if not os.path.exists(FILE):
        return book
    with open(FILE, encoding="utf-8", newline="\n") as f:
        lines = f.read().split("\n")
    if lines[0] != "book 1" or lines[-1] != "":
        raise Refused("file")
    for line in lines[1:-1]:
        name, _, cents = line.partition(" ")
        if not digits(cents.removeprefix("-")) or len(cents) > 12 or name == "" or name in book:
            raise Refused("file")
        book[name] = int(cents)
    return book


def save(book: dict[str, int]) -> None:
    with open(FILE, "w", encoding="utf-8", newline="\n") as f:
        f.write("book 1\n")
        for name, cents in book.items():
            f.write(f"{name} {cents}\n")
