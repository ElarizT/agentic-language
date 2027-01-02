#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

int main(void) {
  const int64_t n = 200000;
  const int64_t passes = 40;
  int64_t *xs = calloc((size_t)n, sizeof(int64_t));
  int64_t seed = 1234567;
  for (int64_t i = 0; i < n; i++) {
    seed = (seed * 1103515245 + 12345) % 2147483647;
    xs[i] = (seed % 2001) - 1000;
  }

  int64_t acc = 0;
  for (int64_t p = 0; p < passes; p++) {
    int64_t s = 0;
    int64_t lo = xs[0];
    int64_t hi = xs[0];
    for (int64_t i = 1; i < n - 1; i++) {
      int64_t v = (xs[i - 1] + 2 * xs[i] + xs[i + 1]) / 4;
      xs[i] = v;
      s += v;
      if (v < lo) lo = v;
      if (v > hi) hi = v;
    }
    acc += s + lo + hi + p;
  }
  printf("%lld %lld\n", (long long)acc, (long long)xs[n / 2]);
  free(xs);
  return 0;
}
