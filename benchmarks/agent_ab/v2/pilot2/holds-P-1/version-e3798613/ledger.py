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
        # Only live holds are kept here, by ID. A hold is removed when it is captured,
        # released, or when the clock reaches its `until`.
        self.holds: dict[int, Hold] = {}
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

    def held(self, name: str) -> int:
        """The money reserved by the live holds of an account."""
        return sum(h.n for h in self.holds.values() if h.name == name)

    def free(self, name: str) -> int:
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
            if self.balance(c.args[0]) < 0:
                raise Refused("account")
            if any(h.name == c.args[0] for h in self.holds.values()):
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
            self.holds = {i: h for i, h in self.holds.items() if h.until > t}
        elif c.verb == "hold":
            name = c.args[0]
            n = amount(c.args[1])
            until = number(c.args[2])
            if until <= self.clock:
                raise Refused("time")
            self.balance(name)
            if n > self.free(name):
                raise Refused("funds")
            ident = self.next_hold
            self.holds[ident] = Hold(name, n, until)
            self.next_hold += 1
            return f"hold {ident}"
        elif c.verb == "capture":
            h = self.hold(c.args[0])
            self.balances[h.name] -= h.n
        elif c.verb == "release":
            self.hold(c.args[0])
        return "ok"

    def hold(self, text: str) -> Hold:
        """Find a live hold and end it. Returns it."""
        ident = amount(text)
        if ident not in self.holds:
            raise Refused("hold")
        return self.holds.pop(ident)

    def transfer(self, source: str, target: str, n: int) -> None:
        self.balance(target)
        self.take(source, n)
        try:
            self.put(target, n)
        except Refused:
            self.balances[source] += n
            raise
