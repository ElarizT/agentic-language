"""The customers: their rebates, their limits, and what they have paid. A merged customer is another name of one customer."""
from dataclasses import dataclass


@dataclass
class Customer:
    name: str
    rebate: int = 0             # percent
    limit: int | None = None    # they can't order more than this without paying; None: as much as they want
    paid: int = 0


class People:
    def __init__(self) -> None:
        self.all: dict[str, Customer] = {}      # the customers, by their own names
        self.alias: dict[str, str] = {}         # a name that was merged into another: its customer's name

    def canon(self, name: str) -> str:
        """The name of the customer that this name belongs to."""
        return self.alias.get(name, name)

    def get(self, name: str) -> Customer:
        """The customer with this name. Whoever is named for the first time is a new one."""
        c = self.canon(name)
        return self.all.setdefault(c, Customer(c))
