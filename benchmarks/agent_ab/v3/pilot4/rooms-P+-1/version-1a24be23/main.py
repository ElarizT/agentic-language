"""Reads the commands for the rooms of a house from standard input and answers each."""
import sys

from command import Refused, parse
from desk import apply
from plan import Plan
from report import answer

CHANGES = ("room", "book", "find", "move", "cancel")


def main() -> None:
    sys.stdin.reconfigure(newline="\n")      # type: ignore[union-attr]
    plan = Plan()
    for line in sys.stdin:
        try:
            c = parse(line.rstrip("\n"))
            if c.verb in CHANGES:
                print(apply(plan, c))
            else:
                for row in answer(plan, c):
                    print(row)
        except Refused as e:
            print(f"error: {e}")


main()
