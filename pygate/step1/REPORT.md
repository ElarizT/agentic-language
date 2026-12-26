# Step 1: the gate on saved Python programs

pygate ran on the Python programs that agents wrote in the two pilots. No agent and no model took part. **It finds the bugs, and it raised no false alarm on the 8 correct programs. But two of three criteria are missed: one seed was too slow, and `orders` shows far more kinds of difference than planned.** Accepting them unread lost no planted bug where the conditions were narrow. What does lose bugs is a wide condition (part 4).

| Criterion, fixed before | Result | |
|---|---|---|
| All 3 known bugs in under 10 s | `leases` (2): 10 of 10 seeds each. `desk`: 29 of 30 seeds, the other takes 11.4 s | **missed by one seed** |
| No correct program is refused once its differences are claimed | all 2,704 listed differences on the 8 programs are wanted, and so are all 327 on 18 more | met |
| At most 10 kinds per program | `orders`: 19 to 28, with a test of the new commands 35 to 40 | **missed** |

A *kind* is a group of differences: the command that got another answer, and the form of the old and the new answer. A *claim* says why a difference is wanted, `where` it may occur, and which kinds were looked at. A *seed* starts the random choice of inputs. Each run took 10 seconds.

"Wanted" is judged by the reference solution of the task: at the place of the difference, it gives the same answer as the new program.

## 1. The three known bugs

| Program | Bug | Seeds that find it | Median | Slowest |
|---|---|---|---|---|
| `leases P 1` | `done bo 0` says `error: syntax`, not `error: lease` | 10 of 10 | 0.6 s | 1.9 s |
| `leases P 2` | the same | 10 of 10 | 0.6 s | 1.9 s |
| `desk P 1` | a late ticket gets a new due time with its new owner | 29 of 30 | 3.5 s | 9.6 s |

Times are until the first difference outside of every claim. Seed 6 of `desk` finds nothing in 10 s. With 30 s, all of 15 seeds find the bug, seed 6 after 11.4 s. `desk` is slow because its old program goes through time second by second: about 300 inputs in 10 s, against 2,000 for `leases`.

What the gate shows for `desk P 1`:

```
0 09:00:00 open mail 3600 | 0 10:15:00 give mail ann | 7 10:00:00 list
old: mail due 0 10:00:00
new: mail due 0 10:15:00
```

These three bugs were known while the gate was built, so this is no blind test.

## 2. How many kinds the correct programs show

There is no single number: each seed finds a few kinds that others don't. So here is the range of one run, and all five seeds together.

| Program | Nothing claimed | | Narrow claims | | ... and one test of the new commands | |
|---|---|---|---|---|---|---|
| | one run | 5 seeds | one run | 5 seeds | one run | 5 seeds |
| `orders P 1` | 16–17 | 22 | 19–23 | 35 | 35–39 | 45 |
| `orders P 2` | 14–20 | 22 | 19–27 | 33 | 35–39 | 43 |
| `orders P+ 1` | 14–20 | 22 | 19–28 | 34 | 35–39 | 43 |
| `orders P+ 2` | 16–18 | 24 | 20–28 | 40 | 35–40 | 42 |
| `leases P+ 1` | 10–14 | 16 | 17–24 | 31 | 27–29 | 31 |
| `leases P+ 2` | 10–14 | 16 | 17–24 | 30 | 27–29 | 31 |
| `desk P 2` | 0–2 | 3 | 0–2 | 3 | 11–16 | 29 |
| `desk P+ 1` | 0–2 | 2 | 0–2 | 2 | 10–16 | 27 |

- **More kinds with claims is intended.** Without a claim, the gate shows the first difference of each input. Inside a claimed area it shows all of them, so that a claim can't hide a second one.
- **The low numbers of `desk` are no good news.** 36 to 47 new or changed lines never ran there, and the gate says so (part 3). With a test of the new commands it is 10 to 16 kinds.
- **In `orders`, 13 to 16 kinds turn up in every seed, and 6 to 18 in only one.** The fifth seed still brings one to three new ones.

### Practical conditions, or a rubber stamp?

**Practical conditions work.** For `orders`, three of them, written from the task text alone, cover every difference in 39 of 40 runs:

| Claim | Commands it covers |
|---|---|
| `merge` is new: there was a `merge` before | 6%, with the extra test 11% |
| An order can have several items, `send` and `back` can name one | 14 to 17%, 25 to 28% |
| An order keeps its prices: an `item`, `offer`, `rebate` or `drop` came after an `order` | **46 to 49%, 43 to 46%** |

The odd run shows two wanted differences outside: `back 1 \r 2` is now refused for another reason.

**The third one is wide, because the change is.** Anything that shows money can differ after a price has changed. In `leases`, five conditions leave 0 to 3 kinds outside, all wanted. They are at the edge of a condition: a task that was given back because of `fail` can be leased again.

**Inside of the conditions, somebody has to look at 35 to 40 kinds.** That is where a rubber stamp threatens. Part 4 measures what it would cost: almost nothing for old behavior, as long as the conditions are narrow.

## 3. What was not covered

| | Programs | What the gate says |
|---|---|---|
| Files, `intake` **without** its folder `orders` (5 s each) | 8 of 8 | `old version crashes`: on 17 to 23% of the inputs, `FileNotFoundError` |
| New or changed lines that never ran | `desk` 2 of 2, `holds` 8 of 8, `intake` without files 2 of 8 | `changed lines`, with file and line numbers |
| Arguments, environment, clock | none of the programs looks at them | `Never looked at: arguments, environment, clock` |

