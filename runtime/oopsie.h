// Runtime for programs compiled by Oopsie. Included verbatim in the generated C,
// or split into R_DECL (header for generated code) + R_IMPL (cached runtime .o).
// Values are reference counted and never aliased while mutable, so there is no
// garbage collector and no cycle can form.
#define _GNU_SOURCE
#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdlib.h>
#include <string.h>
#ifndef R_DECL
#include <errno.h>
#include <pthread.h>
#include <setjmp.h>
#include <signal.h>
#include <stdio.h>
#include <time.h>
#include <unistd.h>
#endif

#define LIKELY(x) __builtin_expect(!!(x), 1)
#define UNLIKELY(x) __builtin_expect(!!(x), 0)
#define COLD __attribute__((noreturn, noinline, cold))
#define IL static inline __attribute__((always_inline))
#define FN static __attribute__((unused))
#define IMMORTAL ((int64_t)1 << 60)

#if defined(R_DECL)
#define R_PUB extern
#define R_EXT extern
#elif defined(R_IMPL)
#define R_PUB
#define R_EXT
#else
#define R_PUB static
#define R_EXT static __attribute__((unused))
#endif

#ifdef R_IMPL
extern const char *r_files[];
#elif !defined(R_DECL)
static const char *r_files[];
#endif

// ---- traps: bugs end the program with one line of JSON on stderr ----
#ifdef R_PAR // the program has loops that may run on several threads; see the end of this file
#define R_TLS __thread
enum { RS_OK, RS_BROKE, RS_FAILED, RS_TRAPPED, RS_DEEP, RS_QUIT };
typedef struct { int state; uint32_t line; const char *kind, *msg; void *err; } RRes;
#ifndef R_DECL
static R_TLS RRes *r_in; // the piece of a loop this thread is running
static R_TLS sigjmp_buf r_env;
#endif
#else
#define R_TLS
#endif

#ifdef R_DECL
COLD R_EXT void r_trap(uint32_t line, const char *kind, const char *msg);
COLD R_EXT void r_ovf(int64_t a, const char *op, int64_t b, uint32_t l);
COLD R_EXT void r_div0(int64_t a, const char *op, uint32_t l);
COLD R_EXT void r_oob(int64_t i, int64_t n, uint32_t l);
COLD R_EXT void r_oos(int64_t a, int64_t b, int64_t n, uint32_t l);
COLD R_EXT void r_neg_ovf(int64_t a, uint32_t l);
COLD R_EXT void r_shc_bad(int64_t b, uint32_t l);
COLD R_EXT void r_abs_ovf(int64_t a, uint32_t l);
R_EXT int64_t r_ipow(int64_t a, int64_t n, uint32_t l);
R_EXT int64_t r_toint(double x, uint32_t l);
#else
FN void r_json(FILE *f, const char *s, int64_t n) {
  fputc('"', f);
  for (int64_t i = 0; i < n; i++) {
    unsigned char c = s[i];
    if (c == '"' || c == '\\') fprintf(f, "\\%c", c);
    else if (c == '\n') fputs("\\n", f);
    else if (c < 32) fprintf(f, "\\u%04x", c);
    else fputc(c, f);
  }
  fputc('"', f);
}
COLD R_EXT void r_trap(uint32_t line, const char *kind, const char *msg) {
#ifdef R_PAR
  // An earlier piece may still trap first, so only take a note.
  if (r_in) { r_in->line = line; r_in->kind = kind; r_in->msg = strdup(msg); r_in->state = RS_TRAPPED; siglongjmp(r_env, 1); }
#endif
  fflush(stdout);
  fprintf(stderr, "{\"trap\":\"%s\",\"msg\":", kind);
  r_json(stderr, msg, strlen(msg));
  fprintf(stderr, ",\"at\":\"%s:%u\"}\n", r_files[line >> 22], line & 0x3fffff);
  exit(strcmp(kind, "hole") ? 4 : 3);
}
#define TRAPF(line, kind, ...) do { char b_[256]; snprintf(b_, sizeof b_, __VA_ARGS__); r_trap(line, kind, b_); } while (0)
COLD R_EXT void r_ovf(int64_t a, const char *op, int64_t b, uint32_t l) { TRAPF(l, "overflow", "%lld %s %lld does not fit in int", (long long)a, op, (long long)b); }
COLD R_EXT void r_div0(int64_t a, const char *op, uint32_t l) { TRAPF(l, "div_zero", "%lld %s 0", (long long)a, op); }
COLD R_EXT void r_oob(int64_t i, int64_t n, uint32_t l) { TRAPF(l, "index", "index %lld, length %lld", (long long)i, (long long)n); }
COLD R_EXT void r_oos(int64_t a, int64_t b, int64_t n, uint32_t l) { TRAPF(l, "range", "slice %lld..%lld, length %lld", (long long)a, (long long)b, (long long)n); }
COLD R_EXT void r_neg_ovf(int64_t a, uint32_t l) { TRAPF(l, "overflow", "-(%lld) does not fit in int", (long long)a); }
COLD R_EXT void r_shc_bad(int64_t b, uint32_t l) { TRAPF(l, "range", "shift by %lld", (long long)b); }
COLD R_EXT void r_abs_ovf(int64_t a, uint32_t l) { TRAPF(l, "overflow", "abs(%lld) does not fit in int", (long long)a); }
R_EXT int64_t r_ipow(int64_t a, int64_t n, uint32_t l) {
  int64_t a0 = a, n0 = n, r = 1;
  if (n < 0) TRAPF(l, "range", "pow with negative exponent %lld; use floats", (long long)n);
  while (n > 0) {
    if ((n & 1) && __builtin_mul_overflow(r, a, &r)) goto bad;
    n >>= 1;
    if (n > 0 && __builtin_mul_overflow(a, a, &a)) goto bad;
  }
  return r;
bad:
  TRAPF(l, "overflow", "pow(%lld, %lld) does not fit in int", (long long)a0, (long long)n0);
}
COLD static void r_toint_bad(double x, uint32_t l);
R_EXT int64_t r_toint(double x, uint32_t l) {
  if (!(x >= -9223372036854775808.0 && x < 9223372036854775808.0)) r_toint_bad(x, l);
  return (int64_t)x;
}
#endif

IL int64_t r_add(int64_t a, int64_t b, uint32_t l) { int64_t r; if (UNLIKELY(__builtin_add_overflow(a, b, &r))) r_ovf(a, "+", b, l); return r; }
IL int64_t r_sub(int64_t a, int64_t b, uint32_t l) { int64_t r; if (UNLIKELY(__builtin_sub_overflow(a, b, &r))) r_ovf(a, "-", b, l); return r; }
IL int64_t r_mul(int64_t a, int64_t b, uint32_t l) { int64_t r; if (UNLIKELY(__builtin_mul_overflow(a, b, &r))) r_ovf(a, "*", b, l); return r; }
IL int64_t r_div(int64_t a, int64_t b, uint32_t l) {
  if (UNLIKELY(b == 0)) r_div0(a, "/", l);
  if (UNLIKELY(b == -1)) { if (a == INT64_MIN) r_ovf(a, "/", b, l); return -a; }
  return a / b;
}
IL int64_t r_rem(int64_t a, int64_t b, uint32_t l) {
  if (UNLIKELY(b == 0)) r_div0(a, "%", l);
  return UNLIKELY(b == -1) ? 0 : a % b;
}
IL int64_t r_neg(int64_t a, uint32_t l) { if (UNLIKELY(a == INT64_MIN)) r_neg_ovf(a, l); return -a; }
IL int64_t r_shc(int64_t b, uint32_t l) { if (UNLIKELY((uint64_t)b > 63)) r_shc_bad(b, l); return b; }
IL int64_t r_shl(int64_t a, int64_t b, uint32_t l) { return (int64_t)((uint64_t)a << r_shc(b, l)); }
IL int64_t r_shr(int64_t a, int64_t b, uint32_t l) { return a >> r_shc(b, l); }
IL int64_t r_idx(int64_t i, int64_t n, uint32_t l) { if (UNLIKELY((uint64_t)i >= (uint64_t)n)) r_oob(i, n, l); return i; }
IL int64_t r_abs(int64_t a, uint32_t l) { if (UNLIKELY(a == INT64_MIN)) r_abs_ovf(a, l); return a < 0 ? -a : a; }
#define r_min(a, b) ({ __typeof__(a) a_ = (a), b_ = (b); b_ < a_ ? b_ : a_; })
#define r_max(a, b) ({ __typeof__(a) a_ = (a), b_ = (b); b_ > a_ ? b_ : a_; })

// ---- reference counts ----
#ifdef R_PAR
R_PUB int r_par; // set while a loop runs on several threads; only then are counts atomic
IL void r_inc(int64_t *rc) {
  if (LIKELY(!r_par)) ++*rc;
  else if (__atomic_load_n(rc, __ATOMIC_RELAXED) < IMMORTAL / 2) __atomic_fetch_add(rc, 1, __ATOMIC_RELAXED);
}
// True when that was the last reference.
IL bool r_dec(int64_t *rc) {
  if (LIKELY(!r_par)) return --*rc == 0;
  int64_t n = __atomic_load_n(rc, __ATOMIC_ACQUIRE);
  return n == 1 || (n < IMMORTAL / 2 && __atomic_fetch_sub(rc, 1, __ATOMIC_ACQ_REL) == 1);
}
#define R_SOLE(x) (LIKELY(!r_par) ? ((x)->rc == 1) : (__atomic_load_n(&(x)->rc, __ATOMIC_ACQUIRE) == 1))
#else
#define r_inc(rc) ((void)++*(rc))
#define r_dec(rc) (--*(rc) == 0)
#define R_SOLE(x) ((x)->rc == 1)
#endif

