#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct {
  char key[32];
  int64_t count;
  int64_t total;
  int64_t peak;
  int used;
} Entry;

static uint64_t hash_str(const char *s, size_t n) {
  uint64_t h = 0xcbf29ce484222325ULL;
  for (size_t i = 0; i < n; i++) {
    h ^= (unsigned char)s[i];
    h *= 0x100000001b3ULL;
  }
  return h;
}

static int cmp_entry(const void *a, const void *b) {
  const Entry *x = a, *y = b;
  if (x->total != y->total) return x->total > y->total ? -1 : 1;
  return strcmp(x->key, y->key);
}

int main(void) {
  const char *regions[] = {"north", "south", "east", "west", "central", "metro"};
  const char *cats[] = {"books", "food", "tech", "home", "tools", "music", "games", "sport"};
  const int64_t n = 80000;

  char **rows = malloc((size_t)n * sizeof(char *));
  int64_t seed = 99;
  for (int64_t i = 0; i < n; i++) {
    seed = (seed * 48271) % 2147483647;
    const char *r = regions[seed % 6];
    seed = (seed * 48271) % 2147483647;
    const char *c = cats[seed % 8];
    seed = (seed * 48271) % 2147483647;
    int64_t amt = (seed % 500) + 1;
    int64_t qty = (i % 7) + 1;
    rows[i] = malloc(48);
    snprintf(rows[i], 48, "%s,%s,%lld,%lld", r, c, (long long)amt, (long long)qty);
  }

  const size_t cap = 256;
  Entry *tab = calloc(cap, sizeof(Entry));
  for (int64_t i = 0; i < n; i++) {
    const char *p = rows[i];
    const char *c1 = strchr(p, ',');
    const char *c2 = strchr(c1 + 1, ',');
    const char *c3 = strchr(c2 + 1, ',');
    int64_t amt = strtoll(c2 + 1, NULL, 10);
    int64_t qty = strtoll(c3 + 1, NULL, 10);
    int64_t val = amt * qty;
    if (val < 100) continue;

    char key[32];
    size_t l1 = (size_t)(c1 - p);
    size_t l2 = (size_t)(c2 - (c1 + 1));
    memcpy(key, p, l1);
    key[l1] = ':';
    memcpy(key + l1 + 1, c1 + 1, l2);
    size_t kl = l1 + 1 + l2;
    key[kl] = '\0';

    size_t slot = (size_t)(hash_str(key, kl) & (cap - 1));
    while (tab[slot].used && strcmp(tab[slot].key, key) != 0) {
      slot = (slot + 1) & (cap - 1);
    }
    if (!tab[slot].used) {
      tab[slot].used = 1;
      memcpy(tab[slot].key, key, kl + 1);
    }
    tab[slot].count++;
    tab[slot].total += val;
    if (val > tab[slot].peak) tab[slot].peak = val;
  }

  Entry groups[256];
  size_t ng = 0;
  for (size_t i = 0; i < cap; i++) {
    if (tab[i].used) groups[ng++] = tab[i];
  }
  qsort(groups, ng, sizeof(Entry), cmp_entry);
  printf("%zu %s %lld %lld %lld\n", ng, groups[0].key, (long long)groups[0].count, (long long)groups[0].total, (long long)groups[0].peak);

  for (int64_t i = 0; i < n; i++) free(rows[i]);
  free(rows);
  free(tab);
  return 0;
}
