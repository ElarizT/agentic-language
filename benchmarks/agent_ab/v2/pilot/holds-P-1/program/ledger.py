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
        # Holds that have not been captured or released, by ID. A hold is live while clock < until.
        self.holds: dict[int, Hold] = {}
        self.last_id = 0

    def copy(self) -> "Ledger":
        other = Ledger()
        other.balances = self.balances.copy()
        other.limits = self.limits.copy()
        other.clock = self.clock
        other.holds = self.holds.copy()
        other.last_id = self.last_id
        return other

    def balance(self, name: str) -> int:
        if name not in self.balances:
            raise Refused("account")
        return self.balances[name]

    def reserved(self, name: str) -> int:
        """The money held back on an account by its live holds."""
        return sum(h.n for h in self.holds.values() if h.name == name and h.until > self.clock)

    def free(self, name: str) -> int:
        return self.balance(name) - self.reserved(name)

    def live_hold(self, id: int) -> Hold:
        hold = self.holds.get(id)
        if hold is None or hold.until <= self.clock:
            raise Refused("hold")
        return hold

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
            if any(h.name == c.args[0] and h.until > self.clock for h in self.holds.values()):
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
            n = amount(c.args[1])
            until = number(c.args[2])
            if until <= self.clock:
                raise Refused("time")
            self.balance(c.args[0])
            if n > self.free(c.args[0]):
                raise Refused("funds")
            self.last_id += 1
            self.holds[self.last_id] = Hold(c.args[0], n, until)
            return f"hold {self.last_id}"
        elif c.verb == "capture":
            hold = self.live_hold(amount(c.args[0]))
            self.balances[hold.name] -= hold.n
            del self.holds[int(c.args[0])]
        elif c.verb == "release":
            self.live_hold(amount(c.args[0]))
            del self.holds[int(c.args[0])]
        return "ok"

    def transfer(self, source: str, target: str, n: int) -> None:
        self.balance(target)
        self.take(source, n)
        try:
            self.put(target, n)
        except Refused:
            self.balances[source] += n
            raise
