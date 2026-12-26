"""The pieces of one item that are in stock. Each purchase is a lot, and the oldest lot is used up first."""
from dataclasses import dataclass


@dataclass
class Lot:
    entry: int          # the purchase, or the return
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

    def take(self, quantity: int) -> Taken:
        """Take pieces out, from the oldest lots. There must be enough."""
        taken: Taken = []
        for lot in self.lots:
            n = min(lot.left, quantity)
            if n > 0:
                lot.left -= n
                quantity -= n
                taken.append((lot, n))
        return taken

    def take_newest(self, quantity: int) -> Taken:
        """Take pieces out, from the newest lots first. There must be enough."""
        taken: Taken = []
        for lot in reversed(self.lots):
            n = min(lot.left, quantity)
            if n > 0:
                lot.left -= n
                quantity -= n
                taken.append((lot, n))
        return taken

    def oldest_cost(self, quantity: int) -> int:
        """What the pieces that take() would take from the oldest lots cost. Changes nothing."""
        cost = 0
        for lot in self.lots:
            n = min(lot.left, quantity)
            cost += n * lot.cost
            quantity -= n
        return cost

    def give_back(self, taken: Taken, quantity: int, entry: int) -> int:
        """Pieces come back as new lots, the newest there are, with the number of this entry.
        One lot for each lot that they were taken from, those that were taken last come back first.
        Returns their cost."""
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
