"""The pieces of one item that are in stock. Each purchase is a lot, and the oldest lot is used up first."""
from dataclasses import dataclass


@dataclass
class Lot:
    entry: int          # the purchase
    left: int
    cost: int           # of one piece


# Pieces from a lot, and how many.
Taken = list[tuple[Lot, int]]


class Lots:
    def __init__(self) -> None:
        self.lots: list[Lot] = []       # the oldest first, also those that are used up

    def left(self) -> int:
        return sum(lot.left for lot in self.lots)

    def value(self) -> int:
        return sum(lot.left * lot.cost for lot in self.lots)

    def add(self, entry: int, quantity: int, cost: int) -> None:
        self.lots.append(Lot(entry, quantity, cost))

    def take(self, quantity: int, newest: bool = False) -> Taken:
        """Take pieces out, from the oldest lots, or from the newest ones if newest. There must be enough."""
        taken: Taken = []
        for lot in (reversed(self.lots) if newest else self.lots):
            n = min(lot.left, quantity)
            if n > 0:
                lot.left -= n
                quantity -= n
                taken.append((lot, n))
        return taken

    def peek(self, quantity: int) -> int:
        """What the oldest pieces would cost if they were taken out now."""
        worth = 0
        for lot in self.lots:
            n = min(lot.left, quantity)
            worth += n * lot.cost
            quantity -= n
        return worth

    def put_back(self, entry: int, taken: Taken, quantity: int) -> int:
        """Pieces that come back become new lots, the newest, with the number of this entry: one for each lot they were taken from, same cost, those taken last come back first. Returns their cost."""
        cost = 0
        while quantity > 0:
            lot, has = taken.pop()
            n = min(has, quantity)
            self.lots.append(Lot(entry, n, lot.cost))
            quantity -= n
            cost += n * lot.cost
            if n < has:
                taken.append((lot, has - n))
        return cost


def cost(taken: Taken) -> int:
    return sum(n * lot.cost for lot, n in taken)
