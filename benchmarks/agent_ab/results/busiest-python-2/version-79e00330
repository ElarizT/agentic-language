import sys


def busiest(times: list[int], users: list[str], window: int) -> tuple[int, int]:
    """The most different users seen in any `window` seconds that end with an event, and the
    position in the log of the first event where that happens (-1 if there is none)."""
    n = len(times)
    if n == 0 or window < 0:
        # An event at time t only counts events at times in [t - window, t], which is
        # empty when window is negative, and there is no event at all when the log is empty.
        return 0, -1
    order = sorted(range(n), key=times.__getitem__)
    counts: dict[str, int] = {}
    distinct = 0
    # seen_at[i] = number of different users within the window ending at event i.
    seen_at = [0] * n
    left = 0
    k = 0
    while k < n:
        now = times[order[k]]
        end = k
        while end < n and times[order[end]] == now:
            user = users[order[end]]
            c = counts.get(user, 0)
            if c == 0:
                distinct += 1
            counts[user] = c + 1
            end += 1
        low = now - window
        while left < n and times[order[left]] < low:
            user = users[order[left]]
            c = counts[user] - 1
            if c == 0:
                distinct -= 1
                del counts[user]
            else:
                counts[user] = c
            left += 1
        for m in range(k, end):
            seen_at[order[m]] = distinct
        k = end
    best = max(seen_at)
    where = seen_at.index(best)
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
