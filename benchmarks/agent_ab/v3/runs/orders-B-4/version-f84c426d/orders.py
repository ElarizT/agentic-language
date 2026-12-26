"""The orders, and what the commands do to them."""
from collections.abc import Callable
from dataclasses import dataclass

from command import Command, Refused, number
from goods import Goods
from money import amount, euros, less
from people import People


@dataclass
class Line:
    """One item of an order."""
    item: str
    price: int              # what a piece costs, as it was when the order was made
    quantity: int           # without the pieces that were dropped
    sent: int = 0
    back: int = 0           # so many of those that were sent have come back

    def kept(self) -> int:
        return self.sent - self.back


@dataclass
class Order:
    number: int
    customer: str
    rebate: int             # percent, as it was when the order was made
    lines: list[Line]       # the items, in the order in which they were ordered


def worth(o: Order, count: Callable[[Line], int]) -> int:
    """What so many pieces of each item of an order cost. The rebate is rounded once, for all of them together: so the
    deliveries of an order add up to its price."""
    return less(sum(count(line) * line.price for line in o.lines), o.rebate)


class Book:
    def __init__(self) -> None:
        self.goods = Goods()
        self.people = People()
        self.orders: dict[int, Order] = {}      # by their numbers: 1, 2, 3 and so on

    def order(self, n: int) -> Order:
        if n not in self.orders:
            raise Refused("order")
        return self.orders[n]

    def got(self, customer: str) -> int:
        """What the pieces cost that a customer has got and kept."""
        return sum(worth(o, Line.kept) for o in self.orders.values() if o.customer == customer)

    def will_get(self, customer: str) -> int:
        """The same when everything that is ordered has been sent."""
        return sum(worth(o, lambda line: line.quantity - line.back) for o in self.orders.values() if o.customer == customer)

    def apply(self, c: Command) -> str:
        """Carry out a command that changes something, and return the answer."""
        name = c.words[0]
        if c.verb == "item":
            self.goods.set_price(name, amount(c.words[1]))
        elif c.verb == "offer":
            quantity, price = number(c.words[1], 2), amount(c.words[2])
            self.goods.item(name).offers[quantity] = price
        elif c.verb == "rebate":
            self.people.get(name).rebate = number(c.words[1], 0, 100)
        elif c.verb == "limit":
            self.people.get(name).limit = amount(c.words[1])
        elif c.verb == "pay":
            self.people.get(name).paid += amount(c.words[1])
        elif c.verb == "merge":
            return self.merge(name, c.words[1])
        elif c.verb == "order":
            pairs = [(c.words[i], number(c.words[i + 1], 1)) for i in range(1, len(c.words), 2)]
            return self.new(name, pairs)
        elif c.verb == "drop":
            return self.drop(number(name, 1))
        else:
            n = number(name, 1)
            item = c.words[1] if len(c.words) == 3 else None
            quantity = number(c.words[-1], 1)
            return self.send(n, item, quantity) if c.verb == "send" else self.back(n, item, quantity)
        return "ok"

    def new(self, customer: str, pairs: list[tuple[str, int]]) -> str:
        counted: dict[str, int] = {}            # an item that stands more than once counts as one, where it stands first
        for item, quantity in pairs:
            counted[item] = counted.get(item, 0) + quantity
        who = self.people.get(customer)
        lines = [Line(item, self.goods.price(item, quantity), quantity) for item, quantity in counted.items()]
        o = Order(len(self.orders) + 1, who.name, who.rebate, lines)
        price = worth(o, lambda line: line.quantity)
        if who.limit is not None and self.will_get(who.name) + price - who.paid > who.limit:
            raise Refused("limit")
        self.orders[o.number] = o
        return f"order {o.number}: {euros(price)}"

    def line(self, o: Order, item: str | None) -> Line:
        """The item of an order that is named. An order with one item needs no name."""
        if item is None:
            if len(o.lines) == 1:
                return o.lines[0]
            raise Refused("item")
        for line in o.lines:
            if line.item == item:
                return line
        raise Refused("item")

    def send(self, n: int, item: str | None, quantity: int) -> str:
        o = self.order(n)
        line = self.line(o, item)
        if quantity > line.quantity - line.sent:
            raise Refused("quantity")
        before = worth(o, Line.kept)
        line.sent += quantity
        return f"{quantity} sent for {euros(worth(o, Line.kept) - before)}"

    def back(self, n: int, item: str | None, quantity: int) -> str:
        """Pieces come back, and the customer doesn't have to pay for them."""
        o = self.order(n)
        line = self.line(o, item)
        if quantity > line.kept():
            raise Refused("quantity")
        before = worth(o, Line.kept)
        line.back += quantity
        return f"{quantity} back for {euros(before - worth(o, Line.kept))}"

    def drop(self, n: int) -> str:
        """What hasn't been sent yet is not wanted any more."""
        o = self.order(n)
        rest = sum(line.quantity - line.sent for line in o.lines)
        if rest == 0:
            raise Refused("sent")
        for line in o.lines:
            line.quantity = line.sent
        return f"{rest} dropped"

    def merge(self, a: str, b: str) -> str:
        """B is another name of A: what B has ordered and paid is A's now. A keeps its own rebate and limit."""
        keep, gone = self.people.get(a), self.people.get(b)
        if keep.name == gone.name:
            raise Refused("same")
        for o in self.orders.values():
            if o.customer == gone.name:
                o.customer = keep.name
        keep.paid += gone.paid
        del self.people.all[gone.name]
        self.people.merged = {old: (keep.name if new == gone.name else new) for old, new in self.people.merged.items()}
        self.people.merged[gone.name] = keep.name
        return "ok"
