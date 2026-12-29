"""The orders, and what the commands do to them."""
from dataclasses import dataclass

from command import Command, Refused, number
from goods import Goods
from money import amount, euros, less
from people import People


@dataclass
class Order:
    number: int
    customer: str
    item: str
    quantity: int           # without the pieces that were dropped
    sent: int = 0
    back: int = 0           # so many of those that were sent have come back

    def kept(self) -> int:
        return self.sent - self.back


class Book:
    def __init__(self) -> None:
        self.goods = Goods()
        self.people = People()
        self.orders: dict[int, Order] = {}      # by their numbers: 1, 2, 3 and so on

    def order(self, n: int) -> Order:
        if n not in self.orders:
            raise Refused("order")
        return self.orders[n]

    def worth(self, o: Order, pieces: int) -> int:
        """What so many pieces of an order cost. The rebate is rounded once, for all of them together: so the
        deliveries of an order add up to its price."""
        return less(pieces * self.goods.price(o.item, o.quantity), self.people.get(o.customer).rebate)

    def got(self, customer: str) -> int:
        """What the pieces cost that a customer has got and kept."""
        return sum(self.worth(o, o.kept()) for o in self.orders.values() if o.customer == customer)

    def will_get(self, customer: str) -> int:
        """The same when everything that is ordered has been sent."""
        return sum(self.worth(o, o.quantity - o.back) for o in self.orders.values() if o.customer == customer)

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
            return self.new(name, c.words[1], number(c.words[2], 1))
        elif c.verb == "drop":
            return self.drop(number(name, 1))
        else:
            n, quantity = number(name, 1), number(c.words[1], 1)
            return self.send(n, quantity) if c.verb == "send" else self.back(n, quantity)
        return "ok"

    def new(self, customer: str, item: str, quantity: int) -> str:
        o = Order(len(self.orders) + 1, customer, item, quantity)
        price = self.worth(o, quantity)
        who = self.people.get(customer)
        if who.limit is not None and self.will_get(customer) + price - who.paid > who.limit:
            raise Refused("limit")
        self.orders[o.number] = o
        return f"order {o.number}: {euros(price)}"

    def send(self, n: int, quantity: int) -> str:
        o = self.order(n)
        if quantity > o.quantity - o.sent:
            raise Refused("quantity")
        before = self.worth(o, o.kept())
        o.sent += quantity
        return f"{quantity} sent for {euros(self.worth(o, o.kept()) - before)}"

    def back(self, n: int, quantity: int) -> str:
        """Pieces come back, and the customer doesn't have to pay for them."""
        o = self.order(n)
        if quantity > o.kept():
            raise Refused("quantity")
        before = self.worth(o, o.kept())
        o.back += quantity
        return f"{quantity} back for {euros(before - self.worth(o, o.kept()))}"

    def drop(self, n: int) -> str:
        """What hasn't been sent yet is not wanted any more."""
        o = self.order(n)
        rest = o.quantity - o.sent
        if rest == 0:
            raise Refused("sent")
        o.quantity = o.sent
        return f"{rest} dropped"
