"""The orders, and what the commands do to them."""
from collections.abc import Callable
from dataclasses import dataclass

from command import Command, Refused, number
from goods import Goods
from money import amount, euros, less
from people import People


@dataclass
class Line:
    """One item of an order, with the price it had when the order was made."""
    item: str
    price: int              # per piece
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
    lines: dict[str, Line]  # by item, in the order in which the items were ordered

    def worth(self, pieces: Callable[[Line], int]) -> int:
        """What so many pieces of each item cost. The rebate is rounded once, for all of them together: so the
        deliveries of an order add up to its price."""
        return less(sum(pieces(line) * line.price for line in self.lines.values()), self.rebate)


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
        return sum(o.worth(Line.kept) for o in self.orders.values() if o.customer == customer)

    def will_get(self, customer: str) -> int:
        """The same when everything that is ordered has been sent."""
        return sum(o.worth(lambda l: l.quantity - l.back) for o in self.orders.values() if o.customer == customer)

    def apply(self, c: Command) -> str:
        """Carry out a command that changes something, and return the answer."""
        w = c.words
        if c.verb == "item":
            self.goods.set_price(w[0], amount(w[1]))
        elif c.verb == "offer":
            quantity, price = number(w[1], 2), amount(w[2])
            self.goods.item(w[0]).offers[quantity] = price
        elif c.verb == "rebate":
            self.people.get(w[0]).rebate = number(w[1], 0, 100)
        elif c.verb == "limit":
            self.people.get(w[0]).limit = amount(w[1])
        elif c.verb == "pay":
            self.people.get(w[0]).paid += amount(w[1])
        elif c.verb == "merge":
            return self.merge(w[0], w[1])
        elif c.verb == "order":
            return self.new(w[0], [(w[i], number(w[i + 1], 1)) for i in range(1, len(w), 2)])
        elif c.verb == "drop":
            return self.drop(number(w[0], 1))
        else:
            return self.piece(c)
        return "ok"

    def piece(self, c: Command) -> str:
        """`send` or `back`: `N ITEM QTY`, or `N QTY` for an order that has only one item."""
        w = c.words
        n = number(w[0], 1)
        item, quantity = (w[1], number(w[2], 1)) if len(w) == 3 else (None, number(w[1], 1))
        o = self.order(n)
        line = self.line(o, item)
        if c.verb == "send":
            return self.send(o, line, quantity)
        return self.back(o, line, quantity)

    def line(self, o: Order, item: str | None) -> Line:
        if item is None:
            if len(o.lines) != 1:
                raise Refused("item")
            return next(iter(o.lines.values()))
        if item not in o.lines:
            raise Refused("item")
        return o.lines[item]

    def new(self, customer: str, pairs: list[tuple[str, int]]) -> str:
        customer = self.people.name(customer)
        who = self.people.get(customer)
        quantities: dict[str, int] = {}         # an item that stands more than once counts with all its pieces
        for item, quantity in pairs:
            quantities[item] = quantities.get(item, 0) + quantity
        lines = {item: Line(item, self.goods.price(item, quantity), quantity) for item, quantity in quantities.items()}
        o = Order(len(self.orders) + 1, customer, who.rebate, lines)
        price = o.worth(lambda l: l.quantity)
        if who.limit is not None and self.will_get(customer) + price - who.paid > who.limit:
            raise Refused("limit")
        self.orders[o.number] = o
        return f"order {o.number}: {euros(price)}"

    def send(self, o: Order, line: Line, quantity: int) -> str:
        if quantity > line.quantity - line.sent:
            raise Refused("quantity")
        before = o.worth(Line.kept)
        line.sent += quantity
        return f"{quantity} sent for {euros(o.worth(Line.kept) - before)}"

    def back(self, o: Order, line: Line, quantity: int) -> str:
        """Pieces come back, and the customer doesn't have to pay for them."""
        if quantity > line.kept():
            raise Refused("quantity")
        before = o.worth(Line.kept)
        line.back += quantity
        return f"{quantity} back for {euros(before - o.worth(Line.kept))}"

    def drop(self, n: int) -> str:
        """What hasn't been sent yet is not wanted any more."""
        o = self.order(n)
        rest = sum(line.quantity - line.sent for line in o.lines.values())
        if rest == 0:
            raise Refused("sent")
        for line in o.lines.values():
            line.quantity = line.sent
        return f"{rest} dropped"

    def merge(self, a: str, b: str) -> str:
        """`b` becomes another name of the customer `a`, and all that it has ordered and paid is theirs."""
        keep, gone = self.people.name(a), self.people.name(b)
        if keep == gone:
            raise Refused("same")
        self.people.merge(keep, gone)
        for o in self.orders.values():
            if o.customer == gone:
                o.customer = keep
        return "ok"
