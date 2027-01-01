# Pilot 4: blind holdout test of `oopsie edit` on 5 fresh tasks

**Written before the first run.** Nothing in this plan or in the `oopsie` compiler/CLI will be changed after the first run (unless a harness fault forces a discard, in which case all prior runs are discarded and their cost counts toward the cap).

## Why this test

In [Pilot 3](../v2/PILOT3.md), Oopsie with `edit` got **12 of 12** programs right (vs 11 of 12 for Python that compares) at **1.59×** the dollar cost per right program (down from 5.2× in Pilot 2). Two caveats remained:

1. **Tool exposure:** `oopsie edit` was tested and tuned on the 6 Pilot 2 tasks while it was built.
2. **>100K-token prompt cliff:** 3 of 12 Oopsie runs hit the 5× pricing step above 100K prompt tokens after running `oopsie show` in a loop over sibling files (~60 KB of repeated output). Without that step, the cost ratio was 1.30× (and 1.21× on the 9 runs under $0.10).

Since Pilot 3, two fixes landed on `main` (`56dec4e`):
- `oopsie show` deduplicates unchanged files already recorded in `.oopsie/seen` (with `--all` or explicit definition names to reprint).
- Non-compiling `oopsie edit` replies omit renumbered body dumps and echoed source lines, deduplicate repeated hints, and group errors per line.

**Oopsie is now frozen.** `oopsie edit` was never run or tuned on any of the 5 tasks below.

## Tasks (5 completely fresh holdout domains)

All 5 come from [v3](README.md) with zero overlap with Pilot 2/3 (excluding the 4 v3 tasks that continue Pilot 2 programs):

| Task | Python lines | Oopsie files | What changes |
|---|---:|---|---|
| `rooms` | 259 | 6 | cleaning buffers, evening pricing, room selection |
| `league` | 245 | 5 | head-to-head tiebreakers, corrected results, point deductions |
| `sheet` | 303 | 5 | powers, empty cells in areas, fixed references, rounding |
| `query` | 200 | 4 | empty value means unknown across every command |
| `wrap` | 178 | 4 | hanging indents, counted lists, long words, quotes |

Each `.oopsie` starter under `tasks/<task>/oopsie/` was verified 100% behaviorally identical to `tasks/<task>/start/*.py` on all visible `tests/` and **3,000 random inputs** per task from `gen.py` (15,000 inputs total, 0 differences). Hidden grading reuses `cases.py` + `models.py` (already validated against 891 planted bugs).

## Setup, Run Count, and Cost

| Parameter | Value |
|---|---|
| Arms | **P+** (Python that compares, identical to Pilot 3) vs **O** (Oopsie with `show`/`edit`, identical to Pilot 3) |
| Model | `claude-sonnet-5-6` |
| Runs | 5 tasks × 2 arms × 3 reps = **30 runs** (15 per arm), paired order per rep |
| Per-run limits | 60 turns, $0.25, 45 minutes |
| Expected cost | **$0.80 to $1.40** (v3 arm A averaged $0.0186/run on these 5 tasks; Pilot 3 O averaged $0.0277/run below the 100K step) |
| **Hard dollar cap** | **$2.50** total, enforced before each start with **$0.30** reserve per concurrent run (unknown cost counts as $0.30) |

### Execution order
1. `python3 pilot4.py selftest` (no model, $0).
2. `python3 pilot4.py run --approved --first 4` — first 4 runs (2 matched pairs), then **pause** to inspect transcripts strictly for harness faults. If a harness fault forces a fix, discard the 4 runs (counting their cost toward the $2.50 cap).
3. `python3 pilot4.py run --approved` — remaining 26 runs blind, without peeking at results in between.
4. `python3 pilot4.py report` — grade all 30 runs and apply the pre-registered table below.

## Pre-Registered Decision Criteria

| Metric (O vs P+ on the 5 blind tasks) | Strong generalization | Partial | Did not generalize |
|---|---|---|---|
| **Dollars per right program (O / P+)** | **≤ 1.25×** | 1.25× to 1.75× | > 1.75× |
| **Right programs (O)** | **≥ 14 of 15** (and ≥ P+) | 12–13 of 15 | < 12 of 15 |
| **Runs hitting >100K-token step (O)** | **0 of 15** | 1 of 15 | ≥ 2 of 15 |

- Silent bugs are reported and compared descriptively (15 runs per arm cannot separate small rate differences on its own).
- Any run missing token/dollar counts is excluded together with its paired partner in the other arm.
