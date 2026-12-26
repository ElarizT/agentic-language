"""The customers: their rebates, their limits, what they have paid, and the names that are only other names of them."""
from dataclasses import dataclass

from command import Refused


@dataclass
class Customer:
    name: str
    rebate: int = 0             # percent
    limit: int | None = None    # they can't order more than this without paying; None: as much as they want
    paid: int = 0


class People:
    def __init__(self) -> None:
        self.all: dict[str, Customer] = {}      # the customers, by their names
        self.other: dict[str, str] = {}         # a name that was merged into another one: the name it is now

    def canon(self, name: str) -> str:
        """The name of the customer that this name belongs to."""
        while name in self.other:
            name = self.other[name]
        return name

    def get(self, name: str) -> Customer:
        """The customer with this name. Whoever is named for the first time is a new one."""
        name = self.canon(name)
        return self.all.setdefault(name, Customer(name))

    def merge(self, a: str, b: str) -> None:
        """B is only another name of A: what B has paid is A's now; the rebate and the limit stay those of A."""
        a, b = self.canon(a), self.canon(b)
        if a == b:
            raise Refused("same")
        self.get(a).paid += self.get(b).paid
        del self.all[b]
        self.other[b] = a
