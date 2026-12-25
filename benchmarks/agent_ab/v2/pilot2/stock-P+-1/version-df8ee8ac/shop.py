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
    first: int = 0         # the entry of the first purchase
    since: int = 0         # the moment it fell below its minimum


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


@dataclass
class Record:
    """A change that was made: its moment, its entry (0 for a minimum) and its command."""
    seq: int
    entry: int
    command: Command


class Shop:
    def __init__(self) -> None:
        self.items: dict[str, Item] = {}        # by name
        self.sales: dict[int, Sale] = {}        # by the number of the entry
        self.buyers: dict[str, Buyer] = {}
        self.short: dict[str, Item] = {}        # below their minimum
        self.entries = 0                        # how many there have been
        self.clock = 0                          # counts the changes
        self.history: dict[str, list[Record]] = {}          # the changes that stand, of each item
        self.where: dict[int, tuple[str, Record]] = {}      # the item and the change of each entry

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
        if item.lots.left() >= item.minimum:
            self.short.pop(item.name, None)
        elif item.name not in self.short:
            self.short[item.name] = item
            item.since = self.clock

    def apply(self, c: Command) -> str:
        """Carry out a command that changes something, and return the answer."""
        self.clock += 1
        name = c.words[0]
        if c.verb == "buy":
            out = self.buy(name, number(c.words[1], 1), number(c.words[2], 0))
        elif c.verb == "sell":
            out = self.sell(name, number(c.words[1], 1), number(c.words[2], 0), c.words[3])
        elif c.verb == "back":
            out = self.back(number(name, 1), number(c.words[1], 1))
        elif c.verb == "lose":
            out = self.lose(name, number(c.words[1], 1))
        else:
            out = self.keep(name, number(c.words[1], 0))
        entry = 0 if c.verb == "min" else self.entries
        owner = self.sales[int(name)].item.name if c.verb == "back" else name
        rec = Record(self.clock, entry, c)
        self.history.setdefault(owner, []).append(rec)
        if entry:
            self.where[entry] = (owner, rec)
        return out

    def buy(self, name: str, quantity: int, each: int) -> str:
        n = self.entry()
        if name not in self.items:
            self.items[name] = Item(name, first=n)
        item = self.items[name]
        item.lots.add(n, quantity, each)
        self.watch(item)
        return f"entry {n}"

    def sell(self, name: str, quantity: int, price: int, buyer: str) -> str:
        item = self.item(name)
        if item.lots.left() < quantity:
            raise Refused("stock")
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
        worth = sale.item.lots.put_back(sale.taken, quantity)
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
        worth = cost(item.lots.take(quantity))
        item.profit -= worth
        self.watch(item)
        return f"entry {n}, cost {worth}"

    def keep(self, name: str, minimum: int) -> str:
        """There should always be so many pieces of an item in stock."""
        item = self.item(name)
        item.minimum = minimum
        self.watch(item)
        return "ok"

    def cancel(self, n: int) -> str:
        """Takes the entry n back, as if it had never been made. What comes after it must still be possible.
        Only the changes of the item of the entry are replayed."""
        if n not in self.where:
            raise Refused("entry")
        name, gone = self.where[n]
        kept = [r for r in self.history[name] if r is not gone]
        fresh = Shop()
        for r in kept:
            fresh.clock = r.seq - 1
            if r.entry:
                fresh.entries = r.entry - 1
            try:
                fresh.apply(r.command)
            except Refused:
                raise Refused("needed")
        c = gone.command
        if c.verb == "sell":
            sale = self.sales.pop(n)
            who = self.buyers[sale.buyer]
            who.sales -= 1
            who.paid -= sale.sold * sale.price
        elif c.verb == "back":
            sale = self.sales[int(c.words[0])]
            self.buyers[sale.buyer].paid += int(c.words[1]) * sale.price
        del self.where[n]
        self.sales.update(fresh.sales)
        item = fresh.items.get(name)
        if item is None:
            self.items.pop(name, None)
            self.short.pop(name, None)
            self.history.pop(name, None)
        else:
            self.items[name] = item
            self.history[name] = kept
            if name in fresh.short:
                self.short[name] = item
            else:
                self.short.pop(name, None)
        return "ok"