// ---- memory: small blocks come from per-size free lists ----
typedef void *__attribute__((may_alias)) RLink; // free-list links overlay dead objects
R_PUB R_TLS void *r_free_list[33];
R_PUB R_TLS char *r_bump, *r_bump_end;
#ifdef R_PAR
R_PUB R_TLS uint32_t r_freed[33];
#endif
#ifdef R_DECL
COLD R_EXT void r_oom(void);
#ifdef R_PAR
R_EXT void r_give(size_t c);
#endif
R_EXT void *r_refill(size_t c);
R_EXT void *r_grow(void *p, size_t used, size_t old, size_t want);
#else
COLD R_EXT void r_oom(void) { fputs("{\"trap\":\"memory\",\"msg\":\"out of memory\"}\n", stderr); exit(4); }
#ifdef R_PAR
// Blocks freed by one thread reach the others in batches. A batch is a free list whose
// first block also points to the next batch. Each thread keeps some for itself.
static R_TLS uint32_t r_kept[33];
static R_TLS void *r_keep[33];
static void *r_batch[33];
static pthread_mutex_t r_batch_lock = PTHREAD_MUTEX_INITIALIZER;
__attribute__((noinline)) R_EXT void r_give(size_t c) {
  RLink *b = r_free_list[c];
  r_free_list[c] = NULL;
  r_freed[c] = 0;
  if (r_kept[c] < 64) { r_kept[c]++; b[1] = r_keep[c]; r_keep[c] = b; return; }
  pthread_mutex_lock(&r_batch_lock);
  b[1] = r_batch[c];
  __atomic_store_n(&r_batch[c], b, __ATOMIC_RELAXED);
  pthread_mutex_unlock(&r_batch_lock);
}
#endif
__attribute__((noinline)) R_EXT void *r_refill(size_t c) {
#ifdef R_PAR
  if (r_keep[c]) {
    RLink *b = r_keep[c];
    r_kept[c]--;
    r_keep[c] = b[1];
    r_free_list[c] = *b;
    return b;
  }
  if (__atomic_load_n(&r_batch[c], __ATOMIC_RELAXED)) {
    pthread_mutex_lock(&r_batch_lock);
    RLink *b = r_batch[c];
    if (b) __atomic_store_n(&r_batch[c], b[1], __ATOMIC_RELAXED);
    pthread_mutex_unlock(&r_batch_lock);
    if (b) { r_free_list[c] = *b; return b; }
  }
#endif
  size_t n = c * 16;
  if ((size_t)(r_bump_end - r_bump) < n) {
    r_bump = malloc(1 << 18);
    if (!r_bump) r_oom();
    r_bump_end = r_bump + (1 << 18);
  }
  void *p = r_bump;
  r_bump += n;
  return p;
}
#endif
#ifdef R_PLAIN_ALLOC // for sanitizers
FN void *r_alloc(size_t n) { void *p = malloc(n); if (!p) r_oom(); return p; }
FN void r_free(void *p, size_t n) { (void)n; free(p); }
#else
IL void *r_alloc(size_t n) {
  size_t c = (n + 15) >> 4;
  if (LIKELY(c <= 32)) {
    void *p = r_free_list[c];
    if (LIKELY(p != NULL)) { r_free_list[c] = *(RLink *)p; return p; }
    return r_refill(c);
  }
  void *p = malloc(n);
  if (UNLIKELY(!p)) r_oom();
  return p;
}
IL void r_free(void *p, size_t n) {
  size_t c = (n + 15) >> 4;
  if (UNLIKELY(c > 32)) { free(p); return; }
  *(RLink *)p = r_free_list[c];
  r_free_list[c] = p;
#ifdef R_PAR
  if (UNLIKELY(r_par && ++r_freed[c] == 1024)) r_give(c);
#endif
}
#endif
#ifndef R_DECL
R_EXT void *r_grow(void *p, size_t used, size_t old, size_t want) {
  if (old > 512 && want > 512) {
    p = realloc(p, want);
    if (!p) r_oom();
    return p;
  }
  void *q = r_alloc(want);
  memcpy(q, p, used);
  r_free(p, old);
  return q;
}
#endif

// ---- strings: immutable text; appended in place when unshared ----
// Positions count characters, that is Unicode code points. A byte that is not part of UTF-8
// is a character of its own. `x` is the room for text << 2, | 1 once all of it is known to be
// ASCII. Or it is the address of marks | 2: positions were asked for in a long text that isn't.
typedef struct { int64_t rc, len; uint64_t x; char d[]; } RStr;
typedef struct { int64_t rc, len; uint64_t x; char d[1]; } RStr1;
typedef RStr *S;
#ifdef R_DECL
extern RStr1 r_empty_s;
R_EXT int64_t s_unmark(uint64_t x);
#else
R_PUB RStr1 r_empty_s = {IMMORTAL, 0, 1, {0}};
#endif
#define EMPTY_S ((S)&r_empty_s)
#define R_STEP 64
typedef struct {
  int64_t room, n, end, cap; // room for text, characters and bytes looked at, room for marks
  uint64_t last;             // the last place that was asked for: position << 32 | offset
  int64_t at[];              // the offset of every 64th character
} RMarks;
#define MARKS(x) ((RMarks *)((x) - 2))
#ifndef R_DECL
__attribute__((noinline)) R_EXT int64_t s_unmark(uint64_t x) { int64_t n = MARKS(x)->room; free(MARKS(x)); return n; }
#endif
IL S ret_S(S s) { r_inc(&s->rc); return s; }
IL void rel_S(S s) {
  if (r_dec(&s->rc)) r_free(s, sizeof(RStr) + (LIKELY(!(s->x & 2)) ? (int64_t)(s->x >> 2) : s_unmark(s->x)));
}
IL S s_new(int64_t n) { S s = r_alloc(sizeof(RStr) + n); s->rc = 1; s->len = n; s->x = (uint64_t)n << 2; return s; }
#ifdef R_DECL
R_EXT S s_make(const char *p, int64_t n);
R_EXT S s_cstr(const char *p);
R_EXT void r_fail_main(S err);
#else
R_EXT S s_make(const char *p, int64_t n) { if (!n) return EMPTY_S; S s = s_new(n); memcpy(s->d, p, n); return s; }
R_EXT S s_cstr(const char *p) { return s_make(p, strlen(p)); }
R_EXT void r_fail_main(S err) {
  fflush(stdout);
  fputs("{\"fail\":", stderr);
  r_json(stderr, err->d, err->len);
  fputs("}\n", stderr);
}
#endif

