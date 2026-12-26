"""The customers: their rebates, their limits, and what they have paid."""
from dataclasses import dataclass, field

from command import Refused


@dataclass
class Customer:
    name: str
    rebate: int = 0             # percent
    limit: int | None = None    # they can't order more than this without paying; None: as much as they want
    paid: int = 0


class People:
    def __init__(self) -> None:
        self.all: dict[str, Customer] = {}
        self.alias: dict[str, str] = {}     # a name that was merged into another customer's

    def name(self, name: str) -> str:
        """The name of the customer that this name belongs to."""
        while name in self.alias:
            name = self.alias[name]
        return name

    def get(self, name: str) -> Customer:
        """The customer with this name. Whoever is named for the first time is a new one."""
        name = self.name(name)
        return self.all.setdefault(name, Customer(name))

    def merge(self, a: str, b: str) -> None:
        """`b` becomes another name of `a`: what `b` has paid is `a`'s; the rebate and the limit stay `a`'s."""
        a, b = self.name(a), self.name(b)
        if a == b:
            raise Refused("same")
        gone = self.all.pop(b, None)
        self.get(a).paid += gone.paid if gone else 0
        self.alias[b] = a
