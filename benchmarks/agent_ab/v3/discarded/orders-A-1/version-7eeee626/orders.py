"""The orders, and what the commands do to them. An order keeps the prices and the rebate it was made with."""
from dataclasses import dataclass, field

from command import Command, Refused, number
from goods import Goods
from money import amount, euros, less
from people import Customer, People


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
    customer: str           # the name that was used; the customer is found through People
    rebate: int             # percent, as it was when the order was made
    lines: list[Line] = field(default_factory=list)   # in the order in which the items were ordered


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
        """The line of an item in an order. Without an item, only an order with one item will do."""
        if item is None:
            if len(o.lines) == 1:
                return o.lines[0]
            raise Refused("item")
        for line in o.lines:
            if line.item == item:
                return line
        raise Refused("item")

    def value(self, o: Order, pieces: list[int]) -> int:
        """What so many pieces of each line of an order cost. The rebate is rounded once, for all of them together:
        so the deliveries of an order add up to its price."""
        return less(sum(n * line.price for n, line in zip(pieces, o.lines)), o.rebate)

    def kept_value(self, o: Order) -> int:
        return self.value(o, [line.kept() for line in o.lines])

    def will_value(self, o: Order) -> int:
        """What the order costs when everything that is ordered has been sent."""
        return self.value(o, [line.quantity - line.back for line in o.lines])

    def mine(self, customer: Customer) -> list[Order]:
        return [o for o in self.orders.values() if self.people.get(o.customer) is customer]

    def got(self, customer: Customer) -> int:
        """What the pieces cost that a customer has got and kept."""
        return sum(self.kept_value(o) for o in self.mine(customer))

    def will_get(self, customer: Customer) -> int:
        """The same when everything that is ordered has been sent."""
        return sum(self.will_value(o) for o in self.mine(customer))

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
            self.people.merge(name, c.words[1])
        elif c.verb == "order":
            return self.new(name, c.words[1:])
        elif c.verb == "drop":
            return self.drop(number(name, 1))
        else:
            n = number(name, 1)
            item = c.words[1] if len(c.words) == 3 else None
            quantity = number(c.words[-1], 1)
            return self.send(n, item, quantity) if c.verb == "send" else self.back(n, item, quantity)
        return "ok"

    def new(self, customer: str, pairs: list[str]) -> str:
        """`pairs` are the items and their quantities, as they were written. An item that is there more than once
        counts as one, with all its pieces, in the place where it stands first."""
        wanted: dict[str, int] = {}
        for item, text in zip(pairs[0::2], pairs[1::2]):
            wanted[item] = wanted.get(item, 0) + number(text, 1)
        quantities = list(wanted.values())
        lines = [Line(item, self.goods.price(item, q), q) for item, q in wanted.items()]
        who = self.people.get(customer)
        o = Order(len(self.orders) + 1, customer, who.rebate, lines)
        price = self.value(o, quantities)
        if who.limit is not None and self.will_get(who) + price - who.paid > who.limit:
            raise Refused("limit")
        self.orders[o.number] = o
        return f"order {o.number}: {euros(price)}"

    def send(self, n: int, item: str | None, quantity: int) -> str:
        o = self.order(n)
        line = self.line(o, item)
        if quantity > line.quantity - line.sent:
            raise Refused("quantity")
        before = self.kept_value(o)
        line.sent += quantity
        return f"{quantity} sent for {euros(self.kept_value(o) - before)}"

    def back(self, n: int, item: str | None, quantity: int) -> str:
        """Pieces come back, and the customer doesn't have to pay for them."""
        o = self.order(n)
        line = self.line(o, item)
        if quantity > line.kept():
            raise Refused("quantity")
        before = self.kept_value(o)
        line.back += quantity
        return f"{quantity} back for {euros(before - self.kept_value(o))}"

    def drop(self, n: int) -> str:
        """What hasn't been sent yet is not wanted any more."""
        o = self.order(n)
        rest = sum(line.quantity - line.sent for line in o.lines)
        if rest == 0:
            raise Refused("sent")
        for line in o.lines:
            line.quantity = line.sent
        return f"{rest} dropped"
