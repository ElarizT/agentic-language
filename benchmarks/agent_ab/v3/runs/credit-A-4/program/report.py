"""What `show` and `table` print."""
from ledger import Ledger


def balances(ledger: Ledger) -> list[str]:
    # Below 0 first, then the others; each group in the order in which the accounts were opened.
    rows = sorted(ledger.balances.items(), key=lambda row: row[1] >= 0)
    return [f"{name} {balance}" for name, balance in rows]


def table(ledger: Ledger) -> list[str]:
    wide = max(map(len, ledger.balances), default=0)
    return [f"{name:<{wide}} {balance} {ledger.free(name)}" for name, balance in ledger.balances.items()]
