"""The items and the sales, and what the commands do to them."""
from dataclasses import dataclass, field

from command import Command, Refused, number
from lots import Lots, Taken, cost


@dataclass
class Item:
    name: str
    lots: Lots = field(default_factory=Lots)
    minimum: int = 0
    profit: int = 0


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
        self.items: dict[str, Item] = {}        # in the order in which they were first bought
        self.sales: dict[int, Sale] = {}        # by the number of the entry
        self.buyers: dict[str, Buyer] = {}
        self.short: dict[str, Item] = {}        # below their minimum, in the order in which they fell below it
        self.entries = 0                        # how many there have been

    def item(self, name: str) -> Item:
        if name not in self.items:
            raise Refused("item")
        return self.items[name]

    def sale(self, n: int) -> Sale:
        if n not in self.sales:
            raise Refused("entry")
        return self.sales[n]

    def entry(self) -> int:
        """The number of a new entry: 1, 2, 3 and so on."""
        self.entries += 1
        return self.entries

    def watch(self, item: Item) -> None:
        """The stock or the minimum of an item has changed: is it short now?"""
        left = item.lots.left()
        if left > 0 and left >= item.minimum:
            self.short.pop(item.name, None)
        elif item.name not in self.short:
            self.short[item.name] = item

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
        return self.keep(name, number(c.words[1], 0))

    def buy(self, name: str, quantity: int, each: int) -> str:
        n = self.entry()
        item = self.items.setdefault(name, Item(name))
        item.lots.add(n, quantity, each)
        self.watch(item)
        return f"entry {n}"

    def sell(self, name: str, quantity: int, price: int, buyer: str) -> str:
        item = self.item(name)
        if item.lots.left() < quantity:
            raise Refused("stock")
        if price > 0 and cost(item.lots.pick(quantity)) > quantity * price:
            raise Refused("loss")
        n = self.entry()
        taken = item.lots.take(quantity)
        self.sales[n] = Sale(item, buyer, price, quantity, taken)
        item.profit += quantity * price - cost(taken)
        who = self.buyers.setdefault(buyer, Buyer())
        who.sales += 1
        who.paid += quantity * price
        self.watch(item)
        return f"entry {n}, cost {cost(taken)}"

    def back(self, number: int, quantity: int) -> str:
        """Pieces of a sale come back, and the buyer gets the money back."""
        sale = self.sale(number)
        if sum(n for _, n in sale.taken) < quantity:
            raise Refused("quantity")
        n = self.entry()
        worth = sale.item.lots.give_back(n, sale.taken, quantity)
        sale.item.profit -= quantity * sale.price - worth
        self.buyers[sale.buyer].paid -= quantity * sale.price
        self.watch(sale.item)
        return f"entry {n}, cost {worth}"

    def lose(self, name: str, quantity: int) -> str:
        """Pieces are broken or stolen."""
        item = self.item(name)
        if item.lots.left() < quantity:
            raise Refused("stock")
        n = self.entry()
        worth = cost(item.lots.take(quantity, newest=True))
        item.profit -= worth
        self.watch(item)
        return f"entry {n}, cost {worth}"

    def keep(self, name: str, minimum: int) -> str:
        """There should always be so many pieces of an item in stock."""
        item = self.item(name)
        item.minimum = minimum
        self.watch(item)
        return "ok"
