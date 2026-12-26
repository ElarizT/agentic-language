"""The answers to questions. They change nothing."""
from command import Command, number
from money import euros
from orders import Book


def show(book: Book, n: int) -> list[str]:
    """An order: what the pieces cost that the customer has, and what it will be when everything has been sent."""
    o = book.order(n)
    rebate, price = book.people.get(o.customer).rebate, book.goods.price(o.item, o.quantity)
    return [f"{o.customer}, rebate {rebate}%: {euros(book.worth(o, o.kept()))} of {euros(book.worth(o, o.quantity - o.back))}",
            f"{o.quantity} {o.item} at {euros(price)}, {o.sent} sent, {o.back} back"]


def waiting(book: Book) -> list[str]:
    """What has still to be sent."""
    return [f"{o.number} {o.customer}: {o.quantity - o.sent} {o.item}" for o in book.orders.values() if o.quantity > o.sent]


def account(book: Book, customer: str) -> str:
    got, paid = book.got(customer), book.people.get(customer).paid
    return f"got {euros(got)}, will get {euros(book.will_get(customer) - got)}, paid {euros(paid)}, owes {euros(got - paid)}"


def customers(book: Book) -> list[str]:
    """The customers who owe something, the highest amount first; if it is the same, by their names."""
    owe = [(who.name, book.got(who.name) - who.paid) for who in book.people.all.values()]
    return [f"{name} {euros(n)}" for name, n in sorted(owe, key=lambda x: (-x[1], x[0])) if n > 0]


def sales(book: Book, item: str) -> str:
    """How many pieces of an item the customers have, and what they cost without the rebates."""
    pieces = total = 0
    for o in book.orders.values():
        if o.item == item:
            pieces += o.kept()
            total += o.kept() * book.goods.price(item, o.quantity)
    return f"{pieces} for {euros(total)}"


def answer(book: Book, c: Command) -> list[str]:
    if c.verb == "show":
        return show(book, number(c.words[0], 1))
    if c.verb == "open":
        return waiting(book)
    if c.verb == "account":
        return [account(book, c.words[0])]
    if c.verb == "customers":
        return customers(book)
    book.goods.item(c.words[0])
    return [sales(book, c.words[0])]
