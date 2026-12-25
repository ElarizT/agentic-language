#!/usr/bin/env python3
"""Tables from results/*.json, for REPORT.md."""
import collections, json, os, statistics

HERE = os.path.dirname(os.path.abspath(__file__))


def get(name):
    f = f"{HERE}/results/{name}.json"
    return json.load(open(f)) if os.path.exists(f) else []


def runs(name):
    out = collections.defaultdict(list)
    for x in get(name):
        out[x["run"]].append(x)
    return out


def span(ns):
    ns = list(ns)
    return f"{min(ns)}" if min(ns) == max(ns) else f"{min(ns)}–{max(ns)}"


print("## known\n\n| Program | Seeds that find it | First seen after, median | Slowest | Example |\n|---|---|---|---|---|")
for run, xs in runs("known").items():
    first = [min((k["seconds"], k["after"], k["title"]) for k in x["kinds"] if k["judge"] == "broken") if any(k["judge"] == "broken" for k in x["kinds"]) else None for x in xs]
    got = [f for f in first if f]
    print(f"| `{run}` | {len(got)} of {len(xs)} | {statistics.median(f[0] for f in got):.1f} s | {max(f[0] for f in got):.1f} s | {collections.Counter(f[2] for f in got).most_common(1)[0][0]} |")
    print("   unclaimed broken per seed:", [sum(k["judge"] == "broken" and k["claim"] is None for k in x["kinds"]) for x in xs])

for name in ("first", "correct", "correct-extra", "controls", "controls-extra"):
    print(f"\n## {name}\n\n| Program | Kinds in one run | In all seeds together | New in each further seed | Outside of the claims | Not wanted | Claims cover (of commands) | Verdict | Never ran |\n|---|---|---|---|---|---|---|---|---|")
    for run, xs in runs(name).items():
        seen, more = set(), []
        for x in xs:
            ids = {k["id"] for k in x["kinds"]}
            more.append(len(ids - seen))
            seen |= ids
        bad = collections.Counter(k["judge"] for x in xs for k in x["kinds"] if k["judge"] != "wanted")
        cover = [f"{statistics.mean(c):.0%}" for c in zip(*(x["covers"] for x in xs))]
        print(f"| `{run}` | {span(len({k['id'] for k in x['kinds']}) for x in xs)} | {len(seen)} | {more[1:]} | {span(sum(k['claim'] is None for k in x['kinds']) for x in xs)} | {dict(bad) or 0} | {', '.join(cover)} | {dict(collections.Counter(x['verdict'] for x in xs))} | {span(len(x['unreached']) for x in xs)} | {span(x['tried'] for x in xs)} inputs {sorted({g for x in xs for g in x['gaps']})}")

print("\n## blind\n")
for run, xs in runs("blind").items():
    for x in xs:
        print(run, x["verdict"], len(x["kinds"]), "kinds;", *(f"{k}: {v}" for k, v in x["gaps"].items()), sep="\n   ")

for extra in ("", "-extra"):
    print(f"\n## planted{extra}\n\n| Task | Bugs that break what had to stay | Narrow claims catch | One claim for everything | Not noticed by the visible tests | Narrow claims catch | One claim for everything | Median time |\n|---|---|---|---|---|---|---|---|")
    total = collections.Counter()
    for t in ("desk", "leases", "orders", "holds", "stock", "intake"):
        bad = [x for x in get(f"planted-{t}{extra}") if x["breaks"]]
        if not bad:
            continue
        sil = [x for x in bad if x["silent"]]
        row = [len(bad), sum(x["scope"] is not None for x in bad), sum(x["blanket"] is not None for x in bad), len(sil), sum(x["scope"] is not None for x in sil), sum(x["blanket"] is not None for x in sil)]
        for i, n in enumerate(row):
            total[i] += n
        times = [x["scope"] for x in bad if x["scope"] is not None]
        print(f"| {t} | " + " | ".join(map(str, row)) + f" | {statistics.median(times):.1f} s |")
    print("| **All** | " + " | ".join(str(total[i]) for i in range(6)) + " | |")
    for t in ("desk", "leases", "orders", "holds", "stock", "intake"):
        for x in get(f"planted-{t}{extra}"):
            if x["breaks"] and x["scope"] is None:
                print(f"   missed {t} {x['at']} {x['what']} breaks {x['breaks']} of {x['of']}{' silent' if x['silent'] else ''}")
