"""The answers to questions. They change nothing."""
from command import Command, number
from money import euros
from orders import Book


def show(book: Book, n: int) -> list[str]:
    """An order: what the pieces cost that the customer has, and what it will be when everything has been sent;
    then a line for each item."""
    o = book.order(n)
    rows = [f"{o.customer}, rebate {o.rebate}%: "
            f"{euros(book.worth(o, [ln.kept() for ln in o.lines]))} of "
            f"{euros(book.worth(o, [ln.quantity - ln.back for ln in o.lines]))}"]
    for ln in o.lines:
        rows.append(f"{ln.quantity} {ln.item} at {euros(ln.price)}, {ln.sent} sent, {ln.back} back")
    return rows


def waiting(book: Book) -> list[str]:
    """What has still to be sent, item by item."""
    return [f"{o.number} {o.customer}: {ln.quantity - ln.sent} {ln.item}"
            for o in book.orders.values() for ln in o.lines if ln.quantity > ln.sent]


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
        for ln in o.lines:
            if ln.item == item:
                pieces += ln.kept()
                total += ln.kept() * ln.price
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
