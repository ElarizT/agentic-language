"""What `show` and `table` print."""
from ledger import Ledger


def balances(ledger: Ledger) -> list[str]:
    names = list(ledger.balances)
    names = [x for x in names if ledger.balances[x] < 0] + [x for x in names if ledger.balances[x] >= 0]
    return [f"{name} {ledger.balances[name]}" for name in names]


def table(ledger: Ledger) -> list[str]:
    wide = max(map(len, ledger.balances), default=0)
    return [f"{name:<{wide}} {balance} {ledger.free(name)}" for name, balance in ledger.balances.items()]
