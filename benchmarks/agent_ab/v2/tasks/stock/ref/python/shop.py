"""The items and the sales, and what the commands do to them."""
from dataclasses import dataclass, field

from command import Command, Refused, number
from lots import Lots, Taken, cost


@dataclass(frozen=True)
class Step:
    """A command that was carried out on an item."""
    time: int               # its place among all commands that were carried out
    entry: int              # 0: it is no entry
    verb: str
    quantity: int
    money: int = 0          # for one piece
    buyer: str = ""
    sale: int = 0           # the entry that the pieces come back from


@dataclass
class Sale:
    item: str
    buyer: str
    price: int              # of one piece
    sold: int
    taken: Taken            # the pieces that have not come back


@dataclass
class Item:
    name: str
    lots: Lots = field(default_factory=Lots)
    minimum: int = 0
    profit: int = 0
    fell: int = 0           # the time at which it fell below its minimum; 0: it is not below
    sales: dict[int, Sale] = field(default_factory=dict)        # by the number of the entry
    steps: list[Step] = field(default_factory=list)             # all that led to this; the first is a purchase

    def do(self, s: Step) -> int:
        """Carry out a step, and return what the pieces have cost."""
        worth = 0
        if s.verb == "buy":
            self.lots.add(s.entry, s.quantity, s.money)
        elif not self.steps:
            raise Refused("item")
        elif s.verb == "min":
            self.minimum = s.quantity
        elif s.verb == "back":
            if s.sale not in self.sales:
                raise Refused("entry")
            sale = self.sales[s.sale]
            if sum(n for _, n in sale.taken) < s.quantity:
                raise Refused("quantity")
            worth = self.lots.put_back(sale.taken, s.quantity)
            self.profit -= s.quantity * sale.price - worth
        else:
            if self.lots.left() < s.quantity:
                raise Refused("stock")
            taken = self.lots.take(s.quantity)
            worth = cost(taken)
            self.profit += s.quantity * s.money - worth
            if s.verb == "sell":
                self.sales[s.entry] = Sale(self.name, s.buyer, s.money, s.quantity, taken)
        if self.lots.left() >= self.minimum:
            self.fell = 0
        elif not self.fell:
            self.fell = s.time
        self.steps.append(s)
        return worth


@dataclass
class Buyer:
    sales: int = 0
    paid: int = 0


class Shop:
    def __init__(self) -> None:
        self.items: dict[str, Item] = {}
        self.where: dict[int, Item] = {}        # the item of each entry that counts
        self.buyers: dict[str, Buyer] = {}
        self.entries = 0                        # how many there have been
        self.time = 0                           # how many steps there have been

    def item(self, name: str) -> Item:
        if name not in self.items:
            raise Refused("item")
        return self.items[name]

    def sale(self, n: int) -> Sale:
        if n not in self.where or n not in self.where[n].sales:
            raise Refused("entry")
        return self.where[n].sales[n]

    def pay(self, buyer: str, sales: int, money: int) -> None:
        who = self.buyers.setdefault(buyer, Buyer())
        who.sales += sales
        who.paid += money

    def apply(self, c: Command) -> str:
        """Carry out a command that changes something, and return the answer."""
        name = c.words[0]
        if c.verb == "cancel":
            return self.cancel(number(name, 1))
        n, time = self.entries + 1, self.time + 1
        if c.verb == "buy":
            s = Step(time, n, "buy", number(c.words[1], 1), number(c.words[2], 0))
        elif c.verb == "sell":
            s = Step(time, n, "sell", number(c.words[1], 1), number(c.words[2], 0), c.words[3])
        elif c.verb == "back":
            sold, quantity = number(name, 1), number(c.words[1], 1)
            name = self.sale(sold).item
            s = Step(time, n, "back", quantity, sale=sold)
        elif c.verb == "lose":
            s = Step(time, n, "lose", number(c.words[1], 1))
        else:
            s = Step(time, 0, "min", number(c.words[1], 0))
        item = self.items.get(name) or Item(name)
        worth = item.do(s)
        self.items[name] = item
        self.time = time
        if c.verb == "min":
            return "ok"
        self.entries = n
        self.where[n] = item
        if c.verb == "sell":
            self.pay(s.buyer, 1, s.quantity * s.money)
        if c.verb == "back":
            sale = item.sales[s.sale]
            self.pay(sale.buyer, 0, -s.quantity * sale.price)
        return f"entry {n}" if c.verb == "buy" else f"entry {n}, cost {worth}"

    def cancel(self, n: int) -> str:
        """Everything becomes as if the entry had never been made."""
        if n not in self.where:
            raise Refused("entry")
        old = self.where[n]
        new = Item(old.name)
        try:
            for s in old.steps:
                if s.entry != n:
                    new.do(s)
        except Refused:
            raise Refused("needed")
        gone = next(s for s in old.steps if s.entry == n)
        if gone.verb == "sell":
            self.pay(gone.buyer, -1, -gone.quantity * gone.money)
        if gone.verb == "back":
            sale = old.sales[gone.sale]
            self.pay(sale.buyer, 0, gone.quantity * sale.price)
        del self.where[n]
        for s in new.steps:
            if s.entry:
                self.where[s.entry] = new
        if new.steps:
            self.items[new.name] = new
        else:
            del self.items[new.name]
        return "ok"
