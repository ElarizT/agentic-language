#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
static int64_t sieve(int64_t n) {
  bool *composite = calloc(n + 1, 1);
  int64_t count = 0;
  for (int64_t i = 2; i <= n; i++) {
    if (composite[i]) continue;
    count++;
    for (int64_t j = i * i; j <= n; j += i) composite[j] = true;
  }
  free(composite);
  return count;
}
int main(void) {
  int64_t total = 0;
  for (int r = 0; r < 5; r++) total += sieve(20000000 + r);
  printf("%ld\n", total);
}
