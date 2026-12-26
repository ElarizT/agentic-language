"""What `show` and `table` print."""
from ledger import Ledger


def balances(ledger: Ledger) -> list[str]:
    """Those below 0 first."""
    return [f"{name} {balance}" for name, balance in sorted(ledger.balances.items(), key=lambda x: x[1] >= 0)]


def table(ledger: Ledger) -> list[str]:
    wide = max(map(len, ledger.balances), default=0)
    return [f"{name:<{wide}} {balance} {ledger.free(name)}" for name, balance in ledger.balances.items()]
