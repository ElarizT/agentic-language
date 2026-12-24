import sys


def busiest(times: list[int], users: list[str], window: int) -> tuple[int, int]:
    """The most different users seen in any `window` seconds that end with an event, and the
    position in the log of the first event where that happens (-1 if there is none)."""
    n = len(times)
    if window < 0 or n == 0:
        # No event can see itself, so nothing is ever counted.
        return 0, -1
    # Sort the positions by time; events sharing a time are handled as one group, because
    # every event in a group sees exactly the same window.
    order = sorted(range(n), key=times.__getitem__)
    counts: dict[str, int] = {}
    distinct = 0
    best = 0
    where = -1
    left = 0  # first position in `order` still inside the window
    k = 0  # start of the current group of equal times
    while k < n:
        t = times[order[k]]
        e = k
        first = n
        while e < n and times[order[e]] == t:
            first = min(first, order[e])
            e += 1
        # Add the whole group (everything with time <= t that is not yet added).
        for p in range(k, e):
            u = users[order[p]]
            c = counts.get(u, 0)
            if c == 0:
                distinct += 1
            counts[u] = c + 1
        # Drop everything that is older than the window.
        lo = t - window
        while times[order[left]] < lo:
            u = users[order[left]]
            c = counts[u] - 1
            if c == 0:
                distinct -= 1
                del counts[u]
            else:
                counts[u] = c
            left += 1
        if distinct > best:
            best = distinct
            where = first
        elif distinct == best and distinct > 0:
            where = min(where, first)
        k = e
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