#ifdef R_PAR // several threads may look at one string for the first time
#define R_SEE(x) (LIKELY(!r_par) ? (x) : __atomic_load_n(&(x), __ATOMIC_ACQUIRE))
#define R_NOTE(x, old, new) (LIKELY(!r_par) ? ((x) = (new), true) : __atomic_compare_exchange_n(&(x), &(old), new, false, __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE))
#else
#define R_SEE(x) (x)
#define R_NOTE(x, old, new) ((x) = (new), true)
#endif
#ifdef R_DECL
extern RStr1 r_ascii_chr[128];
R_EXT bool s_scan(S s);
IL bool s_ascii(S s) { return LIKELY(R_SEE(s->x) & 1) || s_scan(s); }
R_EXT int64_t s_many(S s);
IL int64_t s_count(S s) { return LIKELY(R_SEE(s->x) & 1) ? s->len : s_many(s); }
R_EXT int64_t s_off(S s, int64_t i);
R_EXT int64_t s_pos(S s, int64_t at);
R_EXT void s_append(S *a, const char *p, int64_t n);
IL bool eq_S(S a, S b) { return a == b || (a->len == b->len && memcmp(a->d, b->d, a->len) == 0); }
R_EXT int cmp_S(S a, S b);
R_EXT void s_cut(S *a, int64_t n);
R_EXT S s_cat(S a, S b);
R_EXT int64_t s_find(S s, S n, int64_t from);
R_EXT S s_slice(S s, int64_t a, int64_t b, uint32_t l);
R_EXT S s_bslice(S s, int64_t a, int64_t b, uint32_t l);
IL int64_t s_byte(S s, int64_t i, uint32_t l) { return (unsigned char)s->d[r_idx(i, s->len, l)]; }
R_EXT int64_t s_char(S s, int64_t i, uint32_t l);
IL int64_t s_code(S s, int64_t i, uint32_t l) { return LIKELY(R_SEE(s->x) & 1) ? s_byte(s, i, l) : s_char(s, i, l); }
R_EXT S s_chr_slow(int64_t c, uint32_t l);
IL S s_chr(int64_t c, uint32_t l) { return LIKELY((uint64_t)c < 128) ? (S)&r_ascii_chr[c] : s_chr_slow(c, l); }
R_EXT S s_trim(S s);
R_EXT S s_case(S s, char lo, char hi);
R_EXT S s_replace(S s, S a, S b);
IL bool s_starts(S s, S p) { return s->len >= p->len && memcmp(s->d, p->d, p->len) == 0; }
IL bool s_ends(S s, S p) { return s->len >= p->len && memcmp(s->d + s->len - p->len, p->d, p->len) == 0; }
R_EXT bool s_parse_int(S s, int64_t *o);
R_EXT bool s_parse_float(S s, double *o);
R_EXT void fmt_I(S *o, int64_t x);
R_EXT void fmt_B(S *o, bool x);
R_EXT void fmt_F(S *o, double x);
R_EXT void fmt_S(S *o, S s);
#define LIT(o, s) s_append(o, s, sizeof(s) - 1)
R_EXT S s_fixed(double x, int64_t n, uint32_t l);
IL uint64_t hash_I(int64_t x) { uint64_t h = (uint64_t)x * 0x9e3779b97f4a7c15u; return h ^ (h >> 32); }
IL uint64_t hash_B(bool x) { return x; }
R_EXT uint64_t hash_S(S s);
COLD R_EXT void r_fill_bad(int64_t n, uint32_t l);
#else
// The code of the character that begins here; returns how many bytes it takes.
FN int s_decode(const char *p, int64_t n, uint32_t *c) {
  const unsigned char *b = (const unsigned char *)p;
  uint32_t x = *b, y;
  *c = x;
  if (x < 0x80) return 1;
  *c = 0xdc00 + x;
  int w = x < 0xc2 ? 1 : x < 0xe0 ? 2 : x < 0xf0 ? 3 : x < 0xf5 ? 4 : 1;
  if (w == 1 || w > n) return 1;
  y = x & (0xff >> (w + 1));
  for (int i = 1; i < w; i++) {
    if ((b[i] & 0xc0) != 0x80) return 1;
    y = y << 6 | (b[i] & 0x3f);
  }
  // Longer than needed, half of a surrogate pair, or past the last character.
  if (y < (w == 2 ? 0x80 : w == 3 ? 0x800 : 0x10000) || (y >= 0xd800 && y < 0xe000) || y > 0x10ffff) return 1;
  *c = y;
  return w;
}
FN bool s_plain(const char *p, int64_t n) {
  uint64_t w;
  for (; n >= 8; n -= 8, p += 8) { memcpy(&w, p, 8); if (w & 0x8080808080808080u) return false; }
  for (; n; n--) if (*p++ & 0x80) return false;
  return true;
}
R_EXT bool s_scan(S s) {
  uint64_t x = R_SEE(s->x);
  if (x & 3) return x & 1;
  if (!s_plain(s->d, s->len)) return false;
  (void)R_NOTE(s->x, x, x | 1);
  return true;
}
IL bool s_ascii(S s) { return LIKELY(R_SEE(s->x) & 1) || s_scan(s); }
FN RMarks *s_cover(RMarks *m, S s) {
  uint32_t c;
  while (m->end < s->len) {
    int64_t i = m->n / R_STEP;
    if (i >= m->cap) {
      m->cap = i * 2;
      m = realloc(m, sizeof(RMarks) + m->cap * sizeof(int64_t));
      if (!m) r_oom();
    }
    if (m->n % R_STEP == 0) m->at[i] = m->end;
    for (i = (i + 1) * R_STEP; m->n < i && m->end < s->len; m->n++) m->end += s_decode(s->d + m->end, s->len - m->end, &c);
  }
  return m;
}
FN RMarks *s_marks(S s) {
  uint64_t x = R_SEE(s->x);
  if (x & 2) return MARKS(x);
  int64_t cap = s->len / R_STEP + 1;
  RMarks *m = malloc(sizeof(RMarks) + cap * sizeof(int64_t));
  if (!m) r_oom();
  *m = (RMarks){.room = x >> 2, .cap = cap};
  m = s_cover(m, s);
  if (!R_NOTE(s->x, x, (uint64_t)m | 2)) { free(m); return MARKS(x); } // another thread was faster
  return m;
}
// Goes on from character `*k` at offset `at`: to position `to`, or to the character that holds the byte at `by`.
FN int64_t s_walk(S s, int64_t *k, int64_t at, int64_t to, int64_t by) {
  uint32_t c;
  while (*k < to && at < s->len) {
    int w = s_decode(s->d + at, s->len - at, &c);
    if (at + w > by) break;
    at += w;
    ++*k;
  }
  return at;
}
R_EXT int64_t s_many(S s) {
  if (s_ascii(s)) return s->len;
  if (s->len > R_STEP) return s_marks(s)->n;
  int64_t k = 0;
  s_walk(s, &k, 0, INT64_MAX, INT64_MAX);
  return k;
}
IL int64_t s_count(S s) { return LIKELY(R_SEE(s->x) & 1) ? s->len : s_many(s); }
FN int64_t s_seek(S s, int64_t *pos, int64_t to, int64_t by) {
  RMarks *m = NULL;
  int64_t k = 0, at = 0;
  if (s->len > R_STEP) {
    m = s_marks(s);
    int64_t lo = 0, hi = (m->n + R_STEP - 1) / R_STEP;
    if (by == INT64_MAX) lo = to / R_STEP < hi ? to / R_STEP : hi - 1;
    else while (hi - lo > 1) { int64_t mid = (lo + hi) / 2; if (m->at[mid] <= by) lo = mid; else hi = mid; }
    k = lo * R_STEP;
    at = m->at[lo];
    uint64_t l = R_SEE(m->last);
    int64_t lk = l >> 32, la = (uint32_t)l;
    if (lk > k && lk <= to && la <= by) { k = lk; at = la; }
  }
  at = s_walk(s, &k, at, to, by);
  if (m && at <= UINT32_MAX) {
#ifdef R_PAR
    __atomic_store_n(&m->last, (uint64_t)k << 32 | at, __ATOMIC_RELAXED);
#else
    m->last = (uint64_t)k << 32 | at;
#endif
  }
  *pos = k;
  return at;
}
// Where the character at position `i` begins, and the position of the character that holds the byte at `at`.
R_EXT int64_t s_off(S s, int64_t i) { int64_t k; return s_ascii(s) ? i : s_seek(s, &k, i, INT64_MAX); }
R_EXT int64_t s_pos(S s, int64_t at) { int64_t k; if (at < 0 || s_ascii(s)) return at; s_seek(s, &k, INT64_MAX, at); return k; }
__attribute__((noinline)) FN void s_more(S s, int64_t n) {
  int64_t old = s->len - n;
  if (s->x & 1) { if (!s_plain(s->d + old, n)) s->x ^= 1; return; }
  RMarks *m = MARKS(s->x);
  if ((s->d[old] & 0xc0) == 0x80) {
    // It may complete the last bytes, three at most, that were not a character yet.
    int64_t i = m->n > 4 ? (m->n - 4) / R_STEP : 0;
    m->n = i * R_STEP;
    m->end = m->at[i];
    m->last = 0;
  }
  s->x = (uint64_t)s_cover(m, s) | 2;
}
R_EXT void s_append(S *a, const char *p, int64_t n) {
  if (!n) return;
  S s = *a;
  int64_t len = s->len + n;
  uint64_t x = R_SEE(s->x);
  if (!R_SOLE(s)) {
    int64_t room = len + len / 2;
    if (room < 24) room = 24;
    S t = r_alloc(sizeof(RStr) + room);
    t->rc = 1; t->x = (uint64_t)room << 2 | ((x & 1) && s->len && s_plain(p, n));
    memcpy(t->d, s->d, s->len);
    memcpy(t->d + s->len, p, n); // `p` may point into `s`
    t->len = len;
    *a = t;
    rel_S(s);
    return;
  }
  int64_t room = UNLIKELY(x & 2) ? MARKS(x)->room : (int64_t)(x >> 2);
  if (len > room) {
    int64_t more = len * 2 + 8;
    // Appending a string to itself: the source moves with the buffer.
    bool self = p >= s->d && p < s->d + s->len;
    int64_t off = self ? p - s->d : 0;
    *a = s = r_grow(s, sizeof(RStr) + s->len, sizeof(RStr) + room, sizeof(RStr) + more);
    if (UNLIKELY(x & 2)) MARKS(x)->room = more; else s->x = (uint64_t)more << 2 | (x & 1);
    if (self) p = s->d + off;
  }
  memcpy(s->d + s->len, p, n);
  s->len = len;
  if (UNLIKELY(x & 3)) s_more(s, n);
}
IL bool eq_S(S a, S b) { return a == b || (a->len == b->len && memcmp(a->d, b->d, a->len) == 0); }
R_EXT int cmp_S(S a, S b) {
  int64_t n = a->len < b->len ? a->len : b->len;
  int c = memcmp(a->d, b->d, n);
  return c ? c : (a->len > b->len) - (a->len < b->len);
}
R_EXT void s_cut(S *a, int64_t n) { // back to the first n bytes
  S s = *a;
  if (s->len <= n) return;
  if (R_SOLE(s) && !(s->x & 2)) s->len = n;
  else { *a = s_make(s->d, n); rel_S(s); }
}
R_EXT S s_cat(S a, S b) {
  if (!a->len) return ret_S(b);
  if (!b->len) return ret_S(a);
  S s = s_new(a->len + b->len);
  if ((R_SEE(a->x) & 1) && (R_SEE(b->x) & 1)) s->x |= 1;
  memcpy(s->d, a->d, a->len);
  memcpy(s->d + a->len, b->d, b->len);
  return s;
}
R_EXT int64_t s_find(S s, S n, int64_t from) {
  if (!n->len) return from <= s->len ? from : -1;
  const char *p = s->d + from, *e = s->d + s->len;
  while (e - p >= n->len && (p = memchr(p, n->d[0], e - p - n->len + 1))) {
    if (memcmp(p, n->d, n->len) == 0) return p - s->d;
    p++;
  }
  return -1;
}
R_EXT S s_slice(S s, int64_t a, int64_t b, uint32_t l) {
  int64_t n = s_count(s);
  if (UNLIKELY(a < 0 || b < a || b > n)) r_oos(a, b, n, l);
  if (a == b) return EMPTY_S;
  if (a == 0 && b == n) return ret_S(s);
  bool plain = s_ascii(s);
  int64_t x = plain ? a : s_off(s, a);
  S t = s_make(s->d + x, (plain ? b : s_off(s, b)) - x);
  if (plain) t->x |= 1;
  return t;
}
R_EXT S s_bslice(S s, int64_t a, int64_t b, uint32_t l) {
  if (UNLIKELY(a < 0 || b < a || b > s->len)) r_oos(a, b, s->len, l);
  if (a == b) return EMPTY_S;
  if (a == 0 && b == s->len) return ret_S(s);
  S t = s_make(s->d + a, b - a);
  if (R_SEE(s->x) & 1) t->x |= 1;
  return t;
}
IL int64_t s_byte(S s, int64_t i, uint32_t l) { return (unsigned char)s->d[r_idx(i, s->len, l)]; }
R_EXT int64_t s_char(S s, int64_t i, uint32_t l) {
  uint32_t c;
  int64_t at = s_off(s, r_idx(i, s_count(s), l));
  s_decode(s->d + at, s->len - at, &c);
  return c;
}
IL int64_t s_code(S s, int64_t i, uint32_t l) { return LIKELY(R_SEE(s->x) & 1) ? s_byte(s, i, l) : s_char(s, i, l); }
FN int s_encode(int64_t c, char *b) {
  if (c < 0 || c > 0x10ffff) return 0;
  if (c < 0x80) { b[0] = c; return 1; }
  if (c >= 0xdc80 && c < 0xdd00) { b[0] = c - 0xdc00; return 1; } // a byte that is not part of UTF-8
  if (c >= 0xd800 && c < 0xe000) return 0;
  int w = c < 0x800 ? 2 : c < 0x10000 ? 3 : 4;
  for (int i = w - 1; i; i--, c >>= 6) b[i] = 0x80 | (c & 0x3f);
  b[0] = 0xf00 >> w | c;
  return w;
}
#define R_C1(c) {IMMORTAL, 1, (1u << 2) | 1, {(char)(c)}}
#define R_C8(c) R_C1(c), R_C1((c)+1), R_C1((c)+2), R_C1((c)+3), R_C1((c)+4), R_C1((c)+5), R_C1((c)+6), R_C1((c)+7)
#define R_C32(c) R_C8(c), R_C8((c)+8), R_C8((c)+16), R_C8((c)+24)
R_PUB RStr1 r_ascii_chr[128] = {
  R_C32(0), R_C32(32), R_C32(64), R_C32(96)
};
#undef R_C1
#undef R_C8
#undef R_C32
R_EXT S s_chr_slow(int64_t c, uint32_t l) {
  char b[4];
  int w = s_encode(c, b);
  if (UNLIKELY(!w)) TRAPF(l, "range", "chr(%lld) is not a character", (long long)c);
  return s_make(b, w);
}
IL S s_chr(int64_t c, uint32_t l) { return LIKELY((uint64_t)c < 128) ? (S)&r_ascii_chr[c] : s_chr_slow(c, l); }
FN bool s_ws(char c) { return c == ' ' || c == '\t' || c == '\n' || c == '\r'; }
R_EXT S s_trim(S s) {
  int64_t a = 0, b = s->len;
  while (a < b && s_ws(s->d[a])) a++;
  while (b > a && s_ws(s->d[b - 1])) b--;
  if (a == 0 && b == s->len) return ret_S(s);
  S t = s_make(s->d + a, b - a);
  if (a < b && (R_SEE(s->x) & 1)) t->x |= 1;
  return t;
}
R_EXT S s_case(S s, char lo, char hi) {
  if (!s->len) return EMPTY_S;
  S t = s_make(s->d, s->len);
  if (R_SEE(s->x) & 1) t->x |= 1;
  for (int64_t i = 0; i < t->len; i++) if (t->d[i] >= lo && t->d[i] <= hi) t->d[i] ^= 32;
  return t;
}
R_EXT S s_replace(S s, S a, S b) {
  if (!a->len) return ret_S(s);
  int64_t i = s_find(s, a, 0);
  if (i < 0) return ret_S(s);
  S o = EMPTY_S;
  int64_t at = 0;
  do {
    s_append(&o, s->d + at, i - at);
    s_append(&o, b->d, b->len);
    at = i + a->len;
  } while ((i = s_find(s, a, at)) >= 0);
  s_append(&o, s->d + at, s->len - at);
  return o;
}
IL bool s_starts(S s, S p) { return s->len >= p->len && memcmp(s->d, p->d, p->len) == 0; }
IL bool s_ends(S s, S p) { return s->len >= p->len && memcmp(s->d + s->len - p->len, p->d, p->len) == 0; }
R_EXT bool s_parse_int(S s, int64_t *o) {
  int64_t i = 0, r = 0;
  bool neg = false;
  if (s->len && (s->d[0] == '-' || s->d[0] == '+')) { neg = s->d[0] == '-'; i = 1; }
  if (i == s->len) return false;
  for (; i < s->len; i++) {
    int c = s->d[i] - '0';
    if (c < 0 || c > 9 || __builtin_mul_overflow(r, 10, &r) || __builtin_sub_overflow(r, c, &r)) return false;
  }
  if (!neg && r == INT64_MIN) return false;
  *o = neg ? r : -r;
  return true;
}
R_EXT bool s_parse_float(S s, double *o) {
  int64_t i = 0, n = 0, L = s->len;
  const char *d = s->d;
#define DIGITS ({ int64_t s_ = i; while (i < L && d[i] >= '0' && d[i] <= '9') i++; i - s_; })
  if (i < L && (d[i] == '-' || d[i] == '+')) i++;
  n = DIGITS;
  if (i < L && d[i] == '.') { i++; n += DIGITS; }
  if (!n) return false;
  if (i < L && (d[i] == 'e' || d[i] == 'E')) {
    i++;
    if (i < L && (d[i] == '-' || d[i] == '+')) i++;
    if (!DIGITS) return false;
  }
  if (i != L) return false;
  char small[64], *b = L < 64 ? small : malloc(L + 1);
  memcpy(b, d, L);
  b[L] = 0;
  *o = strtod(b, NULL);
  if (b != small) free(b);
  return true;
}

