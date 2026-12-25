"""The values."""
from change import Change, Refused


def apply(state: dict[str, str], batch: list[Change]) -> dict[str, str]:
    """The state after a batch. A key that isn't there can't be deleted."""
    new = state.copy()
    for c in batch:
        if c.value is not None:
            new[c.key] = c.value
        elif c.key in new:
            del new[c.key]
        else:
            raise Refused("key")
    return new


def rows(state: dict[str, str]) -> list[str]:
    """All values in the order of their keys, then a line with their number."""
    return [f"{key} = {state[key]}" for key in sorted(state)] + [f"{len(state)} keys"]
