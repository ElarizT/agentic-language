"""Reads the results of a league from standard input and answers questions about it."""
import sys

from command import Refused, parse
from league import League
from report import answer
CHANGES = ("team", "result", "remove", "minus")
CHANGES = ("team", "result", "remove", "minus")


def main() -> None:
    sys.stdin.reconfigure(newline="\n")      # type: ignore[union-attr]
    league = League()
    for line in sys.stdin:
        try:
            c = parse(line.rstrip("\n"))
            if c.verb in CHANGES:
                print(league.apply(c))
            else:
                for row in answer(league, c):
                    print(row)
        except Refused as e:
            print(f"error: {e}")


main()
