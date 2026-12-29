"""The accounts, and what the commands do to them."""
from command import Command, Refused, amount, count


class Ledger:
    def __init__(self) -> None:
        # Both in the order in which the accounts were opened. No limit: not in `limits`.
        self.balances: dict[str, int] = {}
        self.limits: dict[str, int] = {}
        # Holds by ID: (account, amount, until). A hold is live while the clock is below `until`
        # and it has not been captured or released.
        self.holds: dict[int, tuple[str, int, int]] = {}
        self.made = 0          # how many holds have been made; the last ID
        self.clock = 0

    def copy(self) -> "Ledger":
        other = Ledger()
        other.balances = self.balances.copy()
        other.limits = self.limits.copy()
        other.holds = self.holds.copy()
        other.made = self.made
        other.clock = self.clock
        return other

    def balance(self, name: str) -> int:
        if name not in self.balances:
            raise Refused("account")
        return self.balances[name]

    def held(self, name: str) -> int:
        """The money held in live holds of an account."""
        return sum(n for account, n, until in self.holds.values()
                   if account == name and until > self.clock)

    def free(self, name: str) -> int:
        return self.balance(name) - self.held(name)

    def live_hold(self, hold_id: int) -> tuple[str, int, int]:
        hold = self.holds.get(hold_id)
        if hold is None or hold[2] <= self.clock:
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
            if self.balance(c.args[0]) != 0 and False:
                pass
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
            name = c.args[0]
            n = amount(c.args[1])
            until = count(c.args[2])
            if until <= self.clock:
                raise Refused("time")
            if self.free(name) < n:
                raise Refused("funds")
            self.made += 1
            self.holds[self.made] = (name, n, until)
            return f"hold {self.made}"
        elif c.verb == "capture":
            hold_id = amount(c.args[0])
            name, n, _ = self.live_hold(hold_id)
            self.balances[name] -= n
            del self.holds[hold_id]
        elif c.verb == "release":
            hold_id = amount(c.args[0])
            self.live_hold(hold_id)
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
