"""The orders, and what the commands do to them."""
from dataclasses import dataclass, field

from command import Command, Refused, number
from goods import Goods
from money import amount, euros, less
from people import People


@dataclass
class Line:
    item: str
    quantity: int           # without the pieces that were dropped
    price: int              # what a piece costs, as it was when the order was made
    sent: int = 0
    back: int = 0           # so many of those that were sent have come back

    def kept(self) -> int:
        return self.sent - self.back


@dataclass
class Order:
    number: int
    customer: str           # a name; the customer is the one that the name belongs to
    rebate: int             # percent, as it was when the order was made
    lines: list[Line] = field(default_factory=list)     # in the order in which the items were ordered

    def value(self, pieces: list[int]) -> int:
        """What so many pieces of each line cost. The rebate is rounded once, for all of them together: so the
        deliveries of an order add up to its price."""
        return less(sum(n * line.price for n, line in zip(pieces, self.lines)), self.rebate)

    def got(self) -> int:
        """What the pieces cost that have been got and kept."""
        return self.value([line.kept() for line in self.lines])

    def will_get(self) -> int:
        """The same when everything that is ordered has been sent."""
        return self.value([line.quantity - line.back for line in self.lines])


class Book:
    def __init__(self) -> None:
        self.goods = Goods()
        self.people = People()
        self.orders: dict[int, Order] = {}      # by their numbers: 1, 2, 3 and so on

    def order(self, n: int) -> Order:
        if n not in self.orders:
            raise Refused("order")
        return self.orders[n]

    def mine(self, customer: str) -> list[Order]:
        name = self.people.name(customer)
        return [o for o in self.orders.values() if self.people.name(o.customer) == name]

    def got(self, customer: str) -> int:
        return sum(o.got() for o in self.mine(customer))

    def will_get(self, customer: str) -> int:
        return sum(o.will_get() for o in self.mine(customer))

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
            if not self.people.merge(name, c.words[1]):
                raise Refused("same")
        elif c.verb == "order":
            return self.new(name, self.wanted(c.words[1:]))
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

    def wanted(self, words: list[str]) -> dict[str, int]:
        """The pieces of each item, in the order in which the items stand first; an item that stands more than once counts with all its pieces."""
        quantities: dict[str, int] = {}
        for item, text in zip(words[0::2], words[1::2]):
            quantities[item] = quantities.get(item, 0) + number(text, 1)
        return quantities

    def new(self, customer: str, wanted: dict[str, int]) -> str:
        who = self.people.get(customer)
        o = Order(len(self.orders) + 1, who.name, who.rebate)
        o.lines = [Line(item, quantity, self.goods.price(item, quantity)) for item, quantity in wanted.items()]
        price = o.value([line.quantity for line in o.lines])
        if who.limit is not None and self.will_get(customer) + price - who.paid > who.limit:
            raise Refused("limit")
        self.orders[o.number] = o
        return f"order {o.number}: {euros(price)}"

    def line(self, o: Order, item: str | None) -> Line:
        """The line of an item in an order. Without an item, the order must have only one."""
        if item is None:
            if len(o.lines) != 1:
                raise Refused("item")
            return o.lines[0]
        for line in o.lines:
            if line.item == item:
                return line
        raise Refused("item")

    def send(self, n: int, item: str | None, quantity: int) -> str:
        o = self.order(n)
        line = self.line(o, item)
        if quantity > line.quantity - line.sent:
            raise Refused("quantity")
        before = o.got()
        line.sent += quantity
        return f"{quantity} sent for {euros(o.got() - before)}"

    def back(self, n: int, item: str | None, quantity: int) -> str:
        """Pieces come back, and the customer doesn't have to pay for them."""
        o = self.order(n)
        line = self.line(o, item)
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
