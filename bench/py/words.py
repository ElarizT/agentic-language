def text(lines):
    out = []
    x = 7
    for _ in range(lines):
        for _ in range(10):
            x = (x * 48271) % 2147483647
            out.append(f"w{x % 20000} ")
        out.append("\n")
    return "".join(out)
t = text(200000)
counts = {}
for line in t.split("\n"):
    for w in line.strip().split(" "):
        if w == "":
            continue
        counts[w] = counts.get(w, 0) + 1
es = sorted(counts.items(), key=lambda e: "%.0f%s" % (10000000 - e[1], e[0]))
for w, n in es[:5]:
    print(w, n)
print(len(t), len(es))