- **The blind spot of `intake` is loud now.** The first draft said "no difference" there. Now none of the 8 programs passes. With the folder, the gate varies the file too, and no gap is left.
- **One weakness stays:** the message says that a file is missing, but not which one.
- **Gaps never count as a pass.** If nothing else is wrong, the result is `NOT COVERED`, exit code 2. One run each of `desk P 2` and `desk P+ 1` ended like that.
- **One test of the new commands closes every `changed lines` gap** in all 28 programs.
- **Arguments and environment have not met a real program.** The saved programs don't use them. Only small programs in `tests/test_pygate.py` check that they are varied, and that 14 cases of missing coverage are never reported as a pass.

## 4. Planted bugs

One operator, number or word was changed at a time in six correct programs, as long as this changes an answer that had to stay. The judge for that is 300 random inputs per task (`desk` 60) that the gate didn't make. Four ways to accept differences:

| How differences are accepted | Caught, of 349 | Of the 31 that the visible tests don't notice |
|---|---|---|
| Narrow conditions, and the kinds inside were read | **334 (96%)** | 20 |
| Narrow conditions, and the kinds inside were ticked off blindly | **334 (96%)** | 20 |
| One claim for everything, and the kinds were read | 301 (86%) | 18 |
| One claim for everything, ticked off blindly | 0, by definition | 0 |

- **The narrow condition protects, not the reading.** With and without reading, it is the same 334 bugs. With one test of the new commands, reading helps a little: in `leases` and `orders` 112 instead of 109 of 116. The other four tasks were not tried that way.
- **Without conditions, a longer list hides more.** With the test of the new commands, one claim for everything catches only 271, and in `orders` 58 of 81 instead of 80.
- **This is about what had to stay.** For mistakes in new behavior, nobody but the reader can see that an example is wrong.

Half of the caught bugs show within 0.3 s, the slowest after 9.9 s. **15 are missed:**

| Bugs | Why |
|---|---|
| 11 that the visible tests don't notice either, 7 of them in `intake` | 10 need a rare value: the year 2000 or the leap days of 2000 and 2100 (6), month 12, hour 23, an amount with six digits, working hours that end to the second. The other changes 1 of 300 old inputs |
| 4 in `leases` that the tests do notice | **a condition hides them.** It covers a quarter of all commands, and the bug has the same form as a wanted difference. With nothing claimed, the gate shows all four |

## 5. Controls: `holds`, `stock`, `intake`

20 programs, two seeds each.

| | Kinds in one run | With one test of the new commands | Not wanted |
|---|---|---|---|
| `holds`, 8 programs | 7–10 | 21–32 | see below |
| `stock`, 4 programs | 4–13 | 20–26 | none |
| `intake`, 6 correct programs | 7–11 | 16–22 | none |
| `intake`, 2 programs with a bug (pilot 1) | 7–11 | 21–24 | **found with both seeds**, after 1.0 to 5.3 s |

- **The two bugs in `intake`:** `007` stays `007` in the file, and an item with a character such as `\r` is refused.
- **`holds`:** 7 of 8 programs answer `hold a 10 4` with `error: time`, the reference with `error: account`. Both mistakes are in the line, and the task doesn't say which comes first. So this is a gap in the task and not a bug.

## What this does not show

- **Whether an agent can work with it.** No agent has seen the gate. I wrote the claims from the task text, and I knew the programs.
- **Some results are not blind.** The three known bugs were there from the start. I added unusual characters after `pilot/intake P+ 1` had been missed, and values next to limits after a trial with planted bugs in `intake`.
- **That it helps with bugs in what is new. The one case says no.** `desk P+ 2` has such a bug: a due time moves after `hours` or `closed`. In 10 runs, 5 of them with the test of the new commands, none of the up to 17 examples was wrong. The inputs can reach the bug: compared with the reference instead of the old program, all of 5 runs find it. But the slow old program leaves time for only 66 to 204 inputs, and where there is no old answer, one example stands for all differences of its form.
- **Other kinds of programs.** All are small, read commands and print answers.
- **A known flaw, left in so that the numbers fit the code:** if the end of a run differs and that kind has been seen more than five times, the gate looks at later differences of that input only every tenth time.

## Check it yourself

About 80 minutes in all, no model needed. Results are in [`results/`](results).

```sh
python3 step1/replay.py known --seeds 10
python3 step1/replay.py known --tasks desk --seeds 30 --name known-desk-10s
python3 step1/replay.py known --tasks desk --seeds 15 --seconds 30 --name known-desk-30s
python3 step1/replay.py first              # nothing claimed
python3 step1/replay.py correct            # narrow claims; --extra adds the test of the new commands
python3 step1/replay.py controls --seeds 2 # the same for holds, stock, intake
python3 step1/replay.py blind --seeds 1    # intake without its files
python3 step1/replay.py new                # the bug in new behavior; --extra
python3 step1/replay.py reached --extra    # the same, compared with the reference
python3 step1/replay.py planted            # needs correct and controls; --extra, --unread
python3 step1/table.py                     # the tables
```

**The gate has changed since:** missing files are named, the default answer is short, claims can be `narrow`, and edits by address are new. All numbers above belong to the gate of commit `dbf6c0c`. With the current one only the known bugs were replayed: 15 of 15 found with 5 seeds each, the slowest after 4.8 s.
