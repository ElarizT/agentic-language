"""The orders, and what the commands do to them."""
from collections.abc import Callable
from dataclasses import dataclass

from command import Command, Refused, number
from goods import Goods
from money import amount, euros, less
from people import People


@dataclass
class Line:
    item: str
    unit: int               # what a piece costs, as it was when the order was made
    quantity: int           # without the pieces that were dropped
    sent: int = 0
    back: int = 0           # so many of those that were sent have come back

    def kept(self) -> int:
        return self.sent - self.back

    def to_come(self) -> int:
        return self.quantity - self.back


@dataclass
class Order:
    number: int
    customer: str
    rebate: int             # percent, as it was when the order was made
    lines: list[Line]       # one for each item, in the order in which the items were first ordered


class Book:
    def __init__(self) -> None:
        self.goods = Goods()
        self.people = People()
        self.orders: dict[int, Order] = {}      # by their numbers: 1, 2, 3 and so on

    def order(self, n: int) -> Order:
        if n not in self.orders:
            raise Refused("order")
        return self.orders[n]

    def worth(self, o: Order, count: Callable[[Line], int]) -> int:
        """What the pieces cost that count gives for each item of an order. The rebate is rounded once, for all of them
        together: so the deliveries of an order add up to its price."""
        return less(sum(count(line) * line.unit for line in o.lines), o.rebate)

    def got(self, customer: str) -> int:
        """What the pieces cost that a customer has got and kept."""
        return sum(self.worth(o, Line.kept) for o in self.orders.values() if o.customer == customer)

    def will_get(self, customer: str) -> int:
        """The same when everything that is ordered has been sent."""
        return sum(self.worth(o, Line.to_come) for o in self.orders.values() if o.customer == customer)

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
            wanted: dict[str, int] = {}
            for i in range(1, len(c.words), 2):
                wanted[c.words[i]] = wanted.get(c.words[i], 0) + number(c.words[i + 1], 1)
            return self.new(name, wanted)
        elif c.verb == "merge":
            return self.merge(name, c.words[1])
        elif c.verb == "drop":
            return self.drop(number(name, 1))
        else:
            return self.move(c.verb, c.words)
        return "ok"

    def new(self, customer: str, wanted: dict[str, int]) -> str:
        who = self.people.get(customer)
        lines = [Line(item, self.goods.price(item, quantity), quantity) for item, quantity in wanted.items()]
        o = Order(len(self.orders) + 1, who.name, who.rebate, lines)
        price = self.worth(o, lambda line: line.quantity)
        if who.limit is not None and self.will_get(who.name) + price - who.paid > who.limit:
            raise Refused("limit")
        self.orders[o.number] = o
        return f"order {o.number}: {euros(price)}"

    def move(self, verb: str, words: list[str]) -> str:
        """Pieces are sent or come back. Without an item, the order must have only one."""
        n, quantity = number(words[0], 1), number(words[-1], 1)
        o = self.order(n)
        if len(words) == 3:
            name = words[1]
        elif len(o.lines) == 1:
            name = o.lines[0].item
        else:
            raise Refused("item")
        found = [line for line in o.lines if line.item == name]
        if not found:
            raise Refused("item")
        line = found[0]
        before = self.worth(o, Line.kept)
        if verb == "send":
            if quantity > line.quantity - line.sent:
                raise Refused("quantity")
            line.sent += quantity
            return f"{quantity} sent for {euros(self.worth(o, Line.kept) - before)}"
        if quantity > line.kept():
            raise Refused("quantity")
        line.back += quantity
        return f"{quantity} back for {euros(before - self.worth(o, Line.kept))}"

    def merge(self, a: str, b: str) -> str:
        """B becomes another name of A: what B has ordered and paid is A's now."""
        keep = self.people.get(a)
        gone = self.people.canon(b)
        if gone == keep.name:
            raise Refused("same")
        old = self.people.all.pop(gone, None)
        if old is not None:
            keep.paid += old.paid
        for o in self.orders.values():
            if o.customer == gone:
                o.customer = keep.name
        for other, target in self.people.other.items():
            if target == gone:
                self.people.other[other] = keep.name
        self.people.other[gone] = keep.name
        return "ok"

    def drop(self, n: int) -> str:
        """What hasn't been sent yet is not wanted any more."""
        o = self.order(n)
        rest = sum(line.quantity - line.sent for line in o.lines)
        if rest == 0:
            raise Refused("sent")
        for line in o.lines:
            line.quantity = line.sent
        return f"{rest} dropped"
