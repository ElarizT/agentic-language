import sys


def busiest(times: list[int], users: list[str], window: int) -> tuple[int, int]:
    """The most different users seen in any `window` seconds that end with an event, and the
    position in the log of the first event where that happens (-1 if there is none)."""
    order = sorted(range(len(times)), key=lambda i: times[i])
    best = 0
    where = -1
    seen: dict[str, int] = {}
    lo = hi = 0
    while hi < len(order):
        now = times[order[hi]]
        first = order[hi]
        while hi < len(order) and times[order[hi]] == now:
            user = users[order[hi]]
            seen[user] = seen.get(user, 0) + 1
            hi += 1
        while lo < hi and times[order[lo]] < now - window:
            user = users[order[lo]]
            seen[user] -= 1
            if seen[user] == 0:
                del seen[user]
            lo += 1
        if len(seen) > best or (len(seen) == best and best > 0 and first < where):
            best = len(seen)
            where = first
    return best, where


def main() -> None:
    """The first line is the window. Each other line is a time and a user."""
    lines = sys.stdin.read().split("\n")
    window = int(lines[0])
    times: list[int] = []
    users: list[str] = []
    for line in lines[1:]:
        if line == "":
            continue
        time, _, user = line.partition(" ")
        times.append(int(time))
        users.append(user)
    best, where = busiest(times, users, window)
    print(f"{best} {where}")


if __name__ == "__main__":
    main()
