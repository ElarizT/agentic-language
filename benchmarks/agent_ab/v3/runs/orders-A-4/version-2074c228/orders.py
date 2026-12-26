"""The orders, and what the commands do to them."""
from dataclasses import dataclass, field

from command import Command, Refused, number
from goods import Goods
from money import amount, euros, less
from people import People


@dataclass
class Line:
    """One item of an order, with the price per piece that the order was made with."""
    item: str
    price: int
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
    lines: list[Line] = field(default_factory=list)     # in the order in which the items were ordered


class Book:
    def __init__(self) -> None:
        self.goods = Goods()
        self.people = People()
        self.orders: dict[int, Order] = {}      # by their numbers: 1, 2, 3 and so on

    def order(self, n: int) -> Order:
        if n not in self.orders:
            raise Refused("order")
        return self.orders[n]

    def worth(self, o: Order, pieces: list[int]) -> int:
        """What so many pieces of each item of an order cost, one number for each item. The rebate is rounded once,
        for all of them together: so the deliveries of an order add up to its price."""
        return less(sum(p * line.price for p, line in zip(pieces, o.lines)), o.rebate)

    def got(self, customer: str) -> int:
        """What the pieces cost that a customer has got and kept."""
        return sum(self.worth(o, [l.kept() for l in o.lines]) for o in self.orders.values() if o.customer == customer)

    def will_get(self, customer: str) -> int:
        """The same when everything that is ordered has been sent."""
        return sum(self.worth(o, [l.quantity - l.back for l in o.lines])
                   for o in self.orders.values() if o.customer == customer)

    def line(self, o: Order, item: str | None) -> Line:
        """The item of an order that is named; without a name, the only item of an order that has only one."""
        if item is None:
            if len(o.lines) == 1:
                return o.lines[0]
            raise Refused("item")
        for line in o.lines:
            if line.item == item:
                return line
        raise Refused("item")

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
        elif c.verb == "order":
            return self.new(name, c.words[1:])
        elif c.verb == "merge":
            return self.merge(name, c.words[1])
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

    def new(self, customer: str, words: list[str]) -> str:
        """An order: `words` are the item and the quantity, as many pairs as there are items."""
        quantities: dict[str, int] = {}
        for i in range(0, len(words), 2):
            item = words[i]
            quantities[item] = quantities.get(item, 0) + number(words[i + 1], 1)
        lines = [Line(item, self.goods.price(item, q), q) for item, q in quantities.items()]
        who = self.people.get(customer)
        o = Order(len(self.orders) + 1, who.name, who.rebate, lines)
        price = self.worth(o, [l.quantity for l in lines])
        if who.limit is not None and self.will_get(who.name) + price - who.paid > who.limit:
            raise Refused("limit")
        self.orders[o.number] = o
        return f"order {o.number}: {euros(price)}"

    def merge(self, a: str, b: str) -> str:
        """`b` becomes another name of the customer `a`."""
        keep, gone = self.people.get(a).name, self.people.get(b).name
        if keep == gone:
            raise Refused("same")
        self.people.join(keep, gone)
        for o in self.orders.values():
            if o.customer == gone:
                o.customer = keep
        return "ok"

    def send(self, n: int, item: str | None, quantity: int) -> str:
        o = self.order(n)
        line = self.line(o, item)
        if quantity > line.quantity - line.sent:
            raise Refused("quantity")
        before = self.worth(o, [l.kept() for l in o.lines])
        line.sent += quantity
        return f"{quantity} sent for {euros(self.worth(o, [l.kept() for l in o.lines]) - before)}"

    def back(self, n: int, item: str | None, quantity: int) -> str:
        """Pieces come back, and the customer doesn't have to pay for them."""
        o = self.order(n)
        line = self.line(o, item)
        if quantity > line.kept():
            raise Refused("quantity")
        before = self.worth(o, [l.kept() for l in o.lines])
        line.back += quantity
        return f"{quantity} back for {euros(before - self.worth(o, [l.kept() for l in o.lines]))}"

    def drop(self, n: int) -> str:
        """What hasn't been sent yet is not wanted any more."""
        o = self.order(n)
        rest = sum(l.quantity - l.sent for l in o.lines)
        if rest == 0:
            raise Refused("sent")
        for line in o.lines:
            line.quantity = line.sent
        return f"{rest} dropped"
