"""The items and the sales, and what the commands do to them."""
from dataclasses import dataclass, field

from command import Command, Refused, number
from lots import Lots, Taken, cost


@dataclass(frozen=True)
class Op:
    """One change of an item as it was made. Replaying the ops of an item gives its state."""
    verb: str           # buy, sell, back, lose or min
    entry: int          # the number of the entry; 0 for min
    clock: int          # the order of all changes
    quantity: int = 0
    price: int = 0      # buy: cost of one piece; sell: price of one piece; min: the minimum
    buyer: str = ""     # sell
    sale: int = 0       # back: the number of the sale


@dataclass
class Item:
    name: str
    lots: Lots = field(default_factory=Lots)
    minimum: int = 0
    profit: int = 0
    ops: list[Op] = field(default_factory=list)     # the changes that stand, the oldest first
    since: int | None = None                        # clock of the fall below the minimum, if it is below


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
        self.items: dict[str, Item] = {}        # by name; the order of the first buy is the order of the first op
        self.sales: dict[int, Sale] = {}        # by the number of the entry
        self.buyers: dict[str, Buyer] = {}
        self.owner: dict[int, str] = {}         # the item of each entry that stands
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

    def entry(self) -> int:
        """The number of a new entry: 1, 2, 3 and so on."""
        self.entries += 1
        return self.entries

    def tick(self) -> int:
        self.clock += 1
        return self.clock

    def short_items(self) -> list[Item]:
        """The items below their minimum, in the order in which they fell below it."""
        return sorted((i for i in self.items.values() if i.since is not None), key=lambda i: i.since or 0)

    def watch(self, item: Item, clock: int) -> None:
        """The stock or the minimum of an item has changed: is it short now?"""
        if item.lots.left() >= item.minimum:
            item.since = None
        elif item.since is None:
            item.since = clock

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
        n = self.entry()
        if name not in self.items:
            self.items[name] = Item(name)
        item = self.items[name]
        clock = self.tick()
        item.lots.add(n, quantity, each)
        item.ops.append(Op("buy", n, clock, quantity, each))
        self.owner[n] = name
        self.watch(item, clock)
        return f"entry {n}"

    def sell(self, name: str, quantity: int, price: int, buyer: str) -> str:
        item = self.item(name)
        if item.lots.left() < quantity:
            raise Refused("stock")
        n = self.entry()
        clock = self.tick()
        taken = item.lots.take(quantity)
        self.sales[n] = Sale(item, buyer, price, quantity, taken)
        item.profit += quantity * price - cost(taken)
        who = self.buyers.setdefault(buyer, Buyer())
        who.sales += 1
        who.paid += quantity * price
        item.ops.append(Op("sell", n, clock, quantity, price, buyer))
        self.owner[n] = name
        self.watch(item, clock)
        return f"entry {n}, cost {cost(taken)}"

    def back(self, number: int, quantity: int) -> str:
        """Pieces of a sale come back, and the buyer gets the money back."""
        sale = self.sale(number)
        if sum(n for _, n in sale.taken) < quantity:
            raise Refused("quantity")
        n = self.entry()
        clock = self.tick()
        worth = sale.item.lots.put_back(sale.taken, quantity)
        sale.item.profit -= quantity * sale.price - worth
        self.buyers[sale.buyer].paid -= quantity * sale.price
        sale.item.ops.append(Op("back", n, clock, quantity, sale.price, sale.buyer, number))
        self.owner[n] = sale.item.name
        self.watch(sale.item, clock)
        return f"entry {n}, cost {worth}"

    def lose(self, name: str, quantity: int) -> str:
        """Pieces are broken or stolen."""
        item = self.item(name)
        if item.lots.left() < quantity:
            raise Refused("stock")
        n = self.entry()
        clock = self.tick()
        worth = cost(item.lots.take(quantity))
        item.profit -= worth
        item.ops.append(Op("lose", n, clock, quantity))
        self.owner[n] = name
        self.watch(item, clock)
        return f"entry {n}, cost {worth}"

    def keep(self, name: str, minimum: int) -> str:
        """There should always be so many pieces of an item in stock."""
        item = self.item(name)
        clock = self.tick()
        item.minimum = minimum
        item.ops.append(Op("min", 0, clock, price=minimum))
        self.watch(item, clock)
        return "ok"

    def replay(self, name: str, ops: list[Op]) -> tuple[Item, dict[int, Sale]]:
        """The item and its sales after these ops, from the start. Refused if one of them would not be possible."""
        item = Item(name)
        sales: dict[int, Sale] = {}
        for op in ops:
            if op.verb != "buy" and not item.ops:
                raise Refused("needed")
            if op.verb == "buy":
                item.lots.add(op.entry, op.quantity, op.price)
            elif op.verb == "sell":
                if item.lots.left() < op.quantity:
                    raise Refused("needed")
                taken = item.lots.take(op.quantity)
                sales[op.entry] = Sale(item, op.buyer, op.price, op.quantity, taken)
                item.profit += op.quantity * op.price - cost(taken)
            elif op.verb == "back":
                sale = sales.get(op.sale)
                if sale is None or sum(n for _, n in sale.taken) < op.quantity:
                    raise Refused("needed")
                worth = item.lots.put_back(sale.taken, op.quantity)
                item.profit -= op.quantity * sale.price - worth
            elif op.verb == "lose":
                if item.lots.left() < op.quantity:
                    raise Refused("needed")
                item.profit -= cost(item.lots.take(op.quantity))
            else:
                item.minimum = op.price
            item.ops.append(op)
            self.watch(item, op.clock)
        return item, sales

    def cancel(self, n: int) -> str:
        """The entry n never happened. Refused if a later change would not have been possible without it."""
        if n not in self.owner:
            raise Refused("entry")
        name = self.owner[n]
        item = self.items[name]
        gone = next(op for op in item.ops if op.entry == n)
        ops = [op for op in item.ops if op.entry != n]
        try:
            new, sales = self.replay(name, ops)
        except Refused:
            raise Refused("needed")
        # the buyer
        if gone.verb == "sell":
            who = self.buyers[gone.buyer]
            who.sales -= 1
            who.paid -= gone.quantity * gone.price
        elif gone.verb == "back":
            sale = self.sales[gone.sale]
            self.buyers[sale.buyer].paid += gone.quantity * sale.price
        # the item and its sales
        for op in item.ops:
            if op.verb == "sell":
                self.sales.pop(op.entry, None)
        self.sales.update(sales)
        if new.ops:
            self.items[name] = new
        else:
            del self.items[name]
        del self.owner[n]
        return "ok"
