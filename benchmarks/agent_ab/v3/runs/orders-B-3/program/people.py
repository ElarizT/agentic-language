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
        self.other: dict[str, str] = {}     # names that were merged into a customer: name -> the customer's name

    def canon(self, name: str) -> str:
        """The name of the customer that this name belongs to."""
        return self.other.get(name, name)

    def get(self, name: str) -> Customer:
        """The customer with this name. Whoever is named for the first time is a new one."""
        name = self.canon(name)
        return self.all.setdefault(name, Customer(name))
