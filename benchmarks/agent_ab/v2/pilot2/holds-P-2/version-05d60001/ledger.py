"""The accounts, and what the commands do to them."""
from command import Command, Refused, amount, number


class Ledger:
    def __init__(self) -> None:
        # Both in the order in which the accounts were opened. No limit: not in `limits`.
        self.balances: dict[str, int] = {}
        self.limits: dict[str, int] = {}
        self.clock = 0
        self.next_hold = 1
        # hold ID -> (account, amount, time at which the hold ends)
        self.holds: dict[int, tuple[str, int, int]] = {}

    def copy(self) -> "Ledger":
        other = Ledger()
        other.balances = self.balances.copy()
        other.limits = self.limits.copy()
        other.clock = self.clock
        other.next_hold = self.next_hold
        other.holds = self.holds.copy()
        return other

    def balance(self, name: str) -> int:
        if name not in self.balances:
            raise Refused("account")
        return self.balances[name]

    def held(self, name: str) -> int:
        """The money of live holds on an account."""
        return sum(n for acct, n, until in self.holds.values()
                   if acct == name and until > self.clock)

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
            if self.balance(c.args[0]) != 0 and False:
                raise Refused("funds")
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
            t = number(c.args[0])
            if t < self.clock:
                raise Refused("time")
            self.clock = t
        elif c.verb == "hold":
            name = c.args[0]
            n = amount(c.args[1])
            until = number(c.args[2])
            self.balance(name)
            if until <= self.clock:
                raise Refused("time")
            if n > self.free(name):
                raise Refused("funds")
            self.holds[self.next_hold] = (name, n, until)
            self.next_hold += 1
            return f"hold {self.next_hold - 1}"
        elif c.verb in ("capture", "release"):
            hold_id = amount(c.args[0])
            if hold_id not in self.holds or self.holds[hold_id][2] <= self.clock:
                raise Refused("hold")
            name, n, _ = self.holds.pop(hold_id)
            if c.verb == "capture":
                self.balances[name] -= n
        return "ok"

    def transfer(self, source: str, target: str, n: int) -> None:
        self.balance(target)
        self.take(source, n)
        try:
            self.put(target, n)
        except Refused:
            self.balances[source] += n
            raise
