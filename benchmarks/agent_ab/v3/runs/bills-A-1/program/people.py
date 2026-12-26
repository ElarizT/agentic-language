"""The customers: their rebates, their limits, and what they have paid."""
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
        self.names: dict[str, Customer] = {}        # a customer can have several

    def get(self, name: str) -> Customer:
        """The customer with this name. Whoever is named for the first time is a new one."""
        return self.names.setdefault(name, Customer(name))

    def all(self) -> list[Customer]:
        return [who for name, who in self.names.items() if who.name == name]

    def merge(self, a: Customer, b: Customer) -> None:
        """All names of b become names of a."""
        if a is b:
            raise Refused("same")
        a.paid += b.paid
        for name, who in self.names.items():
            if who is b:
                self.names[name] = a
