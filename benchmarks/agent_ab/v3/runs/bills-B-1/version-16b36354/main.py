"""Reads the commands of a wholesaler from standard input and answers each."""
import sys

from command import Refused, parse
from orders import Book
from report import answer

QUESTIONS = ("show", "open", "account", "customers", "sales")


def main() -> None:
    sys.stdin.reconfigure(newline="\n")      # type: ignore[union-attr]
    book = Book()
    for line in sys.stdin:
        try:
            c = parse(line.rstrip("\n"))
            if c.verb in QUESTIONS:
                for row in answer(book, c):
                    print(row)
            else:
                print(book.apply(c))
        except Refused as e:
            print(f"error: {e}")


main()
