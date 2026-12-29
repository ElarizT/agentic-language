"""The orders, and what the commands do to them."""
from collections.abc import Callable
from dataclasses import dataclass

from command import Command, Refused, number
from goods import Goods
from money import amount, euros, less
from people import People


@dataclass
class Line:
    """So many pieces of one item of an order, each at the price it had when the order was made."""
    item: str
    price: int              # cents
    quantity: int           # without the pieces that were dropped
    sent: int = 0
    back: int = 0           # so many of those that were sent have come back

    def kept(self) -> int:
        return self.sent - self.back

    def will(self) -> int:
        return self.quantity - self.back


@dataclass
class Order:
    number: int
    customer: str
    rebate: int                 # percent, as it was when the order was made
    lines: dict[str, Line]      # by item, in the order in which the items were first ordered

    def worth(self, count: Callable[[Line], int]) -> int:
        """What so many pieces of each item cost. The rebate is rounded once, for all of them together: so the
        deliveries of an order add up to its price."""
        return less(sum(count(x) * x.price for x in self.lines.values()), self.rebate)

    def line(self, item: str | None) -> Line:
        """The line of an item. Without an item, the order must have only one."""
        if item is None and len(self.lines) == 1:
            return next(iter(self.lines.values()))
        if item is None or item not in self.lines:
            raise Refused("item")
        return self.lines[item]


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
        customer = self.people.name(customer)
        return sum(o.worth(Line.kept) for o in self.orders.values() if o.customer == customer)

    def will_get(self, customer: str) -> int:
        """The same when everything that is ordered has been sent."""
        customer = self.people.name(customer)
        return sum(o.worth(Line.will) for o in self.orders.values() if o.customer == customer)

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
            return self.new(name, [(c.words[i], number(c.words[i + 1], 1)) for i in range(1, len(c.words), 2)])
        elif c.verb == "drop":
            return self.drop(number(name, 1))
        else:
            n = number(name, 1)
            if len(c.words) == 2:
                item, quantity = None, number(c.words[1], 1)
            else:
                item, quantity = c.words[1], number(c.words[2], 1)
            return self.send(n, item, quantity) if c.verb == "send" else self.back(n, item, quantity)
        return "ok"

    def new(self, customer: str, pairs: list[tuple[str, int]]) -> str:
        customer = self.people.name(customer)
        who = self.people.get(customer)
        quantities: dict[str, int] = {}             # an item that stands more than once counts as one, where it first stands
        for item, quantity in pairs:
            quantities[item] = quantities.get(item, 0) + quantity
        lines = {item: Line(item, self.goods.price(item, quantity), quantity) for item, quantity in quantities.items()}
        o = Order(len(self.orders) + 1, customer, who.rebate, lines)
        price = o.worth(lambda x: x.quantity)
        if who.limit is not None and self.will_get(customer) + price - who.paid > who.limit:
            raise Refused("limit")
        self.orders[o.number] = o
        return f"order {o.number}: {euros(price)}"

    def send(self, n: int, item: str | None, quantity: int) -> str:
        o = self.order(n)
        line = o.line(item)
        if quantity > line.quantity - line.sent:
            raise Refused("quantity")
        before = o.worth(Line.kept)
        line.sent += quantity
        return f"{quantity} sent for {euros(o.worth(Line.kept) - before)}"

    def back(self, n: int, item: str | None, quantity: int) -> str:
        """Pieces come back, and the customer doesn't have to pay for them."""
        o = self.order(n)
        line = o.line(item)
        if quantity > line.kept():
            raise Refused("quantity")
        before = o.worth(Line.kept)
        line.back += quantity
        return f"{quantity} back for {euros(before - o.worth(Line.kept))}"

    def drop(self, n: int) -> str:
        """What hasn't been sent yet is not wanted any more."""
        o = self.order(n)
        rest = sum(x.quantity - x.sent for x in o.lines.values())
        if rest == 0:
            raise Refused("sent")
        for x in o.lines.values():
            x.quantity = x.sent
        return f"{rest} dropped"

    def merge(self, a: str, b: str) -> str:
        """B becomes another name of A: its orders and payments are A's, and A keeps its own rebate and limit."""
        keep, gone = self.people.name(a), self.people.name(b)
        if keep == gone:
            raise Refused("same")
        mine, theirs = self.people.get(keep), self.people.get(gone)
        mine.paid += theirs.paid
        del self.people.all[gone]
        for other, target in self.people.alias.items():
            if target == gone:
                self.people.alias[other] = keep
        self.people.alias[gone] = keep
        for o in self.orders.values():
            if o.customer == gone:
                o.customer = keep
        return "ok"
