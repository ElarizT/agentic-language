"""Reads edits and questions from standard input and prints the answers."""
import sys

from edit import Edit, Refused, parse
from merge import merge
from view import ask, by_time


def main() -> None:
    sys.stdin.reconfigure(newline="\n")      # type: ignore[union-attr]
    lines = [line.rstrip("\n") for line in sys.stdin]
    split = lines.index("---") if "---" in lines else len(lines)
    edits: list[Edit] = []
    for number, line in enumerate(lines[:split], 1):
        try:
            edits.append(parse(line))
        except Refused as e:
            print(f"error: line {number}: {e}")
    doc = merge(edits)
    order = by_time(doc)
    for line in lines[split + 1:]:
        try:
            for row in ask(doc, order, line):
                print(row)
        except Refused as e:
            print(f"error: {e}")


main()
