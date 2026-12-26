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
        self.credits: dict[str, int] = {}       # the credit of an account; 0 when not here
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

    def held(self, name: str) -> int:
        return sum(h.n for h in self.holds.values() if h.name == name)

    def free(self, name: str) -> int:
        return self.balance(name) + self.credits.get(name, 0) - self.held(name)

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
            if self.balance(c.args[0]) + n - self.held(c.args[0]) < 0:
                raise Refused("funds")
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
            if i not in self.holds and len(c.args) == 2:
                amount(c.args[1])                   # a bad amount is a syntax error first
            n = amount(c.args[1]) if len(c.args) == 2 else -1
            if i not in self.holds:
                raise Refused("hold")
            h = self.holds[i]
            if n < 0:                               # `capture ID`: all that is left
                n = h.n
            if n > h.n:
                raise Refused("funds")
            if n == h.n:
                del self.holds[i]
            else:
                self.holds[i] = Hold(h.name, h.n - n, h.until)
            if c.verb == "capture":
                self.balances[h.name] -= n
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
        fee = 0 if source == target else (n + 99) // 100     # 1 for each 100 begun
        self.take(source, n + fee)
        try:
            self.put(target, n)
        except Refused:
            self.balances[source] += n + fee
            raise
