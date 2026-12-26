"""What `show` and `table` print."""
from ledger import Ledger


def balances(ledger: Ledger) -> list[str]:
    # The accounts below 0 first; the sort is stable, so the others keep the order of opening.
    rows = sorted(ledger.balances.items(), key=lambda row: row[1] >= 0)
    return [f"{name} {balance}" for name, balance in rows]


def table(ledger: Ledger) -> list[str]:
    wide = max(map(len, ledger.balances), default=0)
    return [f"{name:<{wide}} {balance} {ledger.free(name)}" for name, balance in ledger.balances.items()]
