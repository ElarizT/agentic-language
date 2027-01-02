"""Reads a text from standard input and prints it as a page of a certain width. `.width 40` sets the width from
there on. A last line `.contents`, `.count` or `.links` asks for something else than the page."""
import sys

from blocks import read
from contents import ORDERS, answer
from layout import page


def main() -> None:
    sys.stdin.reconfigure(newline="\n")      # type: ignore[union-attr]
    text = sys.stdin.read()
    last = text.removesuffix("\n").rpartition("\n")[2]
    if last in ORDERS:
        rows = answer(last, read(text.removesuffix("\n").removesuffix(last)))
    else:
        rows = page(read(text))
    for row in rows:
        print(row)


main()
