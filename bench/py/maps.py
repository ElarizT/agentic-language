seen = {}
x = 1
for _ in range(5000000):
    x = (x * 48271) % 2147483647
    k = x % 500000
    seen[k] = seen.get(k, 0) + 1
print(len(seen), max(seen.values()), sum(k * v % 1000 for k, v in seen.items()))
