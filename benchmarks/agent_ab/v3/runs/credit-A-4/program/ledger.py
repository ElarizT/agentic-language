"""The accounts, and what the commands do to them."""
from dataclasses import dataclass

from command import Command, Refused, amount, number


@dataclass(frozen=True)
class Hold:
    name: str
    n: int
    until: int


class Ledger:
    def __init__(self) -> None:
        # Both in the order in which the accounts were opened. No limit: not in `limits`.
        self.balances: dict[str, int] = {}
        self.limits: dict[str, int] = {}
        self.credits: dict[str, int] = {}       # how far below zero each may go; 0 when not in here
        self.now = 0
        self.made = 0                           # how many holds there ever were
        self.holds: dict[int, Hold] = {}        # the live ones

    def copy(self) -> "Ledger":
        other = Ledger()
        other.balances = self.balances.copy()
        other.limits = self.limits.copy()
        other.credits = self.credits.copy()
        other.now, other.made, other.holds = self.now, self.made, self.holds.copy()
        return other

    def balance(self, name: str) -> int:
        if name not in self.balances:
            raise Refused("account")
        return self.balances[name]

    def free(self, name: str) -> int:
        return (self.balance(name) + self.credits.get(name, 0)
                - sum(h.n for h in self.holds.values() if h.name == name))

    def fee(self, n: int) -> int:
        """1 for each 100 that are begun."""
        return (n + 99) // 100

    def put(self, name: str, n: int) -> None:
        """Add to an account, up to its limit."""
        new = self.balance(name) + n
        if name in self.limits and new > self.limits[name]:
            raise Refused("limit")
        self.balances[name] = new

    def take(self, name: str, n: int) -> None:
        if self.free(name) < n:
            raise Refused("funds")
        self.balances[name] -= n

    def apply(self, c: Command) -> str:
        """Carry out a command and return the answer. If it is refused, nothing has changed."""
        if c.verb == "open":
            if c.args[0] in self.balances:
                raise Refused("exists")
            self.balances[c.args[0]] = 0
        elif c.verb == "close":
            if any(h.name == c.args[0] for h in self.holds.values()):
                raise Refused("holds")
            if self.balance(c.args[0]) != 0:
                raise Refused("funds")
            del self.balances[c.args[0]]
            self.limits.pop(c.args[0], None)
            self.credits.pop(c.args[0], None)
        elif c.verb == "deposit":
            self.put(c.args[0], amount(c.args[1]))
        elif c.verb == "limit":
            n = amount(c.args[1])
            if self.balance(c.args[0]) > n:
                raise Refused("limit")
            self.limits[c.args[0]] = n
        elif c.verb == "credit":
            n = number(c.args[1])
            if self.free(c.args[0]) - self.credits.get(c.args[0], 0) + n < 0:
                raise Refused("funds")
            self.balance(c.args[0])
            self.credits[c.args[0]] = n
        elif c.verb == "transfer":
            self.transfer(c.args[0], c.args[1], amount(c.args[2]))
        elif c.verb == "time":
            t = number(c.args[0])
            if t < self.now:
                raise Refused("time")
            self.now = t
            self.holds = {i: h for i, h in self.holds.items() if h.until > t}
        elif c.verb == "hold":
            return self.hold(c.args[0], amount(c.args[1]), number(c.args[2]))
        elif c.verb in ("capture", "release"):
            i = amount(c.args[0])
            given = amount(c.args[1]) if len(c.args) == 2 else None
            if i not in self.holds:
                raise Refused("hold")
            h = self.holds[i]
            if c.verb == "release":
                del self.holds[i]
            else:
                take_n = h.n if given is None else given
                if take_n > h.n:
                    raise Refused("funds")
                self.balances[h.name] -= take_n
                if take_n == h.n:
                    del self.holds[i]
                else:
                    self.holds[i] = Hold(h.name, h.n - take_n, h.until)
        return "ok"

    def hold(self, name: str, n: int, until: int) -> str:
        free = self.free(name)
        if until <= self.now:
            raise Refused("time")
        if n > free:
            raise Refused("funds")
        self.made += 1
        self.holds[self.made] = Hold(name, n, until)
        return f"hold {self.made}"

    def transfer(self, source: str, target: str, n: int) -> None:
        self.balance(target)
        cost = n if source == target else n + self.fee(n)
        self.take(source, cost)
        try:
            self.put(target, n)
        except Refused:
            self.balances[source] += cost
            raise
