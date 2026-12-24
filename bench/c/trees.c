#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
typedef struct Node { struct Node *l, *r; } Node;
static Node *make(int d) {
  Node *n = malloc(sizeof *n);
  n->l = d ? make(d - 1) : NULL;
  n->r = d ? make(d - 1) : NULL;
  return n;
}
static int64_t count(Node *t) { return t ? 1 + count(t->l) + count(t->r) : 0; }
static void drop(Node *t) { if (t) { drop(t->l); drop(t->r); free(t); } }
int main(void) {
  int n = 20;
  Node *lng = make(n);
  for (int d = 4; d <= n; d += 4) {
    int64_t iters = 1 << (n - d + 4), c = 0;
    for (int64_t i = 0; i < iters; i++) { Node *t = make(d); c += count(t); drop(t); }
    printf("%ld trees of depth %d: %ld\n", iters, d, c);
  }
  printf("%ld\n", count(lng));
  drop(lng);
}
