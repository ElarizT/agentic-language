"""What `show` prints."""
from ledger import Ledger


def table(ledger: Ledger) -> list[str]:
    return [f"{name} {balance}" for name, balance in ledger.balances.items()]


def listing(ledger: Ledger) -> list[str]:
    """What `table` prints: the balance and the free money of each account."""
    if not ledger.balances:
        return []
    width = max(len(name) for name in ledger.balances)
    return [f"{name:<{width}} {balance} {ledger.free(name)}"
            for name, balance in ledger.balances.items()]
