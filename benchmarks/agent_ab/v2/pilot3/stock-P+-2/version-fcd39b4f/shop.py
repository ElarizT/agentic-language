"""The items and the sales, and what the commands do to them.

Every item keeps a journal of the changes that were made to it. A cancelled entry is left out of
the journal, and the item is built again from the rest of its journal.
"""
from dataclasses import dataclass, field
from typing import Any, Optional

from command import Command, Refused, number
from lots import Lots, Taken, cost

# The journal holds tuples (kind, clock, entry, ...); `entry` is None for `min`, which is no entry.
#   ("buy", clock, entry, quantity, each)
#   ("sell", clock, entry, quantity, price, buyer)
#   ("back", clock, entry, sale entry, quantity)
#   ("lose", clock, entry, quantity)
#   ("min", clock, None, minimum)


class Item:
    def __init__(self, name: str) -> None:
        self.name = name
        self.lots = Lots()
        self.minimum = 0
        self.profit = 0
        self.first: Optional[int] = None    # the entry of the first purchase that is kept
        self.fell: Optional[int] = None     # the clock when it fell below its minimum, if it is below
        self.sales: dict[int, "Sale"] = {}  # by the number of the entry
        self.journal: list[tuple[Any, ...]] = []

    def watch(self, clock: int) -> None:
        """The stock or the minimum has changed: is it short now?"""
        if self.lots.left() >= self.minimum:
            self.fell = None
        elif self.fell is None:
            self.fell = clock

    def do(self, ev: tuple[Any, ...]) -> int:
        """Carry out one change. Refused changes leave the item as it was. Returns the cost, if any."""
        kind, clock, entry = ev[0], ev[1], ev[2]
        result = 0
        if kind == "buy":
            quantity, each = ev[3], ev[4]
            self.lots.add(entry, quantity, each)
            if self.first is None:
                self.first = entry
        elif kind == "sell":
            quantity, price, buyer = ev[3], ev[4], ev[5]
            if self.lots.left() < quantity:
                raise Refused("stock")
            taken = self.lots.take(quantity)
            self.sales[entry] = Sale(self, buyer, price, quantity, taken)
            self.profit += quantity * price - cost(taken)
            result = cost(taken)
        elif kind == "back":
            sale = self.sales.get(ev[3])
            if sale is None:
                raise Refused("entry")
            quantity = ev[4]
            if sum(n for _, n in sale.taken) < quantity:
                raise Refused("quantity")
            worth = self.lots.put_back(sale.taken, quantity)
            self.profit -= quantity * sale.price - worth
            result = worth
        elif kind == "lose":
            quantity = ev[3]
            if self.lots.left() < quantity:
                raise Refused("stock")
            worth = cost(self.lots.take(quantity))
            self.profit -= worth
            result = worth
        else:
            if self.first is None:
                raise Refused("item")
            self.minimum = ev[3]
        self.watch(clock)
        self.journal.append(ev)
        return result


@dataclass
class Sale:
    item: Item
    buyer: str
    price: int              # of one piece
    sold: int
    taken: Taken            # the pieces that have not come back


@dataclass
class Buyer:
    sales: int = 0
    paid: int = 0


class Shop:
    def __init__(self) -> None:
        self.items: dict[str, Item] = {}        # the items that have a purchase kept
        self.sales: dict[int, Sale] = {}        # by the number of the entry
        self.buyers: dict[str, Buyer] = {}
        self.owner: dict[int, str] = {}         # the item of each entry that has not been cancelled
        self.entries = 0                        # how many there have been
        self.clock = 0                          # counts every change, also `min`

    def item(self, name: str) -> Item:
        if name not in self.items:
            raise Refused("item")
        return self.items[name]

    def sale(self, n: int) -> Sale:
        if n not in self.sales:
            raise Refused("entry")
        return self.sales[n]

    def short(self) -> list[Item]:
        """Below their minimum, in the order in which they fell below it."""
        return sorted((i for i in self.items.values() if i.fell is not None), key=lambda i: i.fell or 0)

    def apply(self, c: Command) -> str:
        """Carry out a command that changes something, and return the answer."""
        name = c.words[0]
        if c.verb == "buy":
            return self.buy(name, number(c.words[1], 1), number(c.words[2], 0))
        if c.verb == "sell":
            return self.sell(name, number(c.words[1], 1), number(c.words[2], 0), c.words[3])
        if c.verb == "back":
            return self.back(number(name, 1), number(c.words[1], 1))
        if c.verb == "lose":
            return self.lose(name, number(c.words[1], 1))
        if c.verb == "cancel":
            return self.cancel(number(name, 1))
        return self.keep(name, number(c.words[1], 0))

    def buy(self, name: str, quantity: int, each: int) -> str:
        n = self.entries + 1
        item = self.items.setdefault(name, Item(name))
        item.do(("buy", self.clock + 1, n, quantity, each))
        self.clock += 1
        self.entries = n
        self.owner[n] = name
        return f"entry {n}"

    def sell(self, name: str, quantity: int, price: int, buyer: str) -> str:
        item = self.item(name)
        n = self.entries + 1
        worth = item.do(("sell", self.clock + 1, n, quantity, price, buyer))
        sale = item.sales[n]
        self.clock += 1
        self.entries = n
        self.owner[n] = name
        self.sales[n] = sale
        who = self.buyers.setdefault(buyer, Buyer())
        who.sales += 1
        who.paid += quantity * price
        return f"entry {n}, cost {worth}"

    def back(self, number: int, quantity: int) -> str:
        """Pieces of a sale come back, and the buyer gets the money back."""
        sale = self.sale(number)
        n = self.entries + 1
        worth = sale.item.do(("back", self.clock + 1, n, number, quantity))
        self.clock += 1
        self.entries = n
        self.owner[n] = sale.item.name
        self.buyers[sale.buyer].paid -= quantity * sale.price
        return f"entry {n}, cost {worth}"

    def lose(self, name: str, quantity: int) -> str:
        """Pieces are broken or stolen."""
        item = self.item(name)
        n = self.entries + 1
        worth = item.do(("lose", self.clock + 1, n, quantity))
        self.clock += 1
        self.entries = n
        self.owner[n] = name
        return f"entry {n}, cost {worth}"

    def keep(self, name: str, minimum: int) -> str:
        """There should always be so many pieces of an item in stock."""
        item = self.item(name)
        item.do(("min", self.clock + 1, None, minimum))
        self.clock += 1
        return "ok"

    def cancel(self, n: int) -> str:
        """Entry n is taken back: the items are built again without it, and the others must still be possible."""
        name = self.owner.get(n)
        if name is None:
            raise Refused("entry")
        old = self.items[name]
        gone = next(ev for ev in old.journal if ev[2] == n)
        rest = [ev for ev in old.journal if ev[2] != n]
        new = Item(name)
        try:
            for ev in rest:
                new.do(ev)
        except Refused:
            raise Refused("needed")
        # The buyers: a sale was paid, and a return gives the money back.
        if gone[0] == "sell":
            who = self.buyers[gone[5]]
            who.sales -= 1
            who.paid -= gone[3] * gone[4]
        elif gone[0] == "back":
            sale = old.sales[gone[3]]
            self.buyers[sale.buyer].paid += gone[4] * sale.price
        for m in old.sales:
            del self.sales[m]
        self.sales.update(new.sales)
        if new.first is None:
            del self.items[name]
        else:
            self.items[name] = new
        del self.owner[n]
        return "ok"
