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
    alias: dict[str, str] = field(default_factory=dict)     # a name that was merged into another: the name it belongs to

    def name(self, name: str) -> str:
        """The name of the customer that this name belongs to."""
        return self.alias.get(name, name)

    def get(self, name: str) -> Customer:
        """The customer with this name. Whoever is named for the first time is a new one."""
        name = self.name(name)
        return self.all.setdefault(name, Customer(name))
