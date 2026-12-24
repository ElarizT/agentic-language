def build(n, seed):
    k = seed / (n * n)
    return [[k * (i - j) * (i + j) for j in range(n)] for i in range(n)]
def mul(a, b):
    n = len(a)
    c = []
    for ai in a:
        row = [0.0] * n
        for x, bk in zip(ai, b):
            row = [r + x * y for r, y in zip(row, bk)]
        c.append(row)
    return c
n = 1000
print("%.6f" % mul(build(n, 1.0), build(n, 2.0))[n // 2][n // 2])
