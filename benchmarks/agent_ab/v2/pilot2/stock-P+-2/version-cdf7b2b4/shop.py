"""The items and the sales, and what the commands do to them."""
from dataclasses import dataclass, field

from command import Command, Refused, number
from lots import Lots, Taken, cost


@dataclass(frozen=True)
class Rec:
    """A change that is in effect. `entry` is its number (None for min); `seq` orders all the changes."""
    kind: str               # buy, sell, back, lose or min
    seq: int
    entry: int | None
    item: str
    quantity: int = 0       # of pieces; for min, the minimum
    price: int = 0          # buy: cost of one piece; sell and back: price of one piece
    buyer: str = ""         # sell, and back: the buyer of the sale
    sale: int = 0           # back: the entry of the sale


@dataclass
class Item:
    name: str
    lots: Lots = field(default_factory=Lots)
    minimum: int = 0
    profit: int = 0
    recs: list[Rec] = field(default_factory=list)   # the changes in effect, in order
    short_since: int | None = None                  # seq of the change that made it short; None if not short

    def do(self, rec: Rec, sales: dict[int, "Sale"]) -> int:
        """Carry out a change of this item. Refused, and nothing changes, if it can't be. Returns the cost."""
        worth = 0
        if rec.kind == "buy":
            self.lots.add(rec.entry or 0, rec.quantity, rec.price)
        elif rec.kind == "sell":
            if self.lots.left() < rec.quantity:
                raise Refused("stock")
            taken = self.lots.take(rec.quantity)
            worth = cost(taken)
            sales[rec.entry or 0] = Sale(self, rec.buyer, rec.price, rec.quantity, taken)
            self.profit += rec.quantity * rec.price - worth
        elif rec.kind == "back":
            sale = sales.get(rec.sale)
            if sale is None:
                raise Refused("entry")
            if sum(n for _, n in sale.taken) < rec.quantity:
                raise Refused("quantity")
            worth = self.lots.put_back(sale.taken, rec.quantity)
            self.profit -= rec.quantity * sale.price - worth
        elif rec.kind == "lose":
            if self.lots.left() < rec.quantity:
                raise Refused("stock")
            worth = cost(self.lots.take(rec.quantity))
            self.profit -= worth
        else:
            self.minimum = rec.quantity
        if self.lots.left() >= self.minimum:
            self.short_since = None
        elif self.short_since is None:
            self.short_since = rec.seq
        return worth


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
        self.items: dict[str, Item] = {}        # the items that have changes in effect
        self.sales: dict[int, Sale] = {}        # by the number of the entry
        self.buyers: dict[str, Buyer] = {}
        self.records: dict[int, Rec] = {}       # the entries in effect, by number
        self.entries = 0                        # how many there have been
        self.clock = 0                          # how many changes there have been

    def item(self, name: str) -> Item:
        if name not in self.items:
            raise Refused("item")
        return self.items[name]

    def sale(self, n: int) -> Sale:
        if n not in self.sales:
            raise Refused("entry")
        return self.sales[n]

    def short_items(self) -> list[Item]:
        """The items below their minimum, in the order in which they fell below it."""
        short = [i for i in self.items.values() if i.short_since is not None]
        return sorted(short, key=lambda i: i.short_since or 0)

    def commit(self, item: Item, rec: Rec) -> None:
        item.recs.append(rec)
        self.items[item.name] = item
        self.clock = rec.seq
        if rec.entry is not None:
            self.entries = rec.entry
            self.records[rec.entry] = rec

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
        item = self.items[name] if name in self.items else Item(name)
        rec = Rec("buy", self.clock + 1, self.entries + 1, name, quantity=quantity, price=each)
        item.do(rec, self.sales)
        self.commit(item, rec)
        return f"entry {rec.entry}"

    def sell(self, name: str, quantity: int, price: int, buyer: str) -> str:
        item = self.item(name)
        rec = Rec("sell", self.clock + 1, self.entries + 1, name, quantity=quantity, price=price, buyer=buyer)
        worth = item.do(rec, self.sales)
        self.commit(item, rec)
        who = self.buyers.setdefault(buyer, Buyer())
        who.sales += 1
        who.paid += quantity * price
        return f"entry {rec.entry}, cost {worth}"

    def back(self, number: int, quantity: int) -> str:
        """Pieces of a sale come back, and the buyer gets the money back."""
        sale = self.sale(number)
        item = sale.item
        rec = Rec("back", self.clock + 1, self.entries + 1, item.name, quantity=quantity,
                  price=sale.price, buyer=sale.buyer, sale=number)
        worth = item.do(rec, self.sales)
        self.commit(item, rec)
        self.buyers[sale.buyer].paid -= quantity * sale.price
        return f"entry {rec.entry}, cost {worth}"

    def lose(self, name: str, quantity: int) -> str:
        """Pieces are broken or stolen."""
        item = self.item(name)
        rec = Rec("lose", self.clock + 1, self.entries + 1, name, quantity=quantity)
        worth = item.do(rec, self.sales)
        self.commit(item, rec)
        return f"entry {rec.entry}, cost {worth}"

    def keep(self, name: str, minimum: int) -> str:
        """There should always be so many pieces of an item in stock."""
        item = self.item(name)
        rec = Rec("min", self.clock + 1, None, name, quantity=minimum)
        item.do(rec, self.sales)
        self.commit(item, rec)
        return "ok"

    def cancel(self, n: int) -> str:
        """Take back the entry n: as if it had never been made. Refused, and nothing changes, if a later change needs it."""
        rec = self.records.get(n)
        if rec is None:
            raise Refused("entry")
        item = self.items[rec.item]
        # Replay the other changes of the item from the start; they must all still be possible.
        fresh = Item(item.name)
        local: dict[int, Sale] = {}
        try:
            for r in item.recs:
                if r is rec:
                    continue
                if r.kind != "buy" and not fresh.recs:
                    raise Refused("needed")
                fresh.do(r, local)
                fresh.recs.append(r)
        except Refused:
            raise Refused("needed")
        # Nothing has failed: change the shop.
        for r in item.recs:
            if r.kind == "sell":
                del self.sales[r.entry or 0]
        for no, sale in local.items():
            sale.item = item
            self.sales[no] = sale
        item.lots = fresh.lots
        item.minimum = fresh.minimum
        item.profit = fresh.profit
        item.short_since = fresh.short_since
        item.recs = fresh.recs
        del self.records[n]
        if rec.kind == "sell":
            who = self.buyers[rec.buyer]
            who.sales -= 1
            who.paid -= rec.quantity * rec.price
        elif rec.kind == "back":
            self.buyers[rec.buyer].paid += rec.quantity * rec.price
        if not item.recs:
            del self.items[item.name]
        return "ok"
