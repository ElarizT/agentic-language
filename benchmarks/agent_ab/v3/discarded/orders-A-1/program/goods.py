"""The items, what they cost, and the offers."""
from dataclasses import dataclass, field

from command import Refused


@dataclass
class Item:
    price: int
    offers: dict[int, int] = field(default_factory=dict)    # from so many pieces in one order on, each costs so much


class Goods:
    def __init__(self) -> None:
        self.items: dict[str, Item] = {}

    def item(self, name: str) -> Item:
        if name not in self.items:
            raise Refused("item")
        return self.items[name]

    def set_price(self, name: str, price: int) -> None:
        """A new item, or a new price for an old one, whose offers end."""
        self.items[name] = Item(price)

    def price(self, name: str, quantity: int) -> int:
        """What a piece costs if so many are ordered. Of the offers that are reached, the one with the highest quantity counts."""
        item = self.item(name)
        reached = [n for n in item.offers if n <= quantity]
        return item.offers[max(reached)] if reached else item.price
