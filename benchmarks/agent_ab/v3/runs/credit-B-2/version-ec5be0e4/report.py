"""What `show` and `table` print."""
from ledger import Ledger


def balances(ledger: Ledger) -> list[str]:
    # Accounts below 0 first, then the others; in each group, in the order in which they were opened.
    items = sorted(ledger.balances.items(), key=lambda item: item[1] >= 0)
    return [f"{name} {balance}" for name, balance in items]


def table(ledger: Ledger) -> list[str]:
    wide = max(map(len, ledger.balances), default=0)
    return [f"{name:<{wide}} {balance} {ledger.free(name)}" for name, balance in ledger.balances.items()]
