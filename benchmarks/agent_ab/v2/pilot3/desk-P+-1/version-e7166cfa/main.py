"""Reads the log of a helpdesk from standard input and answers each event."""
import sys

from clock import Refused
from desk import Desk
from event import parse
from report import answer

QUESTIONS = ("left", "list", "next", "work", "sum")


def main() -> None:
    sys.stdin.reconfigure(newline="\n")      # type: ignore[union-attr]
    desk = Desk()
    now = 0
    for line in sys.stdin:
        try:
            e = parse(line.rstrip("\n"))
            if e.time < now:
                raise Refused("time")
            now = e.time        # also if the event is refused
            if e.verb in QUESTIONS:
                for row in answer(desk, e):
                    print(row)
            else:
                print(desk.apply(e))
        except Refused as r:
            print(f"error: {r}")


main()
