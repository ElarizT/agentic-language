def main():
    n = 200000
    passes = 40
    xs = [0] * n
    seed = 1234567
    for i in range(n):
        seed = (seed * 1103515245 + 12345) % 2147483647
        xs[i] = (seed % 2001) - 1000

    acc = 0
    for p in range(passes):
        s = 0
        lo = xs[0]
        hi = xs[0]
        for i in range(1, n - 1):
            num = xs[i - 1] + 2 * xs[i] + xs[i + 1]
            # Truncate toward zero to match C and Oopsie integer division.
            v = int(num / 4) if num < 0 else num // 4
            xs[i] = v
            s += v
            if v < lo:
                lo = v
            if v > hi:
                hi = v
        acc += s + lo + hi + p
    print(f"{acc} {xs[n // 2]}")

if __name__ == "__main__":
    main()
