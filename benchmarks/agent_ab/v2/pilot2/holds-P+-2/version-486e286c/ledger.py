"""The accounts, and what the commands do to them."""
from dataclasses import dataclass

from command import Command, Refused, amount, count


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
        self.clock = 0
        self.holds: dict[int, Hold] = {}     # by ID; a hold that is not live is ignored
        self.last_hold = 0                   # the ID of the last hold made

    def copy(self) -> "Ledger":
        other = Ledger()
        other.balances = self.balances.copy()
        other.limits = self.limits.copy()
        other.clock = self.clock
        other.holds = self.holds.copy()
        other.last_hold = self.last_hold
        return other

    def balance(self, name: str) -> int:
        if name not in self.balances:
            raise Refused("account")
        return self.balances[name]

    def held(self, name: str) -> int:
        """The money of the live holds of an account."""
        return sum(h.n for h in self.holds.values() if h.name == name and h.until > self.clock)

    def free(self, name: str) -> int:
        """The balance less the live holds."""
        return self.balance(name) - self.held(name)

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
            self.balance(c.args[0])
            if self.held(c.args[0]) > 0:
                raise Refused("holds")
            if self.balance(c.args[0]) != 0:
                raise Refused("funds")
            del self.balances[c.args[0]]
            self.limits.pop(c.args[0], None)
        elif c.verb == "deposit":
            self.put(c.args[0], amount(c.args[1]))
        elif c.verb == "limit":
            n = amount(c.args[1])
            if self.balance(c.args[0]) > n:
                raise Refused("limit")
            self.limits[c.args[0]] = n
        elif c.verb == "transfer":
            self.transfer(c.args[0], c.args[1], amount(c.args[2]))
        elif c.verb == "time":
            t = count(c.args[0])
            if t < self.clock:
                raise Refused("time")
            self.clock = t
        elif c.verb == "hold":
            n = amount(c.args[1])
            until = count(c.args[2])
            if until <= self.clock:
                raise Refused("time")
            if self.free(c.args[0]) < n:
                raise Refused("funds")
            self.last_hold += 1
            self.holds[self.last_hold] = Hold(c.args[0], n, until)
            return f"hold {self.last_hold}"
        elif c.verb in ("capture", "release"):
            i = amount(c.args[0])
            if i not in self.holds or self.holds[i].until <= self.clock:
                raise Refused("hold")
            h = self.holds.pop(i)
            if c.verb == "capture":
                self.balances[h.name] -= h.n
        return "ok"

    def transfer(self, source: str, target: str, n: int) -> None:
        self.balance(target)
        self.take(source, n)
        try:
            self.put(target, n)
        except Refused:
            self.balances[source] += n
            raise
