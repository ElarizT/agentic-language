import sys


def busiest(times: list[int], users: list[str], window: int) -> tuple[int, int]:
    """The most different users seen in any `window` seconds that end with an event, and the
    position in the log of the first event where that happens (-1 if there is none)."""
    n = len(times)
    if n == 0 or window < 0:
        # A window [t - window, t] with a negative window is empty, so no event sees anyone.
        return 0, -1
    # Stable sort: events with equal times keep their log order, so the first event of
    # each group of equal times is the earliest log position in that group.
    order = sorted(range(n), key=lambda k: times[k])
    sorted_times = [times[k] for k in order]
    counts: dict[str, int] = {}
    distinct = 0
    lo = 0  # first sorted position still inside the window
    hi = 0  # sorted positions below hi have been added to the counts
    best = 0
    where = -1
    p = 0
    while p < n:
        t = sorted_times[p]
        q = p
        while q < n and sorted_times[q] == t:
            q += 1
        # Every event with time t sees the same set: all events with times in [t - window, t].
        while hi < q:
            user = users[order[hi]]
            c = counts.get(user, 0)
            if c == 0:
                distinct += 1
            counts[user] = c + 1
            hi += 1
        start = t - window
        while sorted_times[lo] < start:
            user = users[order[lo]]
            c = counts[user] - 1
            counts[user] = c
            if c == 0:
                distinct -= 1
            lo += 1
        first = order[p]
        if distinct > best:
            best = distinct
            where = first
        elif distinct == best and distinct > 0 and first < where:
            where = first
        p = q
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
