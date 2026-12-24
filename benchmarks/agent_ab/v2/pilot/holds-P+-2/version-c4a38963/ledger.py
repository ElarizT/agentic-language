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
        self.clock = 0
        self.holds: dict[int, Hold] = {}     # by ID; ended holds are removed, expired ones stay
        self.next_hold = 1

    def copy(self) -> "Ledger":
        other = Ledger()
        other.balances = self.balances.copy()
        other.limits = self.limits.copy()
        other.clock = self.clock
        other.holds = self.holds.copy()
        other.next_hold = self.next_hold
        return other

    def balance(self, name: str) -> int:
        if name not in self.balances:
            raise Refused("account")
        return self.balances[name]

    def live_holds(self, name: str) -> int:
        """The money held on an account by holds that are live now."""
        return sum(h.n for h in self.holds.values() if h.name == name and self.clock < h.until)

    def free(self, name: str) -> int:
        return self.balance(name) - self.live_holds(name)

    def put(self, name: str, n: int) -> None:
        """Add to an account, up to its limit."""
        new = self.balance(name) + n
        if name in self.limits and new > self.limits[name]:
            raise Refused("limit")
        self.balances[name] = new

    def take(self, name: str, n: int) -> None:
        """Take free money off an account."""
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
            if self.balance(c.args[0]) < 0:
                raise Refused("account")
            if self.live_holds(c.args[0]) > 0:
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
            t = number(c.args[0])
            if t < self.clock:
                raise Refused("time")
            self.clock = t
        elif c.verb == "hold":
            name = c.args[0]
            n = amount(c.args[1])
            until = number(c.args[2])
            if until <= self.clock:
                raise Refused("time")
            if n > self.free(name):
                raise Refused("funds")
            self.holds[self.next_hold] = Hold(name, n, until)
            self.next_hold += 1
            return f"hold {self.next_hold - 1}"
        elif c.verb in ("capture", "release"):
            hold_id = amount(c.args[0])
            h = self.holds.get(hold_id)
            if h is None or self.clock >= h.until:
                raise Refused("hold")
            if c.verb == "capture":
                self.balances[h.name] -= h.n
            del self.holds[hold_id]
        return "ok"

    def transfer(self, source: str, target: str, n: int) -> None:
        self.balance(target)
        self.take(source, n)
        try:
            self.put(target, n)
        except Refused:
            self.balances[source] += n
            raise
