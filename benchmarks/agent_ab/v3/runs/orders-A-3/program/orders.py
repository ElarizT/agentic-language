"""The orders, and what the commands do to them."""
from dataclasses import dataclass, field

from command import Command, Refused, number
from goods import Goods
from money import amount, euros, less
from people import People


@dataclass
class Line:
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
    lines: list[Line] = field(default_factory=list)     # one for each item, in the order in which they were ordered


class Book:
    def __init__(self) -> None:
        self.goods = Goods()
        self.people = People()
        self.orders: dict[int, Order] = {}      # by their numbers: 1, 2, 3 and so on

    def order(self, n: int) -> Order:
        if n not in self.orders:
            raise Refused("order")
        return self.orders[n]

    def line(self, o: Order, item: str | None) -> Line:
        """The line of an order for this item; without an item, the only line of the order."""
        if item is None:
            if len(o.lines) == 1:
                return o.lines[0]
            raise Refused("item")
        for ln in o.lines:
            if ln.item == item:
                return ln
        raise Refused("item")

    def worth(self, o: Order, counts: list[int]) -> int:
        """What so many pieces of each line of an order cost (counts go with the lines). The rebate is rounded once,
        for all of them together: so the deliveries of an order add up to its price."""
        return less(sum(n * ln.price for n, ln in zip(counts, o.lines)), o.rebate)

    def got(self, customer: str) -> int:
        """What the pieces cost that a customer has got and kept."""
        customer = self.people.name(customer)
        return sum(self.worth(o, [ln.kept() for ln in o.lines]) for o in self.orders.values() if o.customer == customer)

    def will_get(self, customer: str) -> int:
        """The same when everything that is ordered has been sent."""
        customer = self.people.name(customer)
        return sum(self.worth(o, [ln.quantity - ln.back for ln in o.lines])
                   for o in self.orders.values() if o.customer == customer)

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
            a, b = self.people.name(name), self.people.name(c.words[1])
            self.people.merge(a, b)
            for o in self.orders.values():
                if o.customer == b:
                    o.customer = a
        elif c.verb == "order":
            pairs = [(c.words[i], number(c.words[i + 1], 1)) for i in range(1, len(c.words), 2)]
            return self.new(name, pairs)
        elif c.verb == "drop":
            return self.drop(number(name, 1))
        else:
            n = number(name, 1)
            if len(c.words) == 2:
                item, quantity = None, number(c.words[1], 1)
            else:
                item, quantity = c.words[1], number(c.words[2], 1)
            o = self.order(n)
            ln = self.line(o, item)
            return self.send(o, ln, quantity) if c.verb == "send" else self.back(o, ln, quantity)
        return "ok"

    def new(self, customer: str, pairs: list[tuple[str, int]]) -> str:
        customer = self.people.name(customer)
        who = self.people.get(customer)
        totals: dict[str, int] = {}             # an item that stands more than once counts once, where it stands first
        for item, quantity in pairs:
            totals[item] = totals.get(item, 0) + quantity
        o = Order(len(self.orders) + 1, customer, who.rebate,
                  [Line(item, self.goods.price(item, q), q) for item, q in totals.items()])
        price = self.worth(o, [ln.quantity for ln in o.lines])
        if who.limit is not None and self.will_get(customer) + price - who.paid > who.limit:
            raise Refused("limit")
        self.orders[o.number] = o
        return f"order {o.number}: {euros(price)}"

    def send(self, o: Order, ln: Line, quantity: int) -> str:
        before = self.worth(o, [x.kept() for x in o.lines])
        if quantity > ln.quantity - ln.sent:
            raise Refused("quantity")
        ln.sent += quantity
        return f"{quantity} sent for {euros(self.worth(o, [x.kept() for x in o.lines]) - before)}"

    def back(self, o: Order, ln: Line, quantity: int) -> str:
        """Pieces come back, and the customer doesn't have to pay for them."""
        if quantity > ln.kept():
            raise Refused("quantity")
        before = self.worth(o, [x.kept() for x in o.lines])
        ln.back += quantity
        return f"{quantity} back for {euros(before - self.worth(o, [x.kept() for x in o.lines]))}"

    def drop(self, n: int) -> str:
        """What hasn't been sent yet is not wanted any more."""
        o = self.order(n)
        rest = sum(ln.quantity - ln.sent for ln in o.lines)
        if rest == 0:
            raise Refused("sent")
        for ln in o.lines:
            ln.quantity = ln.sent
        return f"{rest} dropped"
