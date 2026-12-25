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
        self.all: dict[str, Customer] = {}
        self.alias: dict[str, str] = {}     # a name that was merged into another one: its name now

    def name(self, name: str) -> str:
        """The name of the customer that this name belongs to."""
        while name in self.alias:
            name = self.alias[name]
        return name

    def get(self, name: str) -> Customer:
        """The customer with this name. Whoever is named for the first time is a new one."""
        name = self.name(name)
        return self.all.setdefault(name, Customer(name))

    def merge(self, keep: str, gone: str) -> None:
        """Both are customers of their own, and `gone` becomes another name of `keep`: what it has paid is `keep`'s."""
        self.get(keep).paid += self.get(gone).paid
        del self.all[gone]
        self.alias[gone] = keep
