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
        self.all: dict[str, Customer] = {}
        self.names: dict[str, str] = {}     # the other names of merged customers, each with its customer's name

    def canon(self, name: str) -> str:
        """The name of the customer that this name belongs to."""
        return self.names.get(name, name)

    def get(self, name: str) -> Customer:
        """The customer with this name. Whoever is named for the first time is a new one."""
        name = self.canon(name)
        return self.all.setdefault(name, Customer(name))

    def merge(self, a: str, b: str) -> None:
        """B is another name of A: what B has ordered and paid is A's, and A keeps its own rebate and limit."""
        a, b = self.canon(a), self.canon(b)
        if a == b:
            raise Refused("same")
        mine = self.get(a)
        gone = self.all.pop(b, None)
        if gone is not None:
            mine.paid += gone.paid
        for other, name in self.names.items():
            if name == b:
                self.names[other] = a
        self.names[b] = a
