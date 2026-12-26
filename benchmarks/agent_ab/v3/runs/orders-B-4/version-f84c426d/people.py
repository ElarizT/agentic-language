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
        self.merged: dict[str, str] = {}        # a name that was merged into another customer: the name of that one

    def get(self, name: str) -> Customer:
        """The customer with this name. Whoever is named for the first time is a new one."""
        name = self.merged.get(name, name)
        return self.all.setdefault(name, Customer(name))
