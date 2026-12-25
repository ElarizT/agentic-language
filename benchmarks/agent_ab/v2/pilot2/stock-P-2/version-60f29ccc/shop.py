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
    first: int = 0              # the entry of the purchase that made it
    short: int | None = None    # the time at which it fell below its minimum; None while it is not short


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
class Event:
    """A change that was made: an entry, or a change of minimum (entry 0)."""
    clock: int          # the order in which the changes were made
    kind: str           # buy, sell, back, lose or min
    item: str
    entry: int          # the number of the entry; 0 for min
    quantity: int = 0   # of pieces; for min, the minimum
    price: int = 0      # of one piece: the cost of a buy, the price of a sell
    buyer: str = ""
    sale: int = 0       # for back: the entry of the sale


class Shop:
    def __init__(self) -> None:
        self.items: dict[str, Item] = {}
        self.sales: dict[int, Sale] = {}        # by the number of the entry
        self.buyers: dict[str, Buyer] = {}
        self.entries = 0                        # the number of the last entry
        self.clock = 0
        self.where: dict[int, Event] = {}       # the entries that are not cancelled
        self.history: dict[str, list[Event]] = {}   # per item, the changes that were made, in order

    def item(self, name: str) -> Item:
        if name not in self.items:
            raise Refused("item")
        return self.items[name]

    def sale(self, n: int) -> Sale:
        if n not in self.sales:
            raise Refused("entry")
        return self.sales[n]

    def watch(self, item: Item, clock: int) -> None:
        """The stock or the minimum of an item has changed: is it short now?"""
        if item.lots.left() >= item.minimum:
            item.short = None
        elif item.short is None:
            item.short = clock

    def apply(self, c: Command) -> str:
        """Carry out a command that changes something, and return the answer."""
        name = c.words[0]
        if c.verb == "cancel":
            return self.cancel(number(name, 1))
        self.clock += 1
        nxt = self.entries + 1
        if c.verb == "buy":
            return self.record(Event(self.clock, "buy", name, nxt, quantity=number(c.words[1], 1),
                                     price=number(c.words[2], 0)))
        if c.verb == "sell":
            return self.record(Event(self.clock, "sell", name, nxt, quantity=number(c.words[1], 1),
                                     price=number(c.words[2], 0), buyer=c.words[3]))
        if c.verb == "back":
            n = number(name, 1)
            quantity = number(c.words[1], 1)
            sale = self.sale(n)
            return self.record(Event(self.clock, "back", sale.item.name, nxt, quantity=quantity, sale=n))
        if c.verb == "lose":
            return self.record(Event(self.clock, "lose", name, nxt, quantity=number(c.words[1], 1)))
        return self.record(Event(self.clock, "min", name, 0, quantity=number(c.words[1], 0)))

    def record(self, ev: Event) -> str:
        answer = self.execute(ev)
        if ev.kind != "min":
            self.entries += 1
            self.where[ev.entry] = ev
        self.history.setdefault(ev.item, []).append(ev)
        return answer

    def execute(self, ev: Event) -> str:
        """Carry out a change. Refused, it changes nothing."""
        if ev.kind == "buy":
            item = self.items.get(ev.item)
            if item is None:
                item = self.items[ev.item] = Item(ev.item, first=ev.entry)
            item.lots.add(ev.entry, ev.quantity, ev.price)
            self.watch(item, ev.clock)
            return f"entry {ev.entry}"
        if ev.kind == "sell":
            item = self.item(ev.item)
            if item.lots.left() < ev.quantity:
                raise Refused("stock")
            taken = item.lots.take(ev.quantity)
            self.sales[ev.entry] = Sale(item, ev.buyer, ev.price, ev.quantity, taken)
            item.profit += ev.quantity * ev.price - cost(taken)
            who = self.buyers.setdefault(ev.buyer, Buyer())
            who.sales += 1
            who.paid += ev.quantity * ev.price
            self.watch(item, ev.clock)
            return f"entry {ev.entry}, cost {cost(taken)}"
        if ev.kind == "back":
            """Pieces of a sale come back, and the buyer gets the money back."""
            sale = self.sale(ev.sale)
            if sum(n for _, n in sale.taken) < ev.quantity:
                raise Refused("quantity")
            item = sale.item
            worth = item.lots.put_back(sale.taken, ev.quantity)
            item.profit -= ev.quantity * sale.price - worth
            self.buyers[sale.buyer].paid -= ev.quantity * sale.price
            self.watch(item, ev.clock)
            return f"entry {ev.entry}, cost {worth}"
        item = self.item(ev.item)
        if ev.kind == "lose":
            """Pieces are broken or stolen."""
            if item.lots.left() < ev.quantity:
                raise Refused("stock")
            worth = cost(item.lots.take(ev.quantity))
            item.profit -= worth
            self.watch(item, ev.clock)
            return f"entry {ev.entry}, cost {worth}"
        """There should always be so many pieces of an item in stock."""
        item.minimum = ev.quantity
        self.watch(item, ev.clock)
        return "ok"

    def cancel(self, n: int) -> str:
        """The entry n is taken back: the shop is as if it had never been made."""
        ev = self.where.get(n)
        if ev is None:
            raise Refused("entry")
        rest = [e for e in self.history[ev.item] if e is not ev]
        # The other changes to the same item, made again without the entry: all must still be possible.
        scratch = Shop()
        try:
            for e in rest:
                scratch.execute(e)
        except Refused:
            raise Refused("needed") from None
        # The buyers: a sale or a return of this entry is taken back.
        if ev.kind == "sell":
            who = self.buyers[ev.buyer]
            who.sales -= 1
            who.paid -= ev.quantity * ev.price
            del self.sales[n]
        elif ev.kind == "back":
            sale = self.sales[ev.sale]
            self.buyers[sale.buyer].paid += ev.quantity * sale.price
        for e in rest:
            if e.kind == "sell":
                self.sales[e.entry] = scratch.sales[e.entry]
        if rest:
            self.items[ev.item] = scratch.items[ev.item]
            self.history[ev.item] = rest
        else:
            del self.items[ev.item]
            del self.history[ev.item]
        del self.where[n]
        return "ok"
