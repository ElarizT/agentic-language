import sys


def busiest(times: list[int], users: list[str], window: int) -> tuple[int, int]:
    """The most different users seen in any `window` seconds that end with an event, and the
    position in the log of the first event where that happens (-1 if there is none)."""
    n = len(times)
    if n == 0 or window < 0:
        # With a negative window the interval [t - window, t] is empty, so nothing is seen.
        return 0, -1
    # Sort the positions by time. For each distinct time T, the events seen are those with
    # T - window <= time <= T; a sliding window over the sorted order gives their distinct count.
    order = sorted(range(n), key=times.__getitem__)
    count: dict[str, int] = {}
    distinct = 0
    lo = 0  # first sorted index still in the window
    hi = 0  # first sorted index not yet added
    count_at: dict[int, int] = {}
    k = 0
    while k < n:
        t = times[order[k]]
        while hi < n and times[order[hi]] <= t:
            u = users[order[hi]]
            c = count.get(u, 0)
            if c == 0:
                distinct += 1
            count[u] = c + 1
            hi += 1
        while times[order[lo]] < t - window:
            u = users[order[lo]]
            c = count[u] - 1
            if c == 0:
                del count[u]
                distinct -= 1
            else:
                count[u] = c
            lo += 1
        count_at[t] = distinct
        while k < n and times[order[k]] == t:
            k += 1

    best = 0
    where = -1
    for i in range(n):
        c = count_at[times[i]]
        if c > best:
            best = c
            where = i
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
