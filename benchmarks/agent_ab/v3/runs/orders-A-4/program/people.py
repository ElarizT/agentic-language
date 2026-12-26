"""The customers: their rebates, their limits, and what they have paid."""
from dataclasses import dataclass, field


@dataclass
class Customer:
    name: str
    rebate: int = 0             # percent
    limit: int | None = None    # they can't order more than this without paying; None: as much as they want
    paid: int = 0


@dataclass
class People:
    all: dict[str, Customer] = field(default_factory=dict)
    alias: dict[str, str] = field(default_factory=dict)     # a name that is another name of a customer: its name

    def name(self, name: str) -> str:
        """The name of the customer that this name belongs to."""
        return self.alias.get(name, name)

    def get(self, name: str) -> Customer:
        """The customer with this name. Whoever is named for the first time is a new one."""
        n = self.name(name)
        return self.all.setdefault(n, Customer(n))

    def join(self, keep: str, gone: str) -> None:
        """`gone` becomes another name of `keep`: what it has paid goes to `keep`, and its rebate and limit are dropped."""
        k, g = self.get(keep), self.get(gone)
        k.paid += g.paid
        del self.all[g.name]
        for other, target in self.alias.items():
            if target == g.name:
                self.alias[other] = k.name
        self.alias[g.name] = k.name
