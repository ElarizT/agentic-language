"""The accounts, and what the commands do to them."""
from command import Command, Refused, amount, number


class Ledger:
    def __init__(self) -> None:
        # Both in the order in which the accounts were opened. No limit: not in `limits`.
        self.balances: dict[str, int] = {}
        self.limits: dict[str, int] = {}
        self.clock = 0
        # hold ID -> (account, amount, until). Ended holds are removed.
        self.holds: dict[int, tuple[str, int, int]] = {}
        self.next_hold = 1

    def copy(self) -> "Ledger":
        other = Ledger()
        other.balances = self.balances.copy()
        other.limits = self.limits.copy()
        other.clock = self.clock
        other.holds = self.holds.copy()
        other.next_hold = self.next_hold
        return other

    def live(self, name: str) -> bool:
        """Whether the account has a live hold."""
        return any(a == name and until > self.clock for a, _, until in self.holds.values())

    def held(self, name: str) -> int:
        """The money of the live holds of an account."""
        return sum(n for a, n, until in self.holds.values() if a == name and until > self.clock)

    def free(self, name: str) -> int:
        return self.balance(name) - self.held(name)

    def balance(self, name: str) -> int:
        if name not in self.balances:
            raise Refused("account")
        return self.balances[name]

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
            if self.live(c.args[0]):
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
            if n > self.free(c.args[0]):
                raise Refused("funds")
            hold_id = self.next_hold
            self.holds[hold_id] = (c.args[0], n, until)
            self.next_hold += 1
            return f"hold {hold_id}"
        elif c.verb == "capture":
            hold_id = amount(c.args[0])
            name, n, _ = self.live_hold(hold_id)
            del self.holds[hold_id]
            self.balances[name] -= n
        elif c.verb == "release":
            hold_id = amount(c.args[0])
            self.live_hold(hold_id)
            del self.holds[hold_id]
        return "ok"

    def live_hold(self, hold_id: int) -> tuple[str, int, int]:
        h = self.holds.get(hold_id)
        if h is None or h[2] <= self.clock:
            raise Refused("hold")
        return h

    def transfer(self, source: str, target: str, n: int) -> None:
        self.balance(target)
        self.take(source, n)
        try:
            self.put(target, n)
        except Refused:
            self.balances[source] += n
            raise