// ---- formatting ----
R_EXT void fmt_I(S *o, int64_t x) {
  char b[24], *p = b + 24;
  uint64_t u = x < 0 ? -(uint64_t)x : (uint64_t)x;
  do *--p = '0' + u % 10; while (u /= 10);
  if (x < 0) *--p = '-';
  s_append(o, p, b + 24 - p);
}
R_EXT void fmt_B(S *o, bool x) { s_append(o, x ? "true" : "false", x ? 4 : 5); }
R_EXT void fmt_F(S *o, double x) {
  char b[48], d[24], r[64];
  if (x != x) { s_append(o, "nan", 3); return; }
  if (isinf(x)) { s_append(o, x > 0 ? "inf" : "-inf", x > 0 ? 3 : 4); return; }
  if (x == (double)(int64_t)(fabs(x) < 1e15 ? x : 0.5) && !(x == 0 && signbit(x))) {
    fmt_I(o, (int64_t)x);
    s_append(o, ".0", 2);
    return;
  }
  for (int p = 14; p <= 16; p++) { snprintf(b, sizeof b, "%.*e", p, x); if (strtod(b, NULL) == x) break; }
  char *q = b;
  int n = 0, k = 0;
  if (*q == '-') { r[k++] = '-'; q++; }
  for (; *q != 'e'; q++) if (*q != '.') d[n++] = *q;
  int e = atoi(q + 1);
  while (n > 1 && d[n - 1] == '0') n--;
  if (e >= -5 && e < 16) {
    if (e < 0) {
      r[k++] = '0'; r[k++] = '.';
      for (int i = 0; i < -e - 1; i++) r[k++] = '0';
      for (int i = 0; i < n; i++) r[k++] = d[i];
    } else {
      for (int i = 0; i <= e; i++) r[k++] = i < n ? d[i] : '0';
      r[k++] = '.';
      if (n > e + 1) for (int i = e + 1; i < n; i++) r[k++] = d[i];
      else r[k++] = '0';
    }
  } else {
    r[k++] = d[0];
    if (n > 1) { r[k++] = '.'; for (int i = 1; i < n; i++) r[k++] = d[i]; }
    k += sprintf(r + k, "e%d", e);
  }
  s_append(o, r, k);
}
COLD static void r_toint_bad(double x, uint32_t l) {
  S s = EMPTY_S;
  fmt_F(&s, x);
  TRAPF(l, "overflow", "to_int(%.*s) does not fit in int", (int)s->len, s->d);
}
// Can it be told from other characters by looking at it? `value.rs` has the same list.
FN bool s_visible(uint32_t c) {
  if (c < 0x300) return (c >= 0x20 && c < 0x7f) || (c > 0xa0 && c != 0xad);
#define IN(lo, hi) (c >= lo && c <= hi)
  return !(IN(0x300, 0x36f) || IN(0x2000, 0x200f) || IN(0x2028, 0x202f) || IN(0x205f, 0x206f) || IN(0x20d0, 0x20ff) || c == 0x3000
    || IN(0xd800, 0xf8ff) || IN(0xfe00, 0xfe0f) || c == 0xfeff || IN(0xfff0, 0xffff) || c >= 0xe0000);
#undef IN
}
R_EXT void fmt_S(S *o, S s) {
  s_append(o, "\"", 1);
  int w;
  for (int64_t i = 0; i < s->len; i += w) {
    uint32_t c;
    char b[16];
    w = s_decode(s->d + i, s->len - i, &c);
    const char *e = c == '"' ? "\\\"" : c == '\\' ? "\\\\" : c == '\n' ? "\\n" : c == '\t' ? "\\t" : c == '\r' ? "\\r" : NULL;
    if (e) s_append(o, e, 2);
    else if (s_visible(c)) s_append(o, s->d + i, w);
    else if (w == 1) s_append(o, b, sprintf(b, "\\x%02x", (unsigned char)s->d[i]));
    else s_append(o, b, sprintf(b, "\\u{%x}", c));
  }
  s_append(o, "\"", 1);
}
#define LIT(o, s) s_append(o, s, sizeof(s) - 1)
R_EXT S s_fixed(double x, int64_t n, uint32_t l) {
  if (n < 0 || n > 100) TRAPF(l, "range", "fixed with %lld digits", (long long)n);
  S o = EMPTY_S;
  if (!isfinite(x)) { fmt_F(&o, x); return o; }
  char b[450];
  s_append(&o, b, snprintf(b, sizeof b, "%.*f", (int)n, x));
  return o;
}

// ---- hashing, equality and order of scalars ----
IL uint64_t hash_I(int64_t x) { uint64_t h = (uint64_t)x * 0x9e3779b97f4a7c15u; return h ^ (h >> 32); }
IL uint64_t hash_B(bool x) { return x; }
R_EXT uint64_t hash_S(S s) {
  uint64_t h = 0xcbf29ce484222325u ^ s->len, w;
  int64_t i = 0;
  for (; i + 8 <= s->len; i += 8) { memcpy(&w, s->d + i, 8); h = (h ^ w) * 0x9e3779b97f4a7c15u; h ^= h >> 29; }
  w = 0;
  if (i < s->len) memcpy(&w, s->d + i, s->len - i);
  h = (h ^ w) * 0x9e3779b97f4a7c15u;
  return h ^ (h >> 32);
}
COLD R_EXT void r_fill_bad(int64_t n, uint32_t l) { TRAPF(l, "range", "fill with %lld elements", (long long)n); }
#endif
#define eq_I(a, b) ((a) == (b))
#define eq_B(a, b) ((a) == (b))
#define eq_F(a, b) ((a) == (b))
#define lt_I(a, b) ((a) < (b))
#define lt_S(a, b) (cmp_S(a, b) < 0)
IL int64_t r_fkey(double x) { int64_t i; memcpy(&i, &x, 8); return i ^ (int64_t)((uint64_t)(i >> 63) >> 1); }
#define lt_F(a, b) (r_fkey(a) < r_fkey(b))
#define NOP(x) ((void)0)
#define ID(x) (x)

