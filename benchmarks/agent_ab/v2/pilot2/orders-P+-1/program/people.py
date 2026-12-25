"""The customers: their rebates, their limits, and what they have paid."""
from dataclasses import dataclass


@dataclass
class Customer:
    name: str
    rebate: int = 0             # percent, for the orders that are made from now on
    limit: int | None = None    # they can't order more than this without paying; None: as much as they want
    paid: int = 0


class People:
    def __init__(self) -> None:
        self.all: dict[str, Customer] = {}
        self.alias: dict[str, str] = {}     # a name that was merged into another one: the name of its customer

    def get(self, name: str) -> Customer:
        """The customer with this name. Whoever is named for the first time is a new one."""
        name = self.alias.get(name, name)
        return self.all.setdefault(name, Customer(name))

    def absorb(self, keep: str, gone: str) -> None:
        """The customer `gone` becomes another name of the customer `keep`."""
        del self.all[gone]
        for k, v in self.alias.items():
            if v == gone:
                self.alias[k] = keep
        self.alias[gone] = keep
