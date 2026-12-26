"""What `show` and `table` print."""
from ledger import Ledger


def balances(ledger: Ledger) -> list[str]:
    items = list(ledger.balances.items())
    items = [x for x in items if x[1] < 0] + [x for x in items if x[1] >= 0]   # overdrawn first
    return [f"{name} {balance}" for name, balance in items]


def table(ledger: Ledger) -> list[str]:
    wide = max(map(len, ledger.balances), default=0)
    return [f"{name:<{wide}} {balance} {ledger.free(name)}" for name, balance in ledger.balances.items()]
