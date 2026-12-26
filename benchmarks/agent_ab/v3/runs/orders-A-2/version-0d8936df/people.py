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
        self.names: dict[str, str] = {}     # a name that was merged into another: the name of the customer

    def canon(self, name: str) -> str:
        """The name of the customer that this name belongs to."""
        while name in self.names:
            name = self.names[name]
        return name

    def get(self, name: str) -> Customer:
        """The customer with this name. Whoever is named for the first time is a new one."""
        name = self.canon(name)
        if name not in self.all:
            self.all[name] = Customer(name)
        return self.all[name]

    def join(self, gone: str, keep: str) -> None:
        """`gone` is another name of `keep` from now on."""
        del self.all[gone]
        self.names[gone] = keep
