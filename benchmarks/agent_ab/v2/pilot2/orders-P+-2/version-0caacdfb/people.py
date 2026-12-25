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
        self.all: dict[str, Customer] = {}      # by every name; a merged customer has several names, all of them one object

    def get(self, name: str) -> Customer:
        """The customer with this name. Whoever is named for the first time is a new one."""
        return self.all.setdefault(name, Customer(name))

    def merge(self, name: str, other: str) -> None:
        """`other` becomes another name of `name`: what it has paid is the customer's; the rebate and the limit stay."""
        who, gone = self.get(name), self.get(other)
        if who is gone:
            raise Refused("same")
        who.paid += gone.paid
        for key, c in self.all.items():
            if c is gone:
                self.all[key] = who

    def unique(self) -> list[Customer]:
        """Each customer once."""
        return list({c.name: c for c in self.all.values()}.values())
