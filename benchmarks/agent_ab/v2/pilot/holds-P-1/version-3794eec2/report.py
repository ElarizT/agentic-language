"""What `show` and `table` print."""
from ledger import Ledger


def table(ledger: Ledger) -> list[str]:
    return [f"{name} {balance}" for name, balance in ledger.balances.items()]


def free_table(ledger: Ledger) -> list[str]:
    """What `table` prints: names padded to the longest, then balance and free money."""
    width = max((len(name) for name in ledger.balances), default=0)
    return [
        f"{name.ljust(width)} {ledger.balance(name)} {ledger.free(name)}"
        for name in ledger.balances
    ]
