"""What `show` prints."""
from ledger import Ledger


def table(ledger: Ledger) -> list[str]:
    return [f"{name} {balance}" for name, balance in ledger.balances.items()]


def statement(ledger: Ledger) -> list[str]:
    """What `table` prints: name, balance and free money of each account."""
    width = max((len(name) for name in ledger.balances), default=0)
    return [
        f"{name.ljust(width)} {balance} {ledger.free(name)}"
        for name, balance in ledger.balances.items()
    ]
