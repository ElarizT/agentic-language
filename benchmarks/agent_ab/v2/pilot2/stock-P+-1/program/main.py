"""Reads the commands of a shop from standard input and answers each."""
import sys

from command import Refused, number, parse
from report import answer
from shop import Shop

CHANGES = ("buy", "sell", "back", "lose", "min")


def main() -> None:
    sys.stdin.reconfigure(newline="\n")      # type: ignore[union-attr]
    shop = Shop()
    for line in sys.stdin:
        try:
            c = parse(line.rstrip("\n"))
            if c.verb == "cancel":
                print(shop.cancel(number(c.words[0], 1)))
            elif c.verb in CHANGES:
                print(shop.apply(c))
            else:
                for row in answer(shop, c):
                    print(row)
        except Refused as e:
            print(f"error: {e}")


main()
