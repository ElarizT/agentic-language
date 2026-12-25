"""The orders, and what the commands do to them."""
from dataclasses import dataclass

from command import Command, Refused, number
from goods import Goods
from money import amount, euros, less
from people import People


@dataclass
class Line:
    """One item of an order. Its price is the one it had when the order was made."""
    item: str
    price: int              # what a piece costs
    quantity: int           # without the pieces that were dropped
    sent: int = 0
    back: int = 0           # so many of those that were sent have come back

    def kept(self) -> int:
        return self.sent - self.back

    def will(self) -> int:
        return self.quantity - self.back


@dataclass
class Order:
    number: int
    customer: str
    rebate: int             # percent, as it was when the order was made
    lines: list[Line]       # in the order in which the items were ordered


def kept_pieces(o: Order) -> list[int]:
    return [line.kept() for line in o.lines]


def will_pieces(o: Order) -> list[int]:
    return [line.will() for line in o.lines]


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
        """The line of an order for an item. Without an item, the order must have only one."""
        if item is None:
            if len(o.lines) != 1:
                raise Refused("item")
            return o.lines[0]
        for line in o.lines:
            if line.item == item:
                return line
        raise Refused("item")

    def worth(self, o: Order, pieces: list[int]) -> int:
        """What so many pieces of each line of an order cost. The rebate is rounded once, for all of them together:
        so the deliveries of an order add up to its price."""
        return less(sum(line.price * p for line, p in zip(o.lines, pieces)), o.rebate)

    def got(self, customer: str) -> int:
        """What the pieces cost that a customer has got and kept."""
        return sum(self.worth(o, kept_pieces(o)) for o in self.orders.values() if o.customer == customer)

    def will_get(self, customer: str) -> int:
        """The same when everything that is ordered has been sent."""
        return sum(self.worth(o, will_pieces(o)) for o in self.orders.values() if o.customer == customer)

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
            words = c.words[1:]
            items = [(words[i], number(words[i + 1], 1)) for i in range(0, len(words), 2)]
            return self.new(name, items)
        elif c.verb == "drop":
            return self.drop(number(name, 1))
        else:
            n = number(name, 1)
            item: str | None = None
            text = c.words[1]
            if len(c.words) == 3:
                item, text = c.words[1], c.words[2]
            quantity = number(text, 1)
            if c.verb == "send":
                return self.send(n, item, quantity)
            return self.back(n, item, quantity)
        return "ok"

    def new(self, customer: str, items: list[tuple[str, int]]) -> str:
        """An order. An item that is there more than once counts as one, with all its pieces, where it stands first."""
        quantities: dict[str, int] = {}
        for item, quantity in items:
            quantities[item] = quantities.get(item, 0) + quantity
        who = self.people.get(customer)
        o = Order(len(self.orders) + 1, who.name, who.rebate,
                  [Line(item, self.goods.price(item, q), q) for item, q in quantities.items()])
        price = self.worth(o, [line.quantity for line in o.lines])
        if who.limit is not None and self.will_get(who.name) + price - who.paid > who.limit:
            raise Refused("limit")
        self.orders[o.number] = o
        return f"order {o.number}: {euros(price)}"

    def send(self, n: int, item: str | None, quantity: int) -> str:
        o = self.order(n)
        line = self.line(o, item)
        if quantity > line.quantity - line.sent:
            raise Refused("quantity")
        before = self.worth(o, kept_pieces(o))
        line.sent += quantity
        return f"{quantity} sent for {euros(self.worth(o, kept_pieces(o)) - before)}"

    def back(self, n: int, item: str | None, quantity: int) -> str:
        """Pieces come back, and the customer doesn't have to pay for them."""
        o = self.order(n)
        line = self.line(o, item)
        if quantity > line.kept():
            raise Refused("quantity")
        before = self.worth(o, kept_pieces(o))
        line.back += quantity
        return f"{quantity} back for {euros(before - self.worth(o, kept_pieces(o)))}"

    def drop(self, n: int) -> str:
        """What hasn't been sent yet is not wanted any more."""
        o = self.order(n)
        rest = sum(line.quantity - line.sent for line in o.lines)
        if rest == 0:
            raise Refused("sent")
        for line in o.lines:
            line.quantity = line.sent
        return f"{rest} dropped"

    def merge(self, a: str, b: str) -> str:
        """B is only another name of A from now on: its orders, its payments and its name go to A."""
        keep, gone = self.people.get(a), self.people.get(b)
        if keep is gone:
            raise Refused("same")
        keep.paid += gone.paid
        for o in self.orders.values():
            if o.customer == gone.name:
                o.customer = keep.name
        self.people.absorb(keep.name, gone.name)
        return "ok"
