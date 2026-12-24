#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
static double **build(int64_t n, double seed) {
  double **m = malloc(n * sizeof *m), k = seed / (double)(n * n);
  for (int64_t i = 0; i < n; i++) {
    m[i] = malloc(n * sizeof **m);
    for (int64_t j = 0; j < n; j++) m[i][j] = k * (double)(i - j) * (double)(i + j);
  }
  return m;
}
static double **mul(double **a, double **b, int64_t n) {
  double **c = malloc(n * sizeof *c);
  for (int64_t i = 0; i < n; i++) {
    double *restrict row = calloc(n, sizeof *row);
    for (int64_t k = 0; k < n; k++) {
      double x = a[i][k], *bk = b[k];
      for (int64_t j = 0; j < n; j++) row[j] += x * bk[j];
    }
    c[i] = row;
  }
  return c;
}
int main(void) {
  int64_t n = 1000;
  printf("%.6f\n", mul(build(n, 1), build(n, 2), n)[n / 2][n / 2]);
}
