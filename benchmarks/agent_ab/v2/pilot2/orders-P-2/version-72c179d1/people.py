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
        self.all: dict[str, Customer] = {}      # the customers, by their names; a merged one is gone from here
        self.alias: dict[str, str] = {}         # a name that was merged into another customer: name -> customer

    def name_of(self, name: str) -> str:
        """The name of the customer that this name belongs to."""
        return self.alias.get(name, name)

    def get(self, name: str) -> Customer:
        """The customer with this name. Whoever is named for the first time is a new one."""
        n = self.name_of(name)
        return self.all.setdefault(n, Customer(n))

    def merge(self, keep: str, gone: str) -> None:
        """Both are names of customers, and different ones: `gone` becomes another name of `keep`."""
        a, b = self.all[keep], self.all.pop(gone)
        a.paid += b.paid
        for k, v in list(self.alias.items()):
            if v == gone:
                self.alias[k] = keep
        self.alias[gone] = keep
