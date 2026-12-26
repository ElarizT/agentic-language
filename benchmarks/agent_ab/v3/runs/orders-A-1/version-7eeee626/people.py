"""The customers: their rebates, their limits, and what they have paid. A customer can have several names."""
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
        self.names: dict[str, Customer] = {}    # every name that is known, also the ones merged into another customer
        self.live: list[Customer] = []          # the customers that are not merged into another one

    def get(self, name: str) -> Customer:
        """The customer with this name. Whoever is named for the first time is a new one."""
        if name not in self.names:
            c = Customer(name)
            self.names[name] = c
            self.live.append(c)
        return self.names[name]

    def merge(self, keep: str, gone: str) -> None:
        """`gone` becomes another name of the customer `keep`: what it has paid is theirs; the rebate and the limit stay."""
        a, b = self.get(keep), self.get(gone)
        if a is b:
            raise Refused("same")
        a.paid += b.paid
        for name, c in self.names.items():
            if c is b:
                self.names[name] = a
        self.live.remove(b)
