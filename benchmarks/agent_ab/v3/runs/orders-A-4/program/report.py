"""The answers to questions. They change nothing."""
from command import Command, number
from money import euros
from orders import Book


def show(book: Book, n: int) -> list[str]:
    """An order: what the pieces cost that the customer has, and what it will be when everything has been sent;
    then a line for each item."""
    o = book.order(n)
    rows = [f"{o.customer}, rebate {o.rebate}%: {euros(book.worth(o, [l.kept() for l in o.lines]))} "
            f"of {euros(book.worth(o, [l.quantity - l.back for l in o.lines]))}"]
    for l in o.lines:
        rows.append(f"{l.quantity} {l.item} at {euros(l.price)}, {l.sent} sent, {l.back} back")
    return rows


def waiting(book: Book) -> list[str]:
    """What has still to be sent, item by item."""
    return [f"{o.number} {o.customer}: {l.quantity - l.sent} {l.item}"
            for o in book.orders.values() for l in o.lines if l.quantity > l.sent]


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
        for l in o.lines:
            if l.item == item:
                pieces += l.kept()
                total += l.kept() * l.price
    return f"{pieces} for {euros(total)}"


def answer(book: Book, c: Command) -> list[str]:
    if c.verb == "show":
        return show(book, number(c.words[0], 1))
    if c.verb == "open":
        return waiting(book)
    if c.verb == "account":
        return [account(book, book.people.name(c.words[0]))]
    if c.verb == "customers":
        return customers(book)
    book.goods.item(c.words[0])
    return [sales(book, c.words[0])]
