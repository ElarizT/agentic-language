"""The customers: their rebates, their limits, and what they have paid."""
from dataclasses import dataclass


@dataclass
class Customer:
    name: str
    rebate: int = 0             # percent
    limit: int | None = None    # they can't order more than this without paying; None: as much as they want
    paid: int = 0


class People:
    def __init__(self) -> None:
        self.all: dict[str, Customer] = {}      # the customers, by their names; a merged one is not here any more
        self.alias: dict[str, str] = {}         # a name that is only another name of a customer: its name

    def name(self, name: str) -> str:
        """The name of the customer that this name belongs to."""
        return self.alias.get(name, name)

    def get(self, name: str) -> Customer:
        """The customer with this name. Whoever is named for the first time is a new one."""
        name = self.name(name)
        return self.all.setdefault(name, Customer(name))

    def merge(self, keep: str, gone: str) -> bool:
        """`gone` becomes another name of the customer `keep`, who gets what `gone` has paid. False if they are the same."""
        a, b = self.name(keep), self.name(gone)
        if a == b:
            return False
        self.get(a).paid += self.get(b).paid
        del self.all[b]
        self.alias[b] = a
        for other, target in self.alias.items():
            if target == b:
                self.alias[other] = a
        return True
