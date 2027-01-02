def make_rows(n: int):
    regions = ["north", "south", "east", "west", "central", "metro"]
    cats = ["books", "food", "tech", "home", "tools", "music", "games", "sport"]
    rows = []
    seed = 99
    for i in range(n):
        seed = (seed * 48271) % 2147483647
        r = regions[seed % 6]
        seed = (seed * 48271) % 2147483647
        c = cats[seed % 8]
        seed = (seed * 48271) % 2147483647
        amt = (seed % 500) + 1
        qty = (i % 7) + 1
        rows.append(f"{r},{c},{amt},{qty}")
    return rows


def main():
    rows = make_rows(80000)
    counts = {}
    totals = {}
    peaks = {}

    for row in rows:
        cols = row.split(",")
        amt = int(cols[2])
        qty = int(cols[3])
        val = amt * qty
        if val < 100:
            continue
        key = cols[0] + ":" + cols[1]
        counts[key] = counts.get(key, 0) + 1
        totals[key] = totals.get(key, 0) + val
        prev = peaks.get(key, 0)
        if val > prev:
            peaks[key] = val

    groups = [(k, c, totals[k], peaks[k]) for k, c in counts.items()]
    groups.sort(key=lambda g: g[0])
    groups.sort(key=lambda g: -g[2])
    g0 = groups[0]
    print(f"{len(groups)} {g0[0]} {g0[1]} {g0[2]} {g0[3]}")


if __name__ == "__main__":
    main()