// ---- arrays ----
typedef struct { int64_t rc, len, cap; } RHdr;
#ifdef R_DECL
extern RHdr r_empty;
#else
R_PUB RHdr r_empty = {IMMORTAL, 0, 0};
#endif
#define ARR_TYPE(N, T) struct N##_ { int64_t rc, len, cap; T d[]; };
#define ARR(N, T, RET, REL) \
  IL N ret_##N(N a) { r_inc(&a->rc); return a; } \
  FN __attribute__((noinline)) void drop_##N(N a) { for (int64_t i = 0; i < a->len; i++) REL(a->d[i]); r_free(a, sizeof(*a) + a->cap * sizeof(T)); } \
  IL void rel_##N(N a) { if (r_dec(&a->rc)) drop_##N(a); } \
  FN N new_##N(int64_t cap) { \
    if (!cap) return (N)&r_empty; \
    if (UNLIKELY((uint64_t)cap > ((uint64_t)1 << 40) / sizeof(T))) r_oom(); \
    N a = r_alloc(sizeof(*a) + cap * sizeof(T)); a->rc = 1; a->len = 0; a->cap = cap; return a; } \
  FN __attribute__((noinline)) void copy_##N(N *p, int64_t cap) { N a = *p, b = new_##N(cap); for (int64_t i = 0; i < a->len; i++) b->d[i] = RET(a->d[i]); b->len = cap ? a->len : 0; *p = b; rel_##N(a); } \
  IL void uniq_##N(N *p) { if (UNLIKELY(!R_SOLE(*p)) && (*p)->len) copy_##N(p, (*p)->len); } \
  FN void room_##N(N *p, int64_t n) { \
    N a = *p; \
    int64_t want = a->len + n; \
    if (UNLIKELY(!R_SOLE(a))) { copy_##N(p, want < 4 ? 4 : want + want / 2); return; } \
    if (LIKELY(want <= a->cap)) return; \
    int64_t cap = want * 2; \
    *p = a = r_grow(a, sizeof(*a) + a->len * sizeof(T), sizeof(*a) + a->cap * sizeof(T), sizeof(*a) + cap * sizeof(T)); \
    a->cap = cap; } \
  IL void push_##N(N *p, T v) { N a = *p; if (UNLIKELY(!R_SOLE(a) || a->len == a->cap)) { room_##N(p, 1); a = *p; } a->d[a->len++] = v; } \
  FN void insert_##N(N *p, int64_t i, T v, uint32_t l) { \
    if (UNLIKELY(i < 0 || i > (*p)->len)) r_oob(i, (*p)->len, l); \
    room_##N(p, 1); N a = *p; memmove(a->d + i + 1, a->d + i, (a->len - i) * sizeof(T)); a->d[i] = v; a->len++; } \
  FN T remove_##N(N *p, int64_t i, uint32_t l) { \
    r_idx(i, (*p)->len, l); uniq_##N(p); N a = *p; T v = a->d[i]; memmove(a->d + i, a->d + i + 1, (a->len - i - 1) * sizeof(T)); a->len--; return v; } \
  IL void swap_##N(N *p, int64_t i, int64_t j, uint32_t l) { \
    r_idx(i, (*p)->len, l); r_idx(j, (*p)->len, l); uniq_##N(p); T t = (*p)->d[i]; (*p)->d[i] = (*p)->d[j]; (*p)->d[j] = t; } \
  FN void reverse_##N(N *p) { uniq_##N(p); N a = *p; for (int64_t i = 0, j = a->len - 1; i < j; i++, j--) { T t = a->d[i]; a->d[i] = a->d[j]; a->d[j] = t; } } \
  FN N slice_##N(N a, int64_t x, int64_t y, uint32_t l) { \
    if (UNLIKELY(x < 0 || y < x || y > a->len)) r_oos(x, y, a->len, l); \
    N b = new_##N(y - x); for (int64_t i = x; i < y; i++) b->d[i - x] = RET(a->d[i]); if (y > x) b->len = y - x; return b; } \
  FN void cut_##N(N *p, int64_t n) { /* back to the first n */ \
    N a = *p; if (a->len <= n) return; \
    if (R_SOLE(a)) { while (a->len > n) { a->len--; REL(a->d[a->len]); } } \
    else { *p = slice_##N(a, 0, n, 0); rel_##N(a); } } \
  FN void append_##N(N *p, N b) { \
    int64_t n = b->len; if (!n) return; \
    ret_##N(b); if (b == *p) { copy_##N(p, n * 2); } else room_##N(p, n); \
    N a = *p; for (int64_t i = 0; i < n; i++) a->d[a->len + i] = RET(b->d[i]); a->len += n; rel_##N(b); } \
  FN void join_##N(N *p, N b) { /* append_, but takes ownership of b */ \
    int64_t n = b->len; \
    if (!R_SOLE(b)) { append_##N(p, b); rel_##N(b); return; } \
    if (!(*p)->len) { rel_##N(*p); *p = b; return; } \
    room_##N(p, n); memcpy((*p)->d + (*p)->len, b->d, n * sizeof(T)); (*p)->len += n; r_free(b, sizeof(*b) + b->cap * sizeof(T)); } \
  FN N cat_##N(N a, N b) { N c = new_##N(a->len + b->len); append_##N(&c, a); append_##N(&c, b); return c; } \
  FN N fill_##N(int64_t n, T v, uint32_t l) { \
    if (n < 0 || n > (int64_t)1 << 31) r_fill_bad(n, l); \
    N a = new_##N(n); for (int64_t i = 0; i < n; i++) a->d[i] = RET(v); if (n) a->len = n; return a; }
#define ARR_EQ(N, T, EQ) \
  FN int64_t find_##N(N a, T v) { for (int64_t i = 0; i < a->len; i++) if (EQ(a->d[i], v)) return i; return -1; } \
  FN bool eq_##N(N a, N b) { if (a->len != b->len) return false; for (int64_t i = 0; i < a->len; i++) if (!EQ(a->d[i], b->d[i])) return false; return true; }

// Stable merge sort with insertion sort for short runs.
#define SORT(NAME, T, LT) \
  FN void NAME##_run(T *a, T *t, int64_t n) { \
    if (n <= 12) { for (int64_t i = 1; i < n; i++) { T v = a[i]; int64_t j = i; while (j > 0 && LT(v, a[j - 1])) { a[j] = a[j - 1]; j--; } a[j] = v; } return; } \
    int64_t m = n / 2; NAME##_run(a, t, m); NAME##_run(a + m, t, n - m); \
    if (!(LT(a[m], a[m - 1]))) return; \
    memcpy(t, a, m * sizeof(T)); \
    int64_t i = 0, j = m, k = 0; \
    while (i < m && j < n) { if (LT(a[j], t[i])) a[k++] = a[j++]; else a[k++] = t[i++]; } \
    while (i < m) a[k++] = t[i++]; } \
  FN void NAME(T *a, int64_t n) { if (n < 2) return; T *t = malloc((n / 2 + 1) * sizeof(T)); if (!t) r_oom(); NAME##_run(a, t, n); free(t); }

// ---- insertion-ordered hash maps ----
// Index entries hold 32 bits of hash beside the slot, so probes rarely touch keys.
// While an `attempt` may have to put a map back (`kept`), changes are made in place and `log` holds
// what they replaced. A log longer than a copy is no use: then the writer gets a copy.
#ifdef R_KEEP
#define KEPT(m) UNLIKELY((m)->kept)
#else
#define KEPT(m) false // no `attempt` of this program changes a map
#endif
#define MAP_TYPE(N, K, V) \
  typedef struct { K k; V v; bool live; } N##_ent; \
  typedef struct { int64_t s; N##_ent was; } N##_old; \
  struct N##_ { int64_t rc, len, used, cap, mask; uint32_t kept, logged; N##_ent *e; uint64_t *ix; N##_old *log; };
typedef struct { int64_t rc, len, used, cap, mask; uint32_t kept, logged; void *e; uint64_t *ix; void *log; } REmptyM;
#ifdef R_DECL
extern REmptyM r_empty_m;
#else
R_PUB REmptyM r_empty_m = {IMMORTAL, 0, 0, 0, -1, 0, 0, NULL, NULL, NULL};
#endif
#define MAP(N, K, V, HASH, EQK, RETK, RELK, RETV, RELV) \
  IL N ret_##N(N m) { r_inc(&m->rc); return m; } \
  FN __attribute__((noinline)) void drop_##N(N m) { \
    if (m->kept) { m->rc = 0; return; } /* an attempt may still need it, and frees it otherwise */ \
    for (int64_t i = 0; i < m->used; i++) if (m->e[i].live) { RELK(m->e[i].k); RELV(m->e[i].v); } \
    free(m->e); free(m->ix); free(m->log); r_free(m, sizeof(*m)); } \
  IL void rel_##N(N m) { if (r_dec(&m->rc)) drop_##N(m); } \
  FN N new_##N(void) { return (N)&r_empty_m; } \
  FN int64_t at_##N(N m, K k) { \
    if (!m->len) return -1; \
    uint64_t h = HASH(k); \
    for (uint64_t i = h & m->mask;; i = (i + 1) & m->mask) { \
      uint64_t x = m->ix[i]; \
      if (!x) return -1; \
      if ((x >> 32) == (h >> 32)) { int64_t s = (int64_t)(uint32_t)x - 1; if (m->e[s].live && EQK(m->e[s].k, k)) return s; } } } \
  FN void index_##N(N m) { \
    memset(m->ix, 0, (m->mask + 1) * 8); \
    for (int64_t s = 0; s < m->used; s++) { uint64_t h = HASH(m->e[s].k), i = h & m->mask; while (m->ix[i]) i = (i + 1) & m->mask; m->ix[i] = (h >> 32 << 32) | (uint32_t)(s + 1); } } \
  FN N fresh_##N(int64_t cap) { \
    N b = r_alloc(sizeof(*b)); b->rc = 1; b->len = b->used = 0; b->kept = b->logged = 0; b->cap = cap; b->mask = cap * 2 - 1; b->log = NULL; \
    b->e = malloc(cap * sizeof(N##_ent)); b->ix = malloc(cap * 16); if (!b->e || !b->ix) r_oom(); return b; } \
  FN __attribute__((noinline)) void copy_##N(N *p) { \
    N m = *p; int64_t cap = 8; while (cap < m->len + 1) cap *= 2; \
    N b = fresh_##N(cap); \
    for (int64_t i = 0; i < m->used; i++) if (m->e[i].live) { N##_ent *x = &b->e[b->used++]; x->k = RETK(m->e[i].k); x->v = RETV(m->e[i].v); x->live = true; } \
    b->len = b->used; index_##N(b); *p = b; rel_##N(m); } \
  FN __attribute__((noinline)) void own_##N(N *p) { if (!R_SOLE(*p) || (*p)->logged > (*p)->used / 2 + 8) copy_##N(p); } \
  IL void uniq_##N(N *p) { if (UNLIKELY(!R_SOLE(*p) || KEPT(*p))) own_##N(p); } \
  FN void note_##N(N m, int64_t s, bool had) { /* before a change to the entry s */ \
    int64_t n = m->logged++; \
    if (n < 8 ? !m->log : !(n & (n - 1))) { m->log = realloc(m->log, (n < 8 ? 8 : n * 2) * sizeof(N##_old)); if (!m->log) r_oom(); } \
    N##_ent *x = &m->e[s]; m->log[n].s = s; m->log[n].was.live = had; \
    if (had) { m->log[n].was.k = RETK(x->k); m->log[n].was.v = RETV(x->v); } } \
  FN __attribute__((noinline)) void grow_##N(N m) { \
    int64_t j = 0; for (int64_t i = 0; i < m->used; i++) if (m->e[i].live) m->e[j++] = m->e[i]; \
    m->used = j; \
    if (j * 2 > m->cap) { m->cap *= 2; m->mask = m->cap * 2 - 1; m->e = realloc(m->e, m->cap * sizeof(N##_ent)); free(m->ix); m->ix = malloc(m->cap * 16); if (!m->e || !m->ix) r_oom(); } \
    index_##N(m); } \
  FN V *slot_##N(N *p, K k, bool *had) { /* takes ownership of k */ \
    uniq_##N(p); N m = *p; \
    uint64_t h = HASH(k), hi = h >> 32, i = h & m->mask; \
    for (;; i = (i + 1) & m->mask) { \
      uint64_t x = m->ix[i]; \
      if (!x) break; \
      if ((x >> 32) == hi) { int64_t s = (int64_t)(uint32_t)x - 1; if (m->e[s].live && EQK(m->e[s].k, k)) { if (KEPT(m)) note_##N(m, s, true); RELK(k); *had = true; return &m->e[s].v; } } } \
    if (UNLIKELY(m->used == m->cap)) { if (KEPT(m)) { copy_##N(p); m = *p; } else grow_##N(m); i = h & m->mask; while (m->ix[i]) i = (i + 1) & m->mask; } \
    if (KEPT(m)) note_##N(m, m->used, false); \
    int64_t s = m->used++; m->ix[i] = (hi << 32) | (uint32_t)(s + 1); \
    m->e[s].k = k; m->e[s].live = true; m->len++; *had = false; return &m->e[s].v; } \
  FN void put_##N(N *p, K k, V v) { bool had; V *s = slot_##N(p, k, &had); if (had) { V o = *s; *s = v; RELV(o); } else *s = v; } \
  FN void tidy_##N(N m) { /* the log knows entries by their place */ \
    if (m->used > 16 && m->len * 2 < m->used && !m->kept) { int64_t j = 0; for (int64_t i = 0; i < m->used; i++) if (m->e[i].live) m->e[j++] = m->e[i]; m->used = j; index_##N(m); } } \
  FN void remove_##N(N *p, K k) { \
    if (at_##N(*p, k) < 0) return; \
    uniq_##N(p); N m = *p; int64_t s = at_##N(m, k); \
    if (KEPT(m)) note_##N(m, s, true); \
    m->e[s].live = false; m->len--; RELK(m->e[s].k); RELV(m->e[s].v); \
    tidy_##N(m); } \
  FN int64_t keep_##N(N m) { /* an attempt begins; returns what `undo_` and `done_` need */ \
    if (!R_SOLE(m)) { ret_##N(m); return -1; } /* it is copied before a change anyway */ \
    if (m->used == m->cap && !m->kept) grow_##N(m); \
    m->kept++; return m->logged; } \
  FN void undo_##N(N *p, N m, int64_t mark) { /* it has failed: *p is m again, as it was */ \
    N now = *p; \
    if (now != m) { *p = m; if (mark >= 0) ret_##N(m); } \
    if (now != m || mark < 0) rel_##N(now); \
    if (mark < 0) return; \
    m->kept--; \
    while (m->logged > mark) { \
      N##_old *o = &m->log[--m->logged]; N##_ent *x = &m->e[o->s]; \
      if (o->was.live) { \
        if (x->live) { RELK(x->k); RELV(x->v); } else m->len++; \
        *x = o->was; \
      } else { /* the last entry is new, and so is its place in the index */ \
        uint64_t h = HASH(x->k), i = h & m->mask, c = (h >> 32 << 32) | (uint32_t)(o->s + 1); \
        while (m->ix[i] != c) i = (i + 1) & m->mask; \
        m->ix[i] = 0; m->used--; m->len--; RELK(x->k); RELV(x->v); } } } \
  FN void done_##N(N m, int64_t mark) { /* it has succeeded */ \
    if (mark < 0) { rel_##N(m); return; } \
    if (--m->kept) return; \
    while (m->logged) { N##_old *o = &m->log[--m->logged]; if (o->was.live) { RELK(o->was.k); RELV(o->was.v); } } \
    if (!m->rc) drop_##N(m); else tidy_##N(m); }
#define MAP_EQ(N, EQV) \
  FN bool eq_##N(N a, N b) { \
    if (a->len != b->len) return false; \
    for (int64_t i = 0; i < a->used; i++) if (a->e[i].live) { int64_t s = at_##N(b, a->e[i].k); if (s < 0 || !EQV(a->e[i].v, b->e[s].v)) return false; } \
    return true; }

typedef struct { bool has; S v; } O_S;
typedef struct A_S_ *A_S;
ARR_TYPE(A_S, S)
ARR(A_S, S, ret_S, rel_S)

// ---- effects; writes inside `attempt` wait for it to succeed ----
#ifdef R_DECL
R_EXT void r_print(S s, bool err);
R_EXT O_S r_read_line(void);
R_EXT bool r_file_exists(S p);
R_EXT bool r_read_file(S p, S *out, S *why);
R_EXT bool r_write_file(S p, S d, S *why);
R_EXT bool r_append_file(S p, S d, S *why);
R_EXT bool r_remove_file(S p, S *why);
R_EXT void r_begin(void);
R_EXT void r_rollback(void);
R_EXT bool r_commit(S *why);
R_EXT A_S s_split(S s, S sep);
R_EXT S s_join(A_S a, S sep);
R_EXT A_S r_args(void);
R_EXT int64_t r_now_ms(void);
R_EXT int64_t r_rand_int(int64_t a, int64_t b, uint32_t l);
#ifdef R_LIST_DIR
R_EXT bool r_list_dir(S p, A_S *out, S *why);
#endif
#ifdef R_RUN_CMD
R_EXT bool r_run_cmd(A_S argv, S in, int64_t *code, S *out, S *err, S *why);
#endif
#else
typedef struct RFile { struct RFile *next; S path, data; } RFile; // data == NULL: removed
typedef struct ROut { struct ROut *next; S text; bool err; } ROut;
typedef struct RLine { struct RLine *next; S text; } RLine;
typedef struct RTx { struct RTx *up; RFile *files; ROut *out, **tail; RLine *lines; } RTx;
static RTx *r_tx;
static RLine *r_unread;
static int r_argc;
static char **r_argv;


#define R_ENUL (-1) // not an errno: C would cut the text at the null byte
FN S r_why(const char *op, S p, int e) {
  S m = EMPTY_S;
  s_append(&m, op, strlen(op)); LIT(&m, " ");
  s_append(&m, p->d, p->len); LIT(&m, ": ");
  const char *t = e == R_ENUL ? "a null byte is not allowed here" : strerror(e);
  s_append(&m, t, strlen(t));
  return m;
}
FN char *r_path(S p, char *b, size_t n) {
  if ((size_t)p->len >= n) { errno = ENAMETOOLONG; return NULL; }
  if (memchr(p->d, 0, p->len)) { errno = R_ENUL; return NULL; }
  memcpy(b, p->d, p->len);
  b[p->len] = 0;
  return b;
}
#define PATH(p) char b_[4096]; const char *path = r_path(p, b_, sizeof b_)
FN void r_print_raw(S s, bool err) {
  if (err) fflush(stdout);
  FILE *f = err ? stderr : stdout;
  fwrite(s->d, 1, s->len, f);
  fputc('\n', f);
}
R_EXT void r_print(S s, bool err) { // takes ownership
  if (!r_tx) { r_print_raw(s, err); rel_S(s); return; }
  ROut *o = malloc(sizeof *o);
  *o = (ROut){NULL, s, err};
  *r_tx->tail = o;
  r_tx->tail = &o->next;
}
R_EXT O_S r_read_line(void) {
  O_S r = {false, EMPTY_S};
  if (r_unread) {
    RLine *l = r_unread;
    r_unread = l->next;
    if (l->text) r = (O_S){true, l->text};
    free(l);
  } else {
    fflush(stdout);
    char *b = NULL;
    size_t cap = 0;
    ssize_t n = getline(&b, &cap, stdin);
    if (n >= 0) {
      if (n && b[n - 1] == '\n') n--;
      r = (O_S){true, s_make(b, n)};
    }
    free(b);
  }
  if (r_tx) {
    RLine *l = malloc(sizeof *l);
    *l = (RLine){r_tx->lines, r.has ? ret_S(r.v) : NULL};
    r_tx->lines = l;
  }
  return r;
}
FN bool r_read_raw(S p, S *out, S *why) {
  PATH(p);
  FILE *f = path ? fopen(path, "rb") : NULL;
  if (!f) { *why = r_why("read_file", p, errno); return false; }
  S o = EMPTY_S;
  char *b = malloc(1 << 16);
  size_t n;
  while ((n = fread(b, 1, 1 << 16, f)) > 0) s_append(&o, b, n);
  bool bad = ferror(f);
  int e = errno;
  free(b);
  fclose(f);
  if (bad) { rel_S(o); *why = r_why("read_file", p, e); return false; }
  *out = o;
  return true;
}
FN bool r_write_raw(S p, S d, const char *mode, const char *op, S *why) {
  PATH(p);
  FILE *f = path ? fopen(path, mode) : NULL;
  if (f && fwrite(d->d, 1, d->len, f) == (size_t)d->len && fclose(f) == 0) return true;
  *why = r_why(op, p, errno);
  return false;
}
FN bool r_exists_raw(S p) { PATH(p); return path && access(path, F_OK) == 0; }
FN bool r_remove_raw(S p, S *why) { PATH(p); if (path && unlink(path) == 0) return true; *why = r_why("remove_file", p, errno); return false; }
FN RFile *r_pending(S p) {
  for (RTx *t = r_tx; t; t = t->up) for (RFile *f = t->files; f; f = f->next) if (eq_S(f->path, p)) return f;
  return NULL;
}
FN void r_hold(RTx *t, S p, S d) { // takes ownership of d
  for (RFile *f = t->files; f; f = f->next) if (eq_S(f->path, p)) { if (f->data) rel_S(f->data); f->data = d; return; }
  RFile *f = malloc(sizeof *f);
  *f = (RFile){t->files, ret_S(p), d};
  t->files = f;
}
R_EXT bool r_file_exists(S p) { RFile *f = r_pending(p); return f ? f->data != NULL : r_exists_raw(p); }
R_EXT bool r_read_file(S p, S *out, S *why) {
  RFile *f = r_pending(p);
  if (!f) return r_read_raw(p, out, why);
  if (!f->data) { *why = r_why("read_file", p, ENOENT); return false; }
  *out = ret_S(f->data);
  return true;
}
R_EXT bool r_write_file(S p, S d, S *why) {
  if (!r_tx) return r_write_raw(p, d, "wb", "write_file", why);
  r_hold(r_tx, p, ret_S(d));
  return true;
}
R_EXT bool r_append_file(S p, S d, S *why) {
  if (!r_tx) return r_write_raw(p, d, "ab", "append_file", why);
  S cur = EMPTY_S;
  if (r_file_exists(p) && !r_read_file(p, &cur, why)) return false;
  s_append(&cur, d->d, d->len);
  r_hold(r_tx, p, cur);
  return true;
}
R_EXT bool r_remove_file(S p, S *why) {
  if (!r_tx) return r_remove_raw(p, why);
  if (!r_file_exists(p)) { *why = r_why("remove_file", p, ENOENT); return false; }
  r_hold(r_tx, p, NULL);
  return true;
}
R_EXT void r_begin(void) {
  RTx *t = malloc(sizeof *t);
  *t = (RTx){r_tx, NULL, NULL, NULL, NULL};
  t->tail = &t->out;
  r_tx = t;
}
FN void r_drop(RTx *t, bool unread) {
  while (t->files) { RFile *f = t->files; t->files = f->next; rel_S(f->path); if (f->data) rel_S(f->data); free(f); }
  while (t->out) { ROut *o = t->out; t->out = o->next; rel_S(o->text); free(o); }
  while (t->lines) {
    RLine *l = t->lines;
    t->lines = l->next;
    if (unread) { l->next = r_unread; r_unread = l; }
    else { if (l->text) rel_S(l->text); free(l); }
  }
  free(t);
}
R_EXT void r_rollback(void) { RTx *t = r_tx; r_tx = t->up; r_drop(t, true); }
// Publish the innermost attempt. On a refused write, files already written go back.
R_EXT bool r_commit(S *why) {
  RTx *t = r_tx, *up = t->up;
  r_tx = up;
  if (up) {
    for (RFile *f = t->files; f; f = f->next) r_hold(up, f->path, f->data ? ret_S(f->data) : NULL);
    if (t->out) { *up->tail = t->out; up->tail = t->tail; t->out = NULL; }
    if (t->lines) { RLine *l = t->lines; while (l->next) l = l->next; l->next = up->lines; up->lines = t->lines; t->lines = NULL; }
    r_drop(t, false);
    return true;
  }
  RFile *done = NULL;
  for (RFile *f = t->files; f; f = f->next) {
    S before = NULL, ignore = NULL;
    bool had = r_exists_raw(f->path);
    if (had && !r_read_raw(f->path, &before, &ignore)) { before = NULL; rel_S(ignore); }
    bool ok = f->data ? r_write_raw(f->path, f->data, "wb", "write_file", why) : !had || r_remove_raw(f->path, why);
    if (!ok) {
      if (before) rel_S(before);
      while (done) {
        RFile *d = done;
        done = d->next;
        ignore = NULL;
        if (!(d->data ? r_write_raw(d->path, d->data, "wb", "write_file", &ignore) : r_remove_raw(d->path, &ignore)) && ignore) rel_S(ignore);
        rel_S(d->path); if (d->data) rel_S(d->data);
        free(d);
      }
      r_drop(t, true);
      return false;
    }
    RFile *d = malloc(sizeof *d);
    *d = (RFile){done, ret_S(f->path), before};
    done = d;
  }
  while (done) { RFile *d = done; done = d->next; rel_S(d->path); if (d->data) rel_S(d->data); free(d); }
  for (ROut *o = t->out; o; o = o->next) r_print_raw(o->text, o->err);
  r_drop(t, false);
  return true;
}

R_EXT A_S s_split(S s, S sep) {
  A_S a = (A_S)&r_empty;
  bool plain = R_SEE(s->x) & 1;
  if (!sep->len) {
    if (plain) {
      if (s->len) room_A_S(&a, s->len);
      for (int64_t i = 0; i < s->len; i++) a->d[a->len++] = (S)&r_ascii_chr[(unsigned char)s->d[i]];
      return a;
    }
    uint32_t c;
    for (int64_t i = 0, w; i < s->len; i += w) {
      w = s_decode(s->d + i, s->len - i, &c);
      push_A_S(&a, w == 1 && (unsigned char)s->d[i] < 128 ? (S)&r_ascii_chr[(unsigned char)s->d[i]] : s_make(s->d + i, w));
    }
    return a;
  }
  int64_t at = 0, i;
  while ((i = s_find(s, sep, at)) >= 0) {
    S t = s_make(s->d + at, i - at);
    if (i > at && plain) t->x |= 1;
    push_A_S(&a, t);
    at = i + sep->len;
  }
  S t = s_make(s->d + at, s->len - at);
  if (s->len > at && plain) t->x |= 1;
  push_A_S(&a, t);
  return a;
}
R_EXT S s_join(A_S a, S sep) {
  int64_t n = 0;
  bool plain = a->len <= 1 || (R_SEE(sep->x) & 1);
  for (int64_t i = 0; i < a->len; i++) {
    n += a->d[i]->len + (i ? sep->len : 0);
    if (plain && !(R_SEE(a->d[i]->x) & 1)) plain = false;
  }
  if (!n) return EMPTY_S;
  S s = s_new(n);
  if (plain) s->x |= 1;
  char *p = s->d;
  for (int64_t i = 0; i < a->len; i++) {
    if (i) { memcpy(p, sep->d, sep->len); p += sep->len; }
    memcpy(p, a->d[i]->d, a->d[i]->len);
    p += a->d[i]->len;
  }
  return s;
}
R_EXT A_S r_args(void) {
  A_S a = (A_S)&r_empty;
  for (int i = 1; i < r_argc; i++) push_A_S(&a, s_cstr(r_argv[i]));
  return a;
}
R_EXT int64_t r_now_ms(void) { struct timespec t; clock_gettime(CLOCK_REALTIME, &t); return t.tv_sec * 1000 + t.tv_nsec / 1000000; }
R_EXT int64_t r_rand_int(int64_t a, int64_t b, uint32_t l) {
  static uint64_t x;
  if (a >= b) TRAPF(l, "range", "rand_int(%lld, %lld) has no values", (long long)a, (long long)b);
  if (!x) { FILE *f = fopen("/dev/urandom", "rb"); if (!f || fread(&x, 8, 1, f) != 1) x = r_now_ms(); if (f) fclose(f); }
  uint64_t z = (x += 0x9e3779b97f4a7c15u);
  z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9u;
  z = (z ^ (z >> 27)) * 0x94d049bb133111ebu;
  return (int64_t)((uint64_t)a + (z ^ (z >> 31)) % ((uint64_t)b - (uint64_t)a));
}
#define s_less(a, b) (cmp_S(a, b) < 0)
SORT(r_sort_names, S, s_less)

#ifdef R_LIST_DIR
#include <dirent.h>
R_EXT bool r_list_dir(S p, A_S *out, S *why) {
  PATH(p);
  DIR *d = path ? opendir(path) : NULL;
  if (!d) { *why = r_why("list_dir", p, errno); return false; }
  A_S a = (A_S)&r_empty;
  struct dirent *e;
  while ((e = readdir(d))) if (strcmp(e->d_name, ".") && strcmp(e->d_name, "..")) push_A_S(&a, s_cstr(e->d_name));
  closedir(d);
  int64_t dn = p->len && p->d[p->len - 1] == '/' ? p->len - 1 : p->len;
  // Oldest transaction first, so that the newest state of a file wins.
  int depth = 0;
  for (RTx *t = r_tx; t; t = t->up) depth++;
  while (depth--) {
    RTx *t = r_tx;
    for (int i = 0; i < depth; i++) t = t->up;
    for (RFile *f = t->files; f; f = f->next) {
      const char *q = memrchr(f->path->d, '/', f->path->len), *name = q ? q + 1 : f->path->d;
      int64_t fd = q ? q - f->path->d : 1, nl = f->path->d + f->path->len - name;
      if (fd != dn || memcmp(q ? f->path->d : ".", p->d, dn)) continue;
      for (int64_t i = 0; i < a->len; i++) if (a->d[i]->len == nl && !memcmp(a->d[i]->d, name, nl)) { rel_S(remove_A_S(&a, i, 0)); break; }
      if (f->data) push_A_S(&a, s_make(name, nl));
    }
  }
  if (a->len) r_sort_names(a->d, a->len);
  *out = a;
  return true;
}
#endif

#ifdef R_RUN_CMD
#include <fcntl.h>
#include <poll.h>
#include <sys/wait.h>
R_EXT bool r_run_cmd(A_S argv, S in, int64_t *code, S *out, S *err, S *why) {
  if (!argv->len) { *why = s_cstr("run_cmd: empty command"); return false; }
  for (int64_t k = 0; k < argv->len; k++) if (memchr(argv->d[k]->d, 0, argv->d[k]->len)) { *why = r_why("run_cmd", argv->d[0], R_ENUL); return false; }
  fflush(stdout);
  int pp[4][2], *i = pp[0], *o = pp[1], *e = pp[2], *x = pp[3];
  for (int k = 0; k < 4; k++) if (pipe2(pp[k], O_CLOEXEC)) {
    *why = r_why("run_cmd", argv->d[0], errno);
    while (k--) { close(pp[k][0]); close(pp[k][1]); }
    return false;
  }
  char **av = calloc(argv->len + 1, sizeof *av);
  for (int64_t k = 0; k < argv->len; k++) { av[k] = malloc(argv->d[k]->len + 1); memcpy(av[k], argv->d[k]->d, argv->d[k]->len); av[k][argv->d[k]->len] = 0; }
  pid_t pid = fork();
  if (pid == 0) {
    dup2(i[0], 0); dup2(o[1], 1); dup2(e[1], 2);
    execvp(av[0], av);
    int n = errno;
    if (write(x[1], &n, sizeof n)) {}
    _exit(127);
  }
  int fork_errno = errno;
  for (int64_t k = 0; k < argv->len; k++) free(av[k]);
  free(av);
  close(i[0]); close(o[1]); close(e[1]); close(x[1]);
  int bad = 0;
  if (pid < 0) bad = fork_errno;
  else if (read(x[0], &bad, sizeof bad) != sizeof bad) bad = 0;
  close(x[0]);
  if (bad) { close(i[1]); close(o[0]); close(e[0]); if (pid > 0) waitpid(pid, NULL, 0); *why = r_why("run_cmd", argv->d[0], bad); return false; }
  void (*old)(int) = signal(SIGPIPE, SIG_IGN);
  fcntl(i[1], F_SETFL, O_NONBLOCK);
  int64_t sent = 0;
  struct pollfd p[3] = {{o[0], POLLIN, 0}, {e[0], POLLIN, 0}, {i[1], POLLOUT, 0}};
  S got[2] = {EMPTY_S, EMPTY_S};
  char *b = malloc(1 << 16);
  while (p[0].fd >= 0 || p[1].fd >= 0 || p[2].fd >= 0) {
    if (p[2].fd >= 0 && sent == in->len) { close(i[1]); p[2].fd = -1; continue; }
    if (poll(p, 3, -1) < 0) break;
    if (p[2].fd >= 0 && p[2].revents) {
      ssize_t n = write(i[1], in->d + sent, in->len - sent);
      if (n > 0) sent += n;
      else if (n < 0 && errno != EAGAIN) sent = in->len;
    }
    for (int k = 0; k < 2; k++) if (p[k].fd >= 0 && p[k].revents) {
      ssize_t n = read(p[k].fd, b, 1 << 16);
      if (n > 0) s_append(&got[k], b, n);
      else { close(p[k].fd); p[k].fd = -1; }
    }
  }
  free(b);
  int st = 0;
  waitpid(pid, &st, 0);
  signal(SIGPIPE, old);
  *code = WIFEXITED(st) ? WEXITSTATUS(st) : 128 + WTERMSIG(st);
  *out = got[0];
  *err = got[1];
  return true;
}
#endif

#ifdef R_IMPL
extern void *r_main(void *);
#else
static void *r_main(void *);
#endif
static R_TLS char *r_stack_low; // bottom of this thread's stack
FN void r_segv(int sig, siginfo_t *i, void *u) {
  (void)sig; (void)u;
  static const char deep[] = "{\"trap\":\"depth\",\"msg\":\"recursion used up the stack\"}\n";
  static const char bug[] = "{\"error\":\"internal\",\"msg\":\"native code crashed; this is a bug in oopsie, not in the program. `oopsie run` without --native does not use it\"}\n";
  char *p = i->si_addr;
  bool d = p > r_stack_low - (1 << 20) && p < r_stack_low + (1 << 20);
#ifdef R_PAR
  if (d && r_in) { r_in->state = RS_DEEP; siglongjmp(r_env, 1); }
#endif
  // Overflow happens in generated code, practically never inside stdio itself.
  if (d) fflush(stdout);
  if (write(2, d ? deep : bug, d ? sizeof deep - 1 : sizeof bug - 1)) {}
  _exit(d ? 4 : 70);
}
FN void r_guard(void) {
#ifndef R_PLAIN_ALLOC // ASan installs its own
  stack_t ss = {.ss_sp = malloc(1 << 16), .ss_size = 1 << 16};
  sigaltstack(&ss, NULL);
  pthread_attr_t at;
  size_t size;
  void *low = NULL;
  if (!pthread_getattr_np(pthread_self(), &at)) pthread_attr_getstack(&at, &low, &size);
  r_stack_low = low;
  struct sigaction sa = {.sa_sigaction = r_segv, .sa_flags = SA_ONSTACK | SA_SIGINFO};
  sigaction(SIGSEGV, &sa, NULL);
#endif
}
FN void *r_thread(void *a) { r_guard(); return r_main(a); }
#endif

#ifdef __clang__
#define R_KNOW(x) __builtin_assume(x)
#else
#define R_KNOW(x) do { if (!(x)) __builtin_unreachable(); } while (0)
#endif

#ifdef R_PAR
// ---- loops on several threads ----
// The loop starts in place and times itself. If enough work is left, the rest is cut
// into pieces that threads take in order. Each piece changes only its own results, and
// the program's thread adds them up in order. When a piece traps, fails or breaks,
// earlier ones still finish and later ones are dropped, so the first event wins, as if
// the loop had run in order.
#ifndef R_WORTH
#define R_WORTH 200000 // nanoseconds of remaining work that justify waking the threads
#endif
typedef int (*RFn)(void *ctx, int64_t at, int64_t end, void *res, S *err);
typedef struct { int64_t wait, back, bad; double each; } RSite;
typedef struct { int64_t from; int64_t t0; } RProbe;
R_PUB int r_stopping;    // a piece ended early
#ifdef R_DECL
R_EXT int64_t r_cut(int64_t k);
R_EXT void r_quit(void);
R_EXT int64_t r_first_slow(RProbe *p, RSite *s, int64_t at, int64_t end);
R_EXT int64_t r_step(RProbe *p, RSite *s, int64_t at, int64_t end);
R_EXT void *r_run(RFn fn, void *ctx, size_t size, int64_t at, int64_t end, int64_t *n);
COLD R_EXT void r_replay(RRes *r);
#define R_POLL() do { if (UNLIKELY(__atomic_load_n(&r_stopping, __ATOMIC_RELAXED))) r_quit(); } while (0)
IL int64_t r_span(int64_t at, int64_t end) { return (int64_t)((uint64_t)end - (uint64_t)at); }
IL int64_t r_strip(int64_t at, int64_t end) { R_POLL(); return (uint64_t)end - (uint64_t)at > 4096 ? at + 4096 : end; }
IL int64_t r_first(RProbe *p, RSite *s, int64_t at, int64_t end, int64_t min) {
  if (LIKELY(r_span(at, end) < (R_WORTH ? min : 2))) return end;
  if (LIKELY(s->wait > 0)) { s->wait--; return end; }
  return r_first_slow(p, s, at, end);
}
#else
#include <sched.h>
#define R_STACK ((size_t)1 << 28)
static struct {
  pthread_mutex_t lock;
  pthread_cond_t go, done;
  int threads, busy; // how many there are besides the program's own, and how many are at work
  bool open;
  uint64_t gen;
  RFn fn;
  void *ctx;
  char *res;
  size_t size;
  int64_t from, to, n, next;
} r_job = {PTHREAD_MUTEX_INITIALIZER, PTHREAD_COND_INITIALIZER, PTHREAD_COND_INITIALIZER, -1};
static int64_t r_limit;   // the first one that did
static R_TLS int64_t r_piece;

IL int64_t r_ns(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000000000 + t.tv_nsec; }
R_EXT int64_t r_cut(int64_t k) { return r_job.from + (int64_t)((__int128)(r_job.to - r_job.from) * k / r_job.n); }
R_EXT __attribute__((noinline)) void r_quit(void) {
  if (r_in && r_piece > __atomic_load_n(&r_limit, __ATOMIC_RELAXED)) { r_in->state = RS_QUIT; siglongjmp(r_env, 1); }
}
// Lets a piece that no longer matters stop, even inside an endless loop.
#define R_POLL() do { if (UNLIKELY(__atomic_load_n(&r_stopping, __ATOMIC_RELAXED))) r_quit(); } while (0)
// Negative when the range has more than 2^63 steps; such loops just run in order.
IL int64_t r_span(int64_t at, int64_t end) { return (int64_t)((uint64_t)end - (uint64_t)at); }
// For at < end.
IL int64_t r_strip(int64_t at, int64_t end) { R_POLL(); return (uint64_t)end - (uint64_t)at > 4096 ? at + 4096 : end; }
FN __attribute__((noinline)) void r_one(RRes *r, int64_t at, int64_t end) {
  r_in = r;
  if (!sigsetjmp(r_env, 0)) r->state = r_job.fn(r_job.ctx, at, end, r, (S *)&r->err);
  r_in = NULL;
}
FN void r_pieces(void) {
  int64_t g, n = r_job.n, t = r_job.threads + 1;
  // Pieces start in order, so the first unfinished one always has a thread. Test builds
  // turn every group of `t` around, which keeps that true and brings out wrong orders.
  int64_t top = R_WORTH ? n : (n + t - 1) / t * t;
  while ((g = __atomic_fetch_add(&r_job.next, 1, __ATOMIC_RELAXED)) < top) {
    int64_t k = R_WORTH ? g : g / t * t + t - 1 - g % t;
    if (k >= n || k >= __atomic_load_n(&r_limit, __ATOMIC_RELAXED)) continue;
    RRes *r = (RRes *)(r_job.res + k * r_job.size);
    r_piece = k;
    r_one(r, r_cut(k), r_cut(k + 1));
    if (r->state != RS_OK) {
      int64_t l = __atomic_load_n(&r_limit, __ATOMIC_RELAXED);
      while (k < l && !__atomic_compare_exchange_n(&r_limit, &l, k, false, __ATOMIC_RELAXED, __ATOMIC_RELAXED)) {}
      __atomic_store_n(&r_stopping, 1, __ATOMIC_RELAXED);
    }
  }
}
FN void *r_worker(void *a) {
  uint64_t seen = 0;
  r_guard();
  pthread_mutex_lock(&r_job.lock);
  for (;;) {
    while (!r_job.open || r_job.gen == seen) pthread_cond_wait(&r_job.go, &r_job.lock);
    seen = r_job.gen;
    r_job.busy++;
    pthread_mutex_unlock(&r_job.lock);
    r_pieces();
    pthread_mutex_lock(&r_job.lock);
    if (--r_job.busy == 0) pthread_cond_signal(&r_job.done);
  }
  return a;
}
// Threads to use, the program's own included. OOPSIE_THREADS overrides the count.
FN int r_threads(void) {
  if (r_job.threads < 0) {
    cpu_set_t c;
    const char *e = getenv("OOPSIE_THREADS");
    int n = e ? atoi(e) : sched_getaffinity(0, sizeof c, &c) ? 1 : CPU_COUNT(&c);
    // A container may be allowed less than it sees.
    FILE *f = e ? NULL : fopen("/sys/fs/cgroup/cpu.max", "r");
    long quota, period;
    if (f && fscanf(f, "%ld %ld", &quota, &period) == 2 && period > 0 && quota / period < n) n = quota < period ? 1 : quota / period;
    if (f) fclose(f);
    r_job.threads = n < 1 ? 0 : n > 64 ? 63 : n - 1;
    if (r_job.threads) {
      pthread_attr_t at;
      pthread_t th;
      pthread_attr_init(&at);
      pthread_attr_setstacksize(&at, R_STACK);
      pthread_attr_setdetachstate(&at, PTHREAD_CREATE_DETACHED);
      int made = 0;
      while (made < r_job.threads && !pthread_create(&th, &at, r_worker, NULL)) made++;
      r_job.threads = made;
    }
  }
  return r_job.threads + 1;
}
// Up to where the loop should run before asking again; `at` itself to split it now.
R_EXT __attribute__((noinline)) int64_t r_first_slow(RProbe *p, RSite *s, int64_t at, int64_t end) {
  if (r_par) return r_strip(at, end);
  p->from = at;
  p->t0 = r_ns();
  return s->each * (end - at) >= 2 * R_WORTH && s->each > 0 ? at : at + 1;
}
IL int64_t r_first(RProbe *p, RSite *s, int64_t at, int64_t end, int64_t min) {
  if (LIKELY(r_span(at, end) < (R_WORTH ? min : 2))) return end;
  if (LIKELY(s->wait > 0)) { s->wait--; return end; }
  return r_first_slow(p, s, at, end);
}
R_EXT __attribute__((noinline)) int64_t r_step(RProbe *p, RSite *s, int64_t at, int64_t end) {
  if (r_par) return r_strip(at, end);
  int64_t done = at - p->from, left = end - at;
  if (left < 2) return end;
  if (done) {
    double t = r_ns() - p->t0;
    s->each = t / done;
    if (R_WORTH && s->each * left < R_WORTH) {
      // Not worth it, and probably not next time either.
      s->each = 0;
      s->back = s->back < 4095 ? s->back * 2 + 1 : 4095;
      s->wait = s->back;
      return end;
    }
    if (R_WORTH && t < 10000 && done < left) return at + done;
    s->back = 0;
  }
  if (r_threads() < 2) { s->wait = INT64_MAX; return end; }
  return at;
}
// Runs at..end in `*n` pieces and returns their results, `size` bytes each.
R_EXT void *r_run(RFn fn, void *ctx, size_t size, int64_t at, int64_t end, int64_t *n) {
  int64_t pieces = r_threads() * 8;
  if (pieces > end - at) pieces = end - at;
  char *res = aligned_alloc(64, size * pieces);
  if (!res) r_oom();
  memset(res, 0, size * pieces);
  for (int64_t k = 0; k < pieces; k++) ((RRes *)(res + k * size))->state = RS_QUIT;
  pthread_mutex_lock(&r_job.lock);
  r_job.fn = fn; r_job.ctx = ctx; r_job.res = res; r_job.size = size;
  r_job.from = at; r_job.to = end; r_job.n = pieces; r_job.next = 0;
  r_limit = INT64_MAX;
  r_job.gen++;
  r_job.open = true;
  r_par = 1;
  pthread_cond_broadcast(&r_job.go);
  pthread_mutex_unlock(&r_job.lock);
  r_pieces();
  pthread_mutex_lock(&r_job.lock);
  r_job.open = false;
  while (r_job.busy) pthread_cond_wait(&r_job.done, &r_job.lock);
  r_par = r_stopping = 0;
  pthread_mutex_unlock(&r_job.lock);
  *n = pieces;
  return res;
}
// The program's own thread meets the trap that ended piece `r`.
COLD R_EXT void r_replay(RRes *r) {
  if (r->state == RS_DEEP) { fflush(stdout); fputs("{\"trap\":\"depth\",\"msg\":\"recursion used up the stack\"}\n", stderr); exit(4); }
  r_trap(r->line, r->kind, r->msg);
}
#endif
#endif
#ifndef R_DECL
int main(int argc, char **argv) {
  r_argc = argc;
  r_argv = argv;
  // Recursion gets a large stack; its pages cost nothing until used.
  pthread_attr_t at;
  pthread_t th;
  void *code = NULL;
  pthread_attr_init(&at);
  pthread_attr_setstacksize(&at, (size_t)1 << 30);
  if (pthread_create(&th, &at, r_thread, NULL)) code = r_main(NULL);
  else pthread_join(th, &code);
  fflush(stdout);
  return (int)(intptr_t)code;
}
#endif
