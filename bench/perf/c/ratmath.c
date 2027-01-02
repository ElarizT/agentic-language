#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define BASE 1000000000LL

typedef struct {
  int neg;
  int64_t limbs[16];
  int len;
} Big;

static Big big_norm(int neg, const int64_t *limbs, int len) {
  Big r;
  while (len > 0 && limbs[len - 1] == 0) len--;
  r.neg = neg && len > 0;
  r.len = len;
  if (len > 0) memcpy(r.limbs, limbs, (size_t)len * sizeof(int64_t));
  return r;
}

static Big big_int(int64_t n) {
  Big r = {0, {0}, 0};
  if (n == 0) return r;
  r.neg = n < 0;
  int64_t v = n < 0 ? -n : n;
  while (v > 0) {
    r.limbs[r.len++] = v % BASE;
    v /= BASE;
  }
  return r;
}

static Big big_add_abs(const Big *a, const Big *b) {
  int n = a->len > b->len ? a->len : b->len;
  int64_t out[16];
  int len = 0;
  int64_t carry = 0;
  for (int i = 0; i < n; i++) {
    int64_t av = i < a->len ? a->limbs[i] : 0;
    int64_t bv = i < b->len ? b->limbs[i] : 0;
    int64_t s = av + bv + carry;
    if (s >= BASE) {
      out[len++] = s - BASE;
      carry = 1;
    } else {
      out[len++] = s;
      carry = 0;
    }
  }
  if (carry > 0) out[len++] = carry;
  return big_norm(0, out, len);
}

static Big big_mul(const Big *a, const Big *b) {
  if (a->len == 0 || b->len == 0) return big_int(0);
  int64_t out[16] = {0};
  for (int i = 0; i < a->len; i++) {
    int64_t carry = 0;
    for (int j = 0; j < b->len; j++) {
      int64_t cur = out[i + j] + a->limbs[i] * b->limbs[j] + carry;
      out[i + j] = cur % BASE;
      carry = cur / BASE;
    }
    out[i + b->len] += carry;
  }
  return big_norm(a->neg != b->neg, out, a->len + b->len);
}

static Big big_trim(Big a, int max_limbs) {
  if (a.len <= max_limbs) return a;
  return big_norm(a.neg, a.limbs, max_limbs);
}

int main(void) {
  Big num = big_int(1);
  Big den = big_int(1);
  int64_t checksum = 0;
  for (int64_t k = 1; k < 150001; k++) {
    Big a = big_int(k * 7 + 3);
    Big b = big_int(k * 13 + 5);
    Big t1 = big_mul(&num, &b);
    Big t2 = big_mul(&den, &a);
    num = big_trim(big_add_abs(&t1, &t2), 6);
    den = big_trim(big_mul(&den, &b), 6);
    if (num.len > 0) {
      checksum = (checksum + num.limbs[0] + num.len) % 1000000007LL;
    }
  }
  int64_t top = num.len > 0 ? num.limbs[num.len - 1] : 0;
  printf("%d %lld %lld\n", num.len, (long long)top, (long long)checksum);
  return 0;
}
