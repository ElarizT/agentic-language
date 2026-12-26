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

    def plan(self, quantity: int, newest: bool = False) -> Taken:
        """The pieces that take would take, without taking them: from the oldest lots, or from the newest if newest."""
        taken: Taken = []
        for lot in (reversed(self.lots) if newest else self.lots):
            n = min(lot.left, quantity)
            if n > 0:
                taken.append((lot, n))
                quantity -= n
        return taken

    def take(self, quantity: int, newest: bool = False) -> Taken:
        """Take pieces out, from the oldest lots, or from the newest if newest. There must be enough."""
        taken = self.plan(quantity, newest)
        for lot, n in taken:
            lot.left -= n
        return taken

    def restock(self, taken: Taken, quantity: int, entry: int) -> int:
        """Pieces come back as new lots, the newest, with the number of this entry: one for each lot they were taken from,
        in the order in which they come back, those that were taken last first. Taken loses the pieces that came back. Returns their cost."""
        cost = 0
        while quantity > 0:
            lot, has = taken.pop()
            n = min(has, quantity)
            self.add(entry, n, lot.cost)
            quantity -= n
            cost += n * lot.cost
            if n < has:
                taken.append((lot, has - n))
        return cost

    def put_back(self, taken: Taken, quantity: int) -> int:
        """Pieces go back into the lots that they came from, those that were taken last first. Returns their cost."""
        cost = 0
        while quantity > 0:
            lot, has = taken.pop()
            n = min(has, quantity)
            lot.left += n
            quantity -= n
            cost += n * lot.cost
            if n < has:
                taken.append((lot, has - n))
        return cost


def cost(taken: Taken) -> int:
    return sum(n * lot.cost for lot, n in taken)
