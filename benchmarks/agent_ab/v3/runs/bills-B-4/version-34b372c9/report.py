"""The answers to questions. They change nothing."""
from command import Command, number
from money import euros
from orders import Book
from people import Customer


def show(book: Book, n: int) -> list[str]:
    """An order: what the pieces cost that the customer has, and what it will be when everything has been sent."""
    o = book.order(n)
    return [f"{o.customer.name}, rebate {o.rebate}%: {euros(o.got())} of {euros(o.will_get())}",
            *(f"{x.quantity} {x.item} at {euros(x.price)}, {x.sent} sent, {x.back} back" for x in o.lines.values())]


def over_limit(book: Book, who: Customer) -> bool:
    """Whether a customer owes more than the limit that they have."""
    return who.limit is not None and book.got(who) - who.paid > who.limit


def waiting(book: Book) -> list[str]:
    """What has still to be sent, of the orders of the customers who don't owe more than their limit."""
    return [f"{o.number} {o.customer.name}: {x.quantity - x.sent} {x.item}" for o in book.orders.values() if not over_limit(book, o.customer) for x in o.lines.values() if x.quantity > x.sent]


def account(book: Book, who: Customer) -> str:
    got = book.got(who)
    return f"got {euros(got)}, will get {euros(book.will_get(who) - got)}, paid {euros(who.paid)}, owes {euros(got - who.paid)}"


def customers(book: Book) -> list[str]:
    """The customers who owe something, the highest amount first; if it is the same, by their names."""
    owe = [(who.name, book.got(who) - who.paid) for who in book.people.all()]
    return [f"{name} {euros(n)}" for name, n in sorted(owe, key=lambda x: (-x[1], x[0])) if n > 0]


def sales(book: Book, item: str) -> str:
    """How many pieces of an item the customers have, and what they cost without the rebates."""
    lines = [o.lines[item] for o in book.orders.values() if item in o.lines]
    return f"{sum(x.kept() for x in lines)} for {euros(sum(x.kept() * x.price for x in lines))}"


def answer(book: Book, c: Command) -> list[str]:
    if c.verb == "show":
        return show(book, number(c.words[0], 1))
    if c.verb == "open":
        return waiting(book)
    if c.verb == "account":
        return [account(book, book.people.get(c.words[0]))]
    if c.verb == "customers":
        return customers(book)
    book.goods.item(c.words[0])
    return [sales(book, c.words[0])]
