"""The orders, and what the commands do to them."""
from dataclasses import dataclass

from command import Command, Refused, number
from goods import Goods
from money import amount, euros, less
from people import People


@dataclass
class Line:
    item: str
    price: int = 0          # what a piece costs, as it was when the order was made
    quantity: int = 0       # without the pieces that were dropped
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

    def line(self, item: str | None) -> Line:
        """The line of an item; without an item, the only line there is."""
        if item is None:
            if len(self.lines) != 1:
                raise Refused("item")
            return self.lines[0]
        for line in self.lines:
            if line.item == item:
                return line
        raise Refused("item")

    def worth(self, counts: list[int]) -> int:
        """What so many pieces of each item cost. The rebate is rounded once, for all of them together: so the
        deliveries of an order add up to its price."""
        return less(sum(n * line.price for n, line in zip(counts, self.lines)), self.rebate)

    def kept(self) -> list[int]:
        return [line.kept() for line in self.lines]

    def wanted(self) -> list[int]:
        """What is still to come when everything that is ordered has been sent, without what came back."""
        return [line.quantity - line.back for line in self.lines]


class Book:
    def __init__(self) -> None:
        self.goods = Goods()
        self.people = People()
        self.orders: dict[int, Order] = {}      # by their numbers: 1, 2, 3 and so on

    def order(self, n: int) -> Order:
        if n not in self.orders:
            raise Refused("order")
        return self.orders[n]

    def got(self, customer: str) -> int:
        """What the pieces cost that a customer has got and kept."""
        name = self.people.name(customer)
        return sum(o.worth(o.kept()) for o in self.orders.values() if o.customer == name)

    def will_get(self, customer: str) -> int:
        """The same when everything that is ordered has been sent."""
        name = self.people.name(customer)
        return sum(o.worth(o.wanted()) for o in self.orders.values() if o.customer == name)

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
            return self.send(n, item, quantity) if c.verb == "send" else self.back(n, item, quantity)
        return "ok"

    def new(self, customer: str, pairs: list[tuple[str, int]]) -> str:
        lines: list[Line] = []
        for item, quantity in pairs:
            for line in lines:
                if line.item == item:           # an item that stands again counts with all its pieces
                    line.quantity += quantity
                    break
            else:
                lines.append(Line(item, quantity=quantity))
        for line in lines:
            line.price = self.goods.price(line.item, line.quantity)
        who = self.people.get(customer)
        o = Order(len(self.orders) + 1, who.name, who.rebate, lines)
        price = o.worth(o.wanted())
        if who.limit is not None and self.will_get(who.name) + price - who.paid > who.limit:
            raise Refused("limit")
        self.orders[o.number] = o
        return f"order {o.number}: {euros(price)}"

    def merge(self, a: str, b: str) -> str:
        """B is another name of A: what B has ordered and paid is A's from now on."""
        keep, gone = self.people.get(a), self.people.get(b)
        if keep.name == gone.name:
            raise Refused("same")
        keep.paid += gone.paid
        for o in self.orders.values():
            if o.customer == gone.name:
                o.customer = keep.name
        del self.people.all[gone.name]
        self.people.alias[gone.name] = keep.name
        return "ok"

    def send(self, n: int, item: str | None, quantity: int) -> str:
        o = self.order(n)
        line = o.line(item)
        if quantity > line.quantity - line.sent:
            raise Refused("quantity")
        before = o.worth(o.kept())
        line.sent += quantity
        return f"{quantity} sent for {euros(o.worth(o.kept()) - before)}"

    def back(self, n: int, item: str | None, quantity: int) -> str:
        """Pieces come back, and the customer doesn't have to pay for them."""
        o = self.order(n)
        line = o.line(item)
        if quantity > line.kept():
            raise Refused("quantity")
        before = o.worth(o.kept())
        line.back += quantity
        return f"{quantity} back for {euros(before - o.worth(o.kept()))}"

    def drop(self, n: int) -> str:
        """What hasn't been sent yet is not wanted any more."""
        o = self.order(n)
        rest = sum(line.quantity - line.sent for line in o.lines)
        if rest == 0:
            raise Refused("sent")
        for line in o.lines:
            line.quantity = line.sent
        return f"{rest} dropped"
