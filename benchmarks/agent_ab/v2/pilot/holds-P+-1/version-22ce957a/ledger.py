"""The accounts, and what the commands do to them."""
from dataclasses import dataclass

from command import Command, Refused, amount, moment


@dataclass(frozen=True)
class Hold:
    name: str
    amount: int
    until: int


class Ledger:
    def __init__(self) -> None:
        # Both in the order in which the accounts were opened. No limit: not in `limits`.
        self.balances: dict[str, int] = {}
        self.limits: dict[str, int] = {}
        self.clock = 0
        # Every hold ever made that is not captured or released; the IDs are never reused.
        self.holds: dict[int, Hold] = {}
        self.made = 0                        # how many holds have ever been made

    def copy(self) -> "Ledger":
        other = Ledger()
        other.balances = self.balances.copy()
        other.limits = self.limits.copy()
        other.clock = self.clock
        other.holds = self.holds.copy()
        other.made = self.made
        return other

    def balance(self, name: str) -> int:
        if name not in self.balances:
            raise Refused("account")
        return self.balances[name]

    def live(self, hold: Hold) -> bool:
        return hold.until > self.clock

    def held(self, name: str) -> int:
        """The money of an account that live holds reserve."""
        return sum(h.amount for h in self.holds.values() if h.name == name and self.live(h))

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
            if self.balance(c.args[0]) != 0 or self.held(c.args[0]) != 0:
                # A live hold is a reason of its own, whatever the balance is.
                if self.held(c.args[0]) != 0:
                    raise Refused("holds")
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
            t = moment(c.args[0])
            if t < self.clock:
                raise Refused("time")
            self.clock = t
        elif c.verb == "hold":
            n = amount(c.args[1])
            until = moment(c.args[2])
            if until <= self.clock:
                raise Refused("time")
            self.balance(c.args[0])
            if n > self.free(c.args[0]):
                raise Refused("funds")
            self.made += 1
            self.holds[self.made] = Hold(c.args[0], n, until)
            return f"hold {self.made}"
        elif c.verb == "capture":
            hold = self.live_hold(amount(c.args[0]))
            self.balances[hold.name] -= hold.amount
            del self.holds[int(c.args[0])]
        elif c.verb == "release":
            del self.holds[self.live_id(amount(c.args[0]))]
        return "ok"

    def live_id(self, id: int) -> int:
        if id not in self.holds or not self.live(self.holds[id]):
            raise Refused("hold")
        return id

    def live_hold(self, id: int) -> Hold:
        return self.holds[self.live_id(id)]

    def transfer(self, source: str, target: str, n: int) -> None:
        self.balance(target)
        self.take(source, n)
        try:
            self.put(target, n)
        except Refused:
            self.balances[source] += n
            raise
