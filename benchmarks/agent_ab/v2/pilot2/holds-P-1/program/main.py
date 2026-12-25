"""Reads commands from standard input and answers them."""
import sys

from command import Refused, parse
from ledger import Ledger
from report import accounts_table, table


def batch(ledger: Ledger, lines: list[str]) -> tuple[Ledger, str]:
    """Carry out all of the lines or none. Returns the ledger afterwards, and the answer."""
    trial = ledger.copy()
    for number, line in enumerate(lines, 1):
        try:
            trial.apply(parse(line))
        except Refused as e:
            return ledger, f"error: line {number}: {e}"
    return trial, f"ok {len(lines)}"


def main() -> None:
    sys.stdin.reconfigure(newline="\n")      # type: ignore[union-attr]
    ledger = Ledger()
    waiting: list[str] | None = None        # the lines of a batch that has not ended
    for line in sys.stdin:
        line = line.rstrip("\n")
        if waiting is not None:
            if line == "end":
                ledger, answer = batch(ledger, waiting)
                waiting = None
                print(answer)
            else:
                waiting.append(line)
        elif line == "batch":
            waiting = []
        elif line == "show":
            for row in table(ledger):
                print(row)
        elif line == "table":
            for row in accounts_table(ledger):
                print(row)
        else:
            try:
                print(ledger.apply(parse(line)))
            except Refused as e:
                print(f"error: {e}")
    if waiting is not None:
        print("error: no end")


main()
