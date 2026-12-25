"""The answers to questions. They change nothing."""
from command import Command, number
from lots import cost
from shop import Buyer, Shop


def top(shop: Shop, n: int) -> list[str]:
    """The items with the highest profit; of two with the same, the one that was bought first."""
    best = sorted(shop.items.values(), key=lambda i: (-i.profit, i.first))
    return [f"{i.name} {i.profit}" for i in best[:n]]


def answer(shop: Shop, c: Command) -> list[str]:
    if c.verb == "stock":
        item = shop.item(c.words[0])
        rows = [f"entry {lot.entry}: {lot.left} at {lot.cost}" for lot in item.lots.lots if lot.left > 0]
        return rows or ["nothing"]
    if c.verb == "sale":
        s = shop.sale(number(c.words[0], 1))
        kept = sum(n for _, n in s.taken)
        return [f"{s.item.name} to {s.buyer}: {s.sold} at {s.price}, {s.sold - kept} came back, cost {cost(s.taken)}"]
    if c.verb == "profit":
        return [str(shop.item(c.words[0]).profit)]
    if c.verb == "buyer":
        who = shop.buyers.get(c.words[0], Buyer())
        return [f"{who.sales} sales, {who.paid} paid"]
    if c.verb == "top":
        return top(shop, number(c.words[0], 1))
    if c.verb == "short":
        short = sorted((i for i in shop.items.values() if i.short is not None), key=lambda i: i.short or 0)
        return [f"{i.name} {i.lots.left()} of {i.minimum}" for i in short]
    if c.verb == "value":
        return [str(sum(i.lots.value() for i in shop.items.values()))]
    return [str(sum(i.profit for i in shop.items.values()))]
