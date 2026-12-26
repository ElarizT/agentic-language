"""The orders, and what the commands do to them."""
from dataclasses import dataclass

from command import Command, Refused, number
from goods import Goods
from money import amount, euros, less
from people import People


@dataclass
class Line:
    """One item of an order, with the price that a piece had when the order was made."""
    item: str
    unit: int               # what a piece costs, in cents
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

    def value(self, pieces: list[int]) -> int:
        """What so many pieces of each item cost. The rebate is rounded once, for all of them together: so the
        deliveries of an order add up to its price."""
        return less(sum(p * line.unit for p, line in zip(pieces, self.lines)), self.rebate)

    def got(self) -> int:
        """What the pieces cost that the customer has got and kept."""
        return self.value([line.kept() for line in self.lines])

    def will_get(self) -> int:
        """The same when everything that is ordered has been sent."""
        return self.value([line.quantity - line.back for line in self.lines])

    def line(self, item: str | None) -> Line:
        """The line of an item. Without an item, the order must have only one."""
        if item is None:
            if len(self.lines) == 1:
                return self.lines[0]
            raise Refused("item")
        for line in self.lines:
            if line.item == item:
                return line
        raise Refused("item")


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
        name = self.people.canon(customer)
        return sum(o.got() for o in self.orders.values() if o.customer == name)

    def will_get(self, customer: str) -> int:
        name = self.people.canon(customer)
        return sum(o.will_get() for o in self.orders.values() if o.customer == name)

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
            pairs = c.words[1:]
            items, quantities = pairs[0::2], [number(q, 1) for q in pairs[1::2]]
            return self.new(name, items, quantities)
        elif c.verb == "drop":
            return self.drop(number(name, 1))
        else:
            n = number(name, 1)
            if len(c.words) == 3:
                item, quantity = c.words[1], number(c.words[2], 1)
            else:
                item, quantity = None, number(c.words[1], 1)
            return self.send(n, item, quantity) if c.verb == "send" else self.back(n, item, quantity)
        return "ok"

    def new(self, customer: str, items: list[str], quantities: list[int]) -> str:
        who = self.people.get(customer)
        totals: dict[str, int] = {}             # an item that stands more than once counts with all its pieces
        for item, quantity in zip(items, quantities):
            totals[item] = totals.get(item, 0) + quantity
        lines = [Line(item, self.goods.price(item, quantity), quantity) for item, quantity in totals.items()]
        o = Order(len(self.orders) + 1, who.name, who.rebate, lines)
        price = o.value([line.quantity for line in lines])
        if who.limit is not None and self.will_get(who.name) + price - who.paid > who.limit:
            raise Refused("limit")
        self.orders[o.number] = o
        return f"order {o.number}: {euros(price)}"

    def merge(self, a: str, b: str) -> str:
        """Afterwards `b` is another name of the customer `a`: what it has ordered and paid is theirs."""
        keep = self.people.get(a)
        gone = self.people.get(b)
        if keep.name == gone.name:
            raise Refused("same")
        keep.paid += gone.paid
        for o in self.orders.values():
            if o.customer == gone.name:
                o.customer = keep.name
        self.people.join(gone.name, keep.name)
        return "ok"

    def send(self, n: int, item: str | None, quantity: int) -> str:
        o = self.order(n)
        line = o.line(item)
        if quantity > line.quantity - line.sent:
            raise Refused("quantity")
        before = o.got()
        line.sent += quantity
        return f"{quantity} sent for {euros(o.got() - before)}"

    def back(self, n: int, item: str | None, quantity: int) -> str:
        """Pieces come back, and the customer doesn't have to pay for them."""
        o = self.order(n)
        line = o.line(item)
        if quantity > line.kept():
            raise Refused("quantity")
        before = o.got()
        line.back += quantity
        return f"{quantity} back for {euros(before - o.got())}"

    def drop(self, n: int) -> str:
        """What hasn't been sent yet is not wanted any more."""
        o = self.order(n)
        rest = sum(line.quantity - line.sent for line in o.lines)
        if rest == 0:
            raise Refused("sent")
        for line in o.lines:
            line.quantity = line.sent
        return f"{rest} dropped"
