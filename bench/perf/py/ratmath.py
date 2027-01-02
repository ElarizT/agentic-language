BASE = 1000000000


def big_norm(neg: bool, limbs):
    out = list(limbs)
    while out and out[-1] == 0:
        out.pop()
    return (neg and len(out) > 0, out)


def big_int(n: int):
    if n == 0:
        return (False, [])
    neg = n < 0
    v = abs(n)
    limbs = []
    while v > 0:
        limbs.append(v % BASE)
        v //= BASE
    return (neg, limbs)


def big_add_abs(a, b):
    n = max(len(a), len(b))
    out = []
    carry = 0
    for i in range(n):
        av = a[i] if i < len(a) else 0
        bv = b[i] if i < len(b) else 0
        s = av + bv + carry
        if s >= BASE:
            out.append(s - BASE)
            carry = 1
        else:
            out.append(s)
            carry = 0
    if carry > 0:
        out.append(carry)
    return out


def big_mul(a, b):
    aneg, al = a
    bneg, bl = b
    if not al or not bl:
        return big_int(0)
    out = [0] * (len(al) + len(bl))
    for i in range(len(al)):
        carry = 0
        ai = al[i]
        for j in range(len(bl)):
            cur = out[i + j] + ai * bl[j] + carry
            out[i + j] = cur % BASE
            carry = cur // BASE
        out[i + len(bl)] += carry
    return big_norm(aneg != bneg, out)


def big_trim(a, max_limbs: int):
    neg, limbs = a
    if len(limbs) <= max_limbs:
        return a
    return big_norm(neg, limbs[:max_limbs])


def main():
    num = big_int(1)
    den = big_int(1)
    checksum = 0
    for k in range(1, 150001):
        a = big_int(k * 7 + 3)
        b = big_int(k * 13 + 5)
        t1 = big_mul(num, b)
        t2 = big_mul(den, a)
        num = big_trim(big_norm(False, big_add_abs(t1[1], t2[1])), 6)
        den = big_trim(big_mul(den, b), 6)
        if num[1]:
            checksum = (checksum + num[1][0] + len(num[1])) % 1000000007
    top = num[1][-1] if num[1] else 0
    print(f"{len(num[1])} {top} {checksum}")


if __name__ == "__main__":
    main()
