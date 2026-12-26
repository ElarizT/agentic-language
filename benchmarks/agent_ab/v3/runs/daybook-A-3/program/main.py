"""Reads orders from standard input, stores the good ones and answers each."""
import sys

from fields import Refused, split
from order import check
from store import store


def main() -> None:
    sys.stdin.reconfigure(newline="\n")      # type: ignore[union-attr]
    good, bad = 0, 0
    for line in sys.stdin:
        try:
            total = store(check(split(line.rstrip("\n"))))
            good += 1
            print("ok" if total is None else f"ok, now {total}")
        except Refused as e:
            bad += 1
            print(f"error: {e}")
    print(f"{good} stored, {bad} refused")


main()
