import sys


def busiest(times: list[int], users: list[str], window: int) -> tuple[int, int]:
    """The most different users seen in any `window` seconds that end with an event, and the
    position in the log of the first event where that happens (-1 if there is none)."""
    n = len(times)
    # A window with a negative length contains no events at all.
    if n == 0 or window < 0:
        return 0, -1
    # Events in time order; the sort is stable, so equal times keep log order.
    order = sorted(range(n), key=lambda k: times[k])
    counts: dict[str, int] = {}
    distinct = 0
    best = 0
    where = -1
    added = 0  # order[:added] have time <= the current end time
    removed = 0  # order[:removed] have time < the current start time
    start = 0
    while start < n:
        end_time = times[order[start]]
        group_end = start
        while group_end < n and times[order[group_end]] == end_time:
            group_end += 1
        group_first = order[start]  # smallest log position with this time
        # Add every event at or before end_time.
        while added < n and times[order[added]] <= end_time:
            user = users[order[added]]
            c = counts.get(user, 0)
            if c == 0:
                distinct += 1
            counts[user] = c + 1
            added += 1
        # Drop every event before end_time - window.
        low = end_time - window
        while removed < added and times[order[removed]] < low:
            user = users[order[removed]]
            c = counts[user] - 1
            if c == 0:
                distinct -= 1
                del counts[user]
            else:
                counts[user] = c
            removed += 1
        if distinct > best:
            best = distinct
            where = group_first
        elif distinct == best and best > 0 and group_first < where:
            where = group_first
        start = group_end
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
