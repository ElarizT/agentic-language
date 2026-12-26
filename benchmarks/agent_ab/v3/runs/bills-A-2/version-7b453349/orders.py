"""The orders, and what the commands do to them."""
from dataclasses import dataclass

from command import Command, Refused, number
from goods import Goods
from money import amount, euros, less
from people import Customer, People


@dataclass
class Line:
    """An item of an order."""
    item: str
    quantity: int           # without the pieces that were dropped
    price: int              # what a piece cost when it was ordered
    sent: int = 0
    back: int = 0           # so many of those that were sent have come back

    def kept(self) -> int:
        return self.sent - self.back


@dataclass
class Order:
    number: int
    customer: Customer
    rebate: int             # that of the customer when it was made
    lines: dict[str, Line]  # by the names of the items, in the order in which they were ordered

    def got(self) -> int:
        """What the pieces cost that the customer has got and kept. The rebate is rounded once for each item,
        so the deliveries of an item add up to its price, and the price of the order is the sum of its items."""
        return sum(less(x.kept() * x.price, self.rebate) for x in self.lines.values())

    def will_get(self) -> int:
        """The same when everything has been sent."""
        return sum(less((x.quantity - x.back) * x.price, self.rebate) for x in self.lines.values())

    def line(self, item: str | None) -> Line:
        """The line of an item, or the only one that there is."""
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

    def got(self, who: Customer) -> int:
        """What the pieces cost that a customer has got and kept."""
        return sum(o.got() for o in self.orders.values() if o.customer is who)

    def will_get(self, who: Customer) -> int:
        """The same when everything that is ordered has been sent."""
        return sum(o.will_get() for o in self.orders.values() if o.customer is who)

    def owes(self, who: Customer) -> int:
        """What a customer owes: what has been got, less what has been paid. Below zero if paid too much."""
        return self.got(who) - who.paid

    def over_limit(self, who: Customer) -> bool:
        """Whether a customer has a limit and owes more than it."""
        return who.limit is not None and self.owes(who) > who.limit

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
            who = self.people.get(name)
            who.paid += amount(c.words[1])
            return f"owes {euros(self.owes(who))}"
        elif c.verb == "merge":
            a, b = self.people.get(name), self.people.get(c.words[1])
            self.people.merge(a, b)
            for o in self.orders.values():
                if o.customer is b:
                    o.customer = a
        elif c.verb == "order":
            wanted: dict[str, int] = {}
            for item, text in zip(c.words[1::2], c.words[2::2]):
                wanted[item] = wanted.get(item, 0) + number(text, 1)
            return self.new(self.people.get(name), wanted)
        elif c.verb == "drop":
            if len(c.words) == 2:
                return self.drop_item(number(name, 1), c.words[1])
            return self.drop(number(name, 1))
        else:
            n, which, quantity = number(name, 1), c.words[1] if len(c.words) == 3 else None, number(c.words[-1], 1)
            return self.send(n, which, quantity) if c.verb == "send" else self.back(n, which, quantity)
        return "ok"

    def new(self, who: Customer, wanted: dict[str, int]) -> str:
        lines = {item: Line(item, n, self.goods.price(item, n)) for item, n in wanted.items()}
        o = Order(len(self.orders) + 1, who, who.rebate, lines)
        if who.limit is not None and self.will_get(who) + o.will_get() - who.paid > who.limit:
            raise Refused("limit")
        self.orders[o.number] = o
        return f"order {o.number}: {euros(o.will_get())}"

    def send(self, n: int, item: str | None, quantity: int) -> str:
        o = self.order(n)
        x, before = o.line(item), o.got()
        if quantity > x.quantity - x.sent:
            raise Refused("quantity")
        x.sent += quantity
        if self.over_limit(o.customer):
            x.sent -= quantity
            raise Refused("limit")
        return f"{quantity} sent for {euros(o.got() - before)}"

    def back(self, n: int, item: str | None, quantity: int) -> str:
        """Pieces come back, and the customer doesn't have to pay for them."""
        o = self.order(n)
        x, before = o.line(item), o.got()
        if quantity > x.kept():
            raise Refused("quantity")
        x.back += quantity
        return f"{quantity} back for {euros(before - o.got())}"

    def drop(self, n: int) -> str:
        """What hasn't been sent yet is not wanted any more."""
        lines = self.order(n).lines.values()
        rest = sum(x.quantity - x.sent for x in lines)
        if rest == 0:
            raise Refused("sent")
        for x in lines:
            x.quantity = x.sent
        return f"{rest} dropped"

    def drop_item(self, n: int, item: str) -> str:
        """What hasn't been sent yet of one item is not wanted any more."""
        o = self.order(n)
        if item not in o.lines:
            raise Refused("item")
        x = o.lines[item]
        rest = x.quantity - x.sent
        if rest == 0:
            raise Refused("sent")
        x.quantity = x.sent
        return f"{rest} dropped"
