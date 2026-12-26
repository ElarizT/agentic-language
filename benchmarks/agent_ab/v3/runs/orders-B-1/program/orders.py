"""The orders, and what the commands do to them."""
from dataclasses import dataclass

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
    lines: list[Line]       # one for each item, in the order in which the items were ordered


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
        """The line of an order for an item; without an item, the only line of an order that has only one."""
        if item is None:
            if len(o.lines) != 1:
                raise Refused("item")
            return o.lines[0]
        for line in o.lines:
            if line.item == item:
                return line
        raise Refused("item")

    def worth(self, o: Order, pieces: list[int]) -> int:
        """What so many pieces of each line of an order cost. The rebate is rounded once, for all of them together: so
        the deliveries of an order add up to its price."""
        return less(sum(n * line.price for n, line in zip(pieces, o.lines)), o.rebate)

    def got_of(self, o: Order) -> int:
        """What the pieces of an order cost that the customer has got and kept."""
        return self.worth(o, [line.kept() for line in o.lines])

    def will_of(self, o: Order) -> int:
        """The same when everything that is ordered has been sent."""
        return self.worth(o, [line.quantity - line.back for line in o.lines])

    def got(self, customer: str) -> int:
        return sum(self.got_of(o) for o in self.orders.values() if self.people.canon(o.customer) == self.people.canon(customer))

    def will_get(self, customer: str) -> int:
        return sum(self.will_of(o) for o in self.orders.values() if self.people.canon(o.customer) == self.people.canon(customer))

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
            pairs = [(c.words[i], number(c.words[i + 1], 1)) for i in range(1, len(c.words), 2)]
            return self.new(name, pairs)
        elif c.verb == "drop":
            return self.drop(number(name, 1))
        else:
            n = number(name, 1)
            item, text = (c.words[1], c.words[2]) if len(c.words) == 3 else (None, c.words[1])
            quantity = number(text, 1)
            return self.send(n, item, quantity) if c.verb == "send" else self.back(n, item, quantity)
        return "ok"

    def new(self, customer: str, pairs: list[tuple[str, int]]) -> str:
        totals: dict[str, int] = {}
        for item, quantity in pairs:        # an item that stands more than once counts with all its pieces, where it stands first
            totals[item] = totals.get(item, 0) + quantity
        name = self.people.canon(customer)
        o = Order(len(self.orders) + 1, name, self.people.get(name).rebate, [])
        for item, quantity in totals.items():
            o.lines.append(Line(item, self.goods.price(item, quantity), quantity))
        price = self.worth(o, [line.quantity for line in o.lines])
        who = self.people.get(name)
        if who.limit is not None and self.will_get(name) + price - who.paid > who.limit:
            raise Refused("limit")
        self.orders[o.number] = o
        return f"order {o.number}: {euros(price)}"

    def send(self, n: int, item: str | None, quantity: int) -> str:
        o = self.order(n)
        line = self.line(o, item)
        if quantity > line.quantity - line.sent:
            raise Refused("quantity")
        before = self.got_of(o)
        line.sent += quantity
        return f"{quantity} sent for {euros(self.got_of(o) - before)}"

    def back(self, n: int, item: str | None, quantity: int) -> str:
        """Pieces come back, and the customer doesn't have to pay for them."""
        o = self.order(n)
        line = self.line(o, item)
        if quantity > line.kept():
            raise Refused("quantity")
        before = self.got_of(o)
        line.back += quantity
        return f"{quantity} back for {euros(before - self.got_of(o))}"

    def drop(self, n: int) -> str:
        """What hasn't been sent yet is not wanted any more."""
        o = self.order(n)
        rest = sum(line.quantity - line.sent for line in o.lines)
        if rest == 0:
            raise Refused("sent")
        for line in o.lines:
            line.quantity = line.sent
        return f"{rest} dropped"
