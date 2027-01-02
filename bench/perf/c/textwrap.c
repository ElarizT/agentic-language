#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct { char *d; size_t len, cap; } Str;
static void s_init(Str *s) { s->d = NULL; s->len = 0; s->cap = 0; }
static void s_clear(Str *s) { s->len = 0; }
static void s_free(Str *s) { free(s->d); s->d = NULL; s->len = s->cap = 0; }
static void s_push(Str *s, const char *p, size_t n) {
  if (s->len + n + 1 > s->cap) {
    size_t nc = s->cap ? s->cap * 2 : 64;
    while (nc < s->len + n + 1) nc *= 2;
    s->d = realloc(s->d, nc);
    s->cap = nc;
  }
  memcpy(s->d + s->len, p, n);
  s->len += n;
  s->d[s->len] = '\0';
}

int main(void) {
  const char *vocab[] = {"alpha", "bravo", "charlie", "delta", "echo", "foxtrot", "golf", "hotel", "india", "juliet", "kilo", "lima", "mike", "november", "oscar", "papa"};
  const int64_t n_vocab = 16;
  int64_t seed = 42;
  int64_t total_lines = 0;
  int64_t total_chars = 0;
  int64_t hash = 0;

  Str raw, joined, line, upper;
  s_init(&raw); s_init(&joined); s_init(&line); s_init(&upper);

  for (int64_t p = 0; p < 2500; p++) {
    s_clear(&raw);
    s_push(&raw, "  ", 2);
    for (int64_t j = 0; j < 40; j++) {
      seed = (seed * 48271) % 2147483647;
      const char *w = vocab[seed % n_vocab];
      s_push(&raw, w, strlen(w));
      if (j < 39) s_push(&raw, " ", 1);
    }
    s_push(&raw, "  ", 2);

    // trim
    size_t a = 0, b = raw.len;
    while (a < b && raw.d[a] == ' ') a++;
    while (b > a && raw.d[b - 1] == ' ') b--;

    // split + transform + wrap
    s_clear(&joined);
    s_clear(&line);
    int64_t n_lines = 0;
    size_t pos = a;
    while (pos <= b) {
      size_t next = pos;
      while (next < b && raw.d[next] != ' ') next++;
      const char *wp = raw.d + pos;
      size_t wl = next - pos;
      if (p % 5 == 0) {
        s_clear(&upper);
        for (size_t i = 0; i < wl; i++) {
          char c = wp[i];
          if (c >= 'a' && c <= 'z') c = (char)(c - 32);
          s_push(&upper, &c, 1);
        }
        wp = upper.d;
      }
      if (line.len > 0 && line.len + 1 + wl > 60) {
        if (n_lines > 0) s_push(&joined, "\n", 1);
        s_push(&joined, line.d, line.len);
        n_lines++;
        s_clear(&line);
      }
      if (line.len > 0) s_push(&line, " ", 1);
      s_push(&line, wp, wl);
      if (next == b) break;
      pos = next + 1;
    }
    if (line.len > 0) {
      if (n_lines > 0) s_push(&joined, "\n", 1);
      s_push(&joined, line.d, line.len);
      n_lines++;
    }
    total_lines += n_lines;
    total_chars += (int64_t)joined.len;
    hash = (hash * 31 + (unsigned char)joined.d[0] + (unsigned char)joined.d[joined.len - 1]) % 1000000007;
  }

  printf("%lld %lld %lld\n", (long long)total_lines, (long long)total_chars, (long long)hash);
  s_free(&raw); s_free(&joined); s_free(&line); s_free(&upper);
  return 0;
}
