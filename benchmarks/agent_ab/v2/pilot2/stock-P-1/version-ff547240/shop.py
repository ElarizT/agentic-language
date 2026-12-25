"""The items and the sales, and what the commands do to them."""
from dataclasses import dataclass, field

from command import Command, Refused, number
from lots import Lots, Taken, cost


@dataclass
class Sale:
    item: "Item"
    buyer: str
    price: int              # of one piece
    sold: int
    taken: Taken            # the pieces that have not come back


@dataclass
class Buyer:
    sales: int = 0
    paid: int = 0


@dataclass
class Rec:
    """A change that was made: an entry (buy, sell, back, lose), or a minimum (entry 0)."""
    kind: str
    entry: int              # its number; 0 for a minimum
    clock: int              # the order of the changes
    item: str = ""
    qty: int = 0
    num: int = 0            # the cost of one piece (buy), the price of one piece (sell), the minimum (min)
    target: int = 0         # back: the sale
    buyer: str = ""         # sell, back: the buyer
    price: int = 0          # back: the price of one piece of the sale


class Item:
    def __init__(self, name: str) -> None:
        self.name = name
        self.lots = Lots()
        self.minimum = 0
        self.profit = 0
        self.first = 0                          # the entry of the first purchase that is still there
        self.sales: dict[int, Sale] = {}        # the sales of this item that are still there, by entry
        self.history: list[Rec] = []            # the changes to this item that are still there, in order
        self.short_since: int | None = None     # the clock when it fell below its minimum; None if not short

    def apply(self, r: Rec) -> int:
        """Make a change, or raise Refused and change nothing. Returns the cost, for the answer."""
        worth = 0
        if r.kind == "buy":
            self.lots.add(r.entry, r.qty, r.num)
            if self.first == 0:
                self.first = r.entry
        elif r.kind == "sell":
            if self.lots.left() < r.qty:
                raise Refused("stock")
            taken = self.lots.take(r.qty)
            self.sales[r.entry] = Sale(self, r.buyer, r.num, r.qty, taken)
            worth = cost(taken)
            self.profit += r.qty * r.num - worth
        elif r.kind == "back":
            sale = self.sales.get(r.target)
            if sale is None:
                raise Refused("entry")
            if sum(n for _, n in sale.taken) < r.qty:
                raise Refused("quantity")
            worth = self.lots.put_back(sale.taken, r.qty)
            self.profit -= r.qty * sale.price - worth
        elif r.kind == "lose":
            if self.lots.left() < r.qty:
                raise Refused("stock")
            worth = cost(self.lots.take(r.qty))
            self.profit -= worth
        else:                                   # min
            if not self.lots.lots:
                raise Refused("item")
            self.minimum = r.num
        self.watch(r.clock)
        return worth

    def watch(self, clock: int) -> None:
        """The stock or the minimum has changed: is it short now?"""
        if self.lots.left() < self.minimum:
            if self.short_since is None:
                self.short_since = clock
        else:
            self.short_since = None


class Shop:
    def __init__(self) -> None:
        self.items: dict[str, Item] = {}
        self.records: dict[int, Rec] = {}       # the entries that are still there, by number
        self.buyers: dict[str, Buyer] = {}
        self.entries = 0                        # the last number given to an entry
        self.clock = 0                          # the last change made

    def item(self, name: str) -> Item:
        if name not in self.items:
            raise Refused("item")
        return self.items[name]

    def sale(self, n: int) -> Sale:
        r = self.records.get(n)
        if r is None or r.kind != "sell":
            raise Refused("entry")
        return self.items[r.item].sales[n]

    def short_items(self) -> list[Item]:
        """The items below their minimum, in the order in which they fell below it."""
        short = [i for i in self.items.values() if i.short_since is not None]
        return sorted(short, key=lambda i: i.short_since or 0)

    def new(self, kind: str, **kw: object) -> Rec:
        """A change that would be made now. Its number is only kept if it is made."""
        entry = 0 if kind == "min" else self.entries + 1
        return Rec(kind, entry, self.clock + 1, **kw)  # type: ignore[arg-type]

    def commit(self, r: Rec) -> None:
        self.clock = r.clock
        if r.entry:
            self.entries = r.entry
            self.records[r.entry] = r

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
        item = self.items.get(name) or Item(name)
        r = self.new("buy", item=name, qty=quantity, num=each)
        item.apply(r)
        item.history.append(r)
        self.items[name] = item
        self.commit(r)
        return f"entry {r.entry}"

    def sell(self, name: str, quantity: int, price: int, buyer: str) -> str:
        item = self.item(name)
        r = self.new("sell", item=name, qty=quantity, num=price, buyer=buyer)
        worth = item.apply(r)
        item.history.append(r)
        who = self.buyers.setdefault(buyer, Buyer())
        who.sales += 1
        who.paid += quantity * price
        self.commit(r)
        return f"entry {r.entry}, cost {worth}"

    def back(self, n: int, quantity: int) -> str:
        """Pieces of a sale come back, and the buyer gets the money back."""
        sale = self.sale(n)
        r = self.new("back", item=self.records[n].item, qty=quantity, target=n,
                     buyer=sale.buyer, price=sale.price)
        item = self.items[r.item]
        worth = item.apply(r)
        item.history.append(r)
        self.buyers[sale.buyer].paid -= quantity * sale.price
        self.commit(r)
        return f"entry {r.entry}, cost {worth}"

    def lose(self, name: str, quantity: int) -> str:
        """Pieces are broken or stolen."""
        item = self.item(name)
        r = self.new("lose", item=name, qty=quantity)
        worth = item.apply(r)
        item.history.append(r)
        self.commit(r)
        return f"entry {r.entry}, cost {worth}"

    def keep(self, name: str, minimum: int) -> str:
        """There should always be so many pieces of an item in stock."""
        item = self.item(name)
        r = self.new("min", item=name, num=minimum)
        item.apply(r)
        item.history.append(r)
        self.commit(r)
        return "ok"

    def cancel(self, n: int) -> str:
        """Take an entry back: the item is worked out again without it, and it must still be possible."""
        r = self.records.get(n)
        if r is None:
            raise Refused("entry")
        old = self.items[r.item]
        fresh = Item(old.name)
        try:
            for x in old.history:
                if x is not r:
                    fresh.apply(x)
                    fresh.history.append(x)
        except Refused:
            raise Refused("needed")
        if fresh.lots.lots:
            self.items[old.name] = fresh
        else:
            del self.items[old.name]
        del self.records[n]
        if r.kind == "sell":
            who = self.buyers[r.buyer]
            who.sales -= 1
            who.paid -= r.qty * r.num
        elif r.kind == "back":
            self.buyers[r.buyer].paid += r.qty * r.price
        return "ok"
