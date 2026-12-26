"""The orders, and what the commands do to them."""
from dataclasses import dataclass

from command import Command, Refused, number
from goods import Goods
from money import amount, euros, less
from people import People


@dataclass
class Line:
    item: str
    price: int              # what a piece costs: the price of the item when the order was made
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
    lines: list[Line]       # the items, in the order in which they were first ordered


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
        """What so many pieces of each line of an order cost. The rebate is rounded once, for all of them together: so
        the deliveries of an order add up to its price."""
        return less(sum(k * line.price for k, line in zip(pieces, o.lines)), o.rebate)

    def kept_worth(self, o: Order) -> int:
        return self.worth(o, [line.kept() for line in o.lines])

    def will_worth(self, o: Order) -> int:
        """What an order is worth when everything that is ordered has been sent."""
        return self.worth(o, [line.quantity - line.back for line in o.lines])

    def mine(self, customer: str) -> list[Order]:
        """The orders of a customer, whatever name they were made under."""
        who = self.people.canon(customer)
        return [o for o in self.orders.values() if self.people.canon(o.customer) == who]

    def got(self, customer: str) -> int:
        """What the pieces cost that a customer has got and kept."""
        return sum(self.kept_worth(o) for o in self.mine(customer))

    def will_get(self, customer: str) -> int:
        """The same when everything that is ordered has been sent."""
        return sum(self.will_worth(o) for o in self.mine(customer))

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
        wanted = [(pairs[i], number(pairs[i + 1], 1)) for i in range(0, len(pairs), 2)]
        quantities: dict[str, int] = {}         # an item that stands more than once counts with all its pieces
        for item, quantity in wanted:
            quantities[item] = quantities.get(item, 0) + quantity
        lines = [Line(item, self.goods.price(item, quantity), quantity) for item, quantity in quantities.items()]
        who = self.people.get(customer)
        o = Order(len(self.orders) + 1, who.name, who.rebate, lines)
        price = self.worth(o, [line.quantity for line in lines])
        if who.limit is not None and self.will_get(customer) + price - who.paid > who.limit:
            raise Refused("limit")
        self.orders[o.number] = o
        return f"order {o.number}: {euros(price)}"

    def find(self, n: int, item: str | None) -> tuple[Order, Line]:
        """The line that is meant: the only one if no item is named."""
        o = self.order(n)
        for line in o.lines:
            if (item is None and len(o.lines) == 1) or line.item == item:
                return o, line
        raise Refused("item")

    def send(self, n: int, item: str | None, quantity: int) -> str:
        o, line = self.find(n, item)
        if quantity > line.quantity - line.sent:
            raise Refused("quantity")
        before = self.kept_worth(o)
        line.sent += quantity
        return f"{quantity} sent for {euros(self.kept_worth(o) - before)}"

    def back(self, n: int, item: str | None, quantity: int) -> str:
        """Pieces come back, and the customer doesn't have to pay for them."""
        o, line = self.find(n, item)
        if quantity > line.kept():
            raise Refused("quantity")
        before = self.kept_worth(o)
        line.back += quantity
        return f"{quantity} back for {euros(before - self.kept_worth(o))}"

    def drop(self, n: int) -> str:
        """What hasn't been sent yet is not wanted any more."""
        o = self.order(n)
        rest = sum(line.quantity - line.sent for line in o.lines)
        if rest == 0:
            raise Refused("sent")
        for line in o.lines:
            line.quantity = line.sent
        return f"{rest} dropped"
