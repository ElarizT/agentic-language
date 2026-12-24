"""Reads commands from standard input and answers them."""
import sys

from money import Refused, digits, parse, show
from report import export, rows
from rules import charge, checked, interest, shares
from store import load, save


def count(text: str, low: int, high: int) -> int:
    if not digits(text) or len(text) > 3 or not low <= int(text) <= high:
        raise Refused("number")
    return int(text)


def carry_out(book: dict[str, int], line: str) -> list[str]:
    """`add NAME AMOUNT`, `interest NAME PERCENT`, `charge NAME`, `shares NAME N`, `show`, `export` or `save`."""
    verb, *args = line.split(" ")
    if verb == "add" and len(args) == 2 and args[0]:
        book[args[0]] = checked(book.get(args[0], 0) + parse(args[1]))
        return ["ok"]
    if verb in ("interest", "charge", "shares") and args and args[0] not in book:
        raise Refused("name")
    if verb == "interest" and len(args) == 2:
        more = interest(book[args[0]], count(args[1], 0, 100))
        book[args[0]] = checked(book[args[0]] + more)
        return [show(more)]
    if verb == "charge" and len(args) == 1:
        less = charge(book[args[0]])
        book[args[0]] -= less
        return [show(less)]
    if verb == "shares" and len(args) == 2:
        return [" ".join(show(p) for p in shares(book[args[0]], count(args[1], 1, 100)))]
    if line == "show":
        return rows(book)
    if line == "export":
        return export(book)
    if line == "save":
        save(book)
        return ["ok"]
    raise Refused("command")


def main() -> None:
    sys.stdin.reconfigure(newline="\n")      # type: ignore[union-attr]
    try:
        book = load()
    except Refused as e:
        print(f"error: {e}")
        return
    for line in sys.stdin:
        try:
            for row in carry_out(book, line.rstrip("\n")):
                print(row)
        except Refused as e:
            print(f"error: {e}")


main()
