"""What `show` and `table` print."""
from ledger import Ledger


def balances(ledger: Ledger) -> list[str]:
    """The accounts in debt first, then the others; each in the order in which they were opened."""
    items = list(ledger.balances.items())
    items = [i for i in items if i[1] < 0] + [i for i in items if i[1] >= 0]
    return [f"{name} {balance}" for name, balance in items]


def table(ledger: Ledger) -> list[str]:
    wide = max(map(len, ledger.balances), default=0)
    return [f"{name:<{wide}} {balance} {ledger.free(name)}" for name, balance in ledger.balances.items()]
