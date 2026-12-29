# Pilot 2: 36 runs, 25 December 2026

> The language is now called **Oopsie**. This record keeps the name it had at the time, Ratchet, with the command `ratchet` and files that end in `.rat`.

Six tasks, three arms, two runs each, `claude-haiku-5-5`. Cost: **$2.00**, below the stop at $2.50 but above the expected $1.10. The rules were fixed before the runs ([V2.md](../V2.md)). No batch was started.

| Arm | What the agent was told |
|---|---|
| **P** | Python |
| **P+** | Python; keep the old version and compare the two on random inputs |
| **R** | Ratchet; change existing functions only through `ratchet patch`, the *gate*. It refuses a patch if old and new differ where the agent didn't say they would |

## Result

| | P | P+ | R |
|---|---|---|---|
| Right | 9 of 12 | **11 of 12** | 9 of 12 |
| Silent bug: says DONE, a hidden test fails | 3 | **1** | 2 |
| Out of budget | 0 | 0 | 1 |
| Something old broken | 3 | **0** | **0** |
| Something new wrong | 0 | 1 | 2 |
| Cost of a right program | $0.031 | **$0.030** | $0.155 |

- **Ratchet has no advantage over Python that compares.** In all tests both kept the old behavior. R had one more silent bug and cost five times as much. Two bugs against one in 12 runs is no difference that means anything.
- **Comparing with the old version seems to be what helps, not the language.** Only plain Python broke something old: 3 of 12 runs. The other two arms: 0 of 24.
- **The gate stopped no bug of these agents.** None of the refused edits that I could test would have broken anything old. It does see the bugs that Python agents made, if I plant them in Ratchet, but a wide condition let one through (part 2).
- **27 of the 37 refusals for a claim or a crash were not needed.**
- Text in characters, the cause of all four silent bugs of Ratchet in the first pilot, caused none here.

With 12 runs per arm, 3 of 12 means somewhere between 5% and 57%, 2 of 12 between 2% and 48%, 1 of 12 up to 38%, and 0 of 12 up to 26%.

## 1. What was there before, and what is new

*Old*: 12 hidden tests that the starting program passes, and 300 random inputs per task on which nothing may change. *New*: the other 176 hidden tests.

| | P | P+ | R |
|---|---|---|---|
| **Old:** hidden tests passed | 22 of 24 | 24 of 24 | 24 of 24 |
| Old: random inputs answered as before | 3,317 of 3,600 | 3,600 of 3,600 | 3,600 of 3,600 |
| Old: runs with a failure, all silent | **3 of 12 (25%)** | 0 | 0 |
| **New:** hidden tests passed | 327 of 352 | 349 of 352 | 343 of 352 |
| New: runs with a failure, all silent | 3 of 12 (25%) | 1 of 12 (8%) | 2 of 12 (17%) |
| **By cause:** the bug is in old behavior | **3** | 0 | 0 |
| By cause: the bug is in new behavior | 0 | 1 | 2 |

**The two test groups count P's three bugs twice.** They break something old, but tests of the new part run into them as well. So I repaired only the faulty line in each failed program. Then it passed everything (`after.py causes`), and the last two rows follow from that.

| Runs | Bug | Kind |
|---|---|---|
| leases P 1, P 2 | The new rule "TRIES is one digit from 1 to 9" was also applied to `done`, `fail` and `beat`. `done bo 0` is now `error: syntax`. 129 of 300 old inputs change | old |
| desk P 1 | If a late ticket gets a new owner, its due time moves. 25 of 300 old inputs change | old |
| desk P+ 2, R 1, R 2 | After `hours` or `closed`, the due time of a late ticket moves if it had a new owner before | new |
| desk R 2 | After `closed`, open tickets keep their old due times | new |

- **The tests are fair.** Each bug breaks a sentence of the task, or "Everything else stays as it is today". I looked for unclear text first, because three programs of two arms gave the same wrong answers. They made the same mistake.
- **What you compare with matters.** `desk P 1` did test 100 random logs, but against a slow program made from its own changed code. Both had the bug. P+ is told to keep the *old* version.
- **The new part is where both comparing arms fail**, and there is no old version to compare with there. That is 176 of the 188 tests, so this set says little about the gate's main promise.

## 2. What the gate cost

85 patches in 12 runs, 45 of them trials (`--dry`). **61 were refused.**

### False rejections

24 had an error in the text. The other 37 were refused for a claim or because a generated input crashed the new code. I judged each by running the program that it would have made on all hidden tests and 300 old inputs (`after.py refused`), and then read it ([verdicts](pilot2/verdicts.json)).

| Reason | Patches | Needed? |
|---|---|---|
| The claim was false | 9 | yes, though the claim was wrong and not the program |
| An example in the patch was wrong | 1 | yes |
| A crash in a state that the program never has, such as working hours without any entry | 11 | no |
| A type had changed: the gate asked for tests of lines that only the old version has, or accepted no form of the claim | 7 | no |
| The wrong kind of claim, such as `where` for a struct | 5 | no |
| Only the *old* version crashes there | 2 | no |
| A new line that no input reached | 2 | no; one patch was asked to test two lines that can never run |

- **26 of the 37 edits were right, 18 of them with a true claim.** The other 11 had a bug or were too slow, but that was not why they were refused. 8 of them are from the two `desk` runs, whose silent bugs went in all the same.
- **No old behavior would have been broken** by the 35 edits that I could apply. The other two differ from their neighbors in examples and a check.
- **One useful warning was ignored.** In `desk R 2` the gate showed a ticket whose due time moves although it has no time left. That was this program's bug. The agent called the example impossible and dropped the edit, which would have fixed part of it.
- Of the 24 errors in the text, 7 used `--allow-change`. The usage text offers it and this benchmark forbids it. 6 left out callers, 4 left out a hash.

### How wide the conditions are

86 changes went in with `where CONDITION`, which says where old and new may differ.

| | |
|---|---|
| Share of the tried inputs that a condition covers | median 56%, highest 95% |
| Conditions over 50%, over 90% | 46, 12 |
| **Wider than the task needs, read by hand** | **24 of 86**, all in `leases` (12 of 22) and `orders` (12 of 17) |

- **The share alone misleads.** `hours != default_hours()` covers up to 95% and is exact. The wide ones are those like `len(q.leases) > 0`, which is nearly everything that the function does. My own reference patches use some of these too.
- **A wide condition lets real bugs through.** I planted the bugs of the P runs in Ratchet (`after.py planted`). The gate refused both in the reference patches, and in 3 of 4 patches of the agents. In `leases R 2` it accepted the bug that breaks 129 of 300 old inputs: the condition "the line has four words" also covers `done`, `fail` and `beat`. The answer shows the difference, but only as information.

### What was compared only in part, or not

| | Patches | Functions | Inputs |
|---|---|---|---|
| Compared only in part, because a field is gone | 4 | 22 | |
| Not compared at all, or judged by nothing | 0 | 0 | |
| `undecided`: reads a field that is gone | 4 | 14 | 203,396, against 328,971 compared |
| `unfinished`: the old `desk` counts seconds and ran out of steps | 2 | 17 | 13,516 |
| `huge`: overflow on numbers far beyond real ones, noted only | 1 | 2 | |
| Accepted with `--untested` | 2 | | |

- **In `orders` the gate proves little.** 177,984 of the undecided inputs are for one function, `waiting`. Both agents also deleted functions and wrote them again under new names (9 and 5), so only the callers were compared, with wide conditions. That R broke nothing there is not the gate's merit.
- **No patch ran into a time limit.** Median 1.7 s, longest 18 s, 13 of 85 took 10 s or more.
- No agent changed an existing function past the gate, and no guard was lost.

## 3. What a right program costs

All runs of an arm, failed ones too, divided by its right programs.

| Per right program | P | P+ | R |
|---|---|---|---|
| **Dollars** | $0.0307 | $0.0304 | **$0.1549** |
| Without the price step at 100,000 tokens, calculated | $0.0307 | $0.0304 | $0.0799 |
| **Tokens, read and written** | 453,945 | 513,949 | **1,521,194** |
| ... not from the cache | 81,207 | 78,792 | 201,694 |
| ... written | 35,620 | 34,278 | 88,002 |
| **Minutes** | 4.3 | 6.5 | **7.8** |
| ... in commands | 1.7 | 3.9 | 1.1 |
| ... of these in the gate | - | - | 0.6 |
| Turns | 14.7 | 14.7 | 22.9 |
| All 12 runs | $0.28 | $0.33 | $1.39 |

- **Half of Ratchet's cost is a price step.** This model costs five times as much for prompts over 100,000 tokens. Six of 12 R runs got there (`desk`, `stock`, `orders`), no Python run did. That is $0.67 of $1.39. My estimate missed this.
- **Without the step, R still costs 2.6 times as much**, mostly because the agents write 2.5 times as much. Judging by its length, only about a tenth of that is visible as commands or text; the rest is thinking that the transcripts don't show. So I can't say how much of it is due to refused patches.
- **R waits less and thinks longer.** 1.1 minutes in commands against 3.9 for P+, 6.7 minutes in the model against 2.5.
- **Commands stopped by the 2-minute limit:** 2 in P, 6 in P+, 0 in R. Commands of 60 s or more: 2, 13 and 0.
- `orders R 1` ran out of budget with a finished program that passes every hidden test. It counts as not right. Without the price step it would have cost about $0.09.
- One slow spot in Ratchet took about half of the 30 turns of `stock R 1`: `attempt` copies a map in full if any function in it *could* replace that map. 40,000 commands took 5.9 s instead of 0.005 s.

Three runs at a time shared four cores, so compare the minutes only roughly. My logging adds 7 ms to each start of a program: under 4% of the time in every arm.

## Are the tasks hard enough?

Rule 8: over all arms, 15 to 85% of the runs must fail.

| Task | Right P / P+ / R, of 2 | Fail | Rule 8 |
|---|---|---|---|
| `holds` | 2 / 2 / 2 | 0 of 6 | too easy |
| `leases` | 0 / 2 / 2 | 2 of 6 | meets it |
| `desk` | 1 / 1 / 0 | 4 of 6 | meets it |
| `stock` | 2 / 2 / 2 | 0 of 6 | too easy |
| `orders` | 2 / 2 / 1 | 1 of 6 | meets it only because of the budget |
| `intake` | 2 / 2 / 2 | 0 of 6 | too easy |

**So a batch with these tasks makes no sense.** To confirm a difference as small as 17% against 8%, it takes about 300 runs per arm (`power.py pilot --out pilot2`): about $43 for P+ and R alone. And it would show Ratchet behind.

## Mistakes of mine

- **`ratchet patch --help` was broken in repetition 1.** My wrapper printed the help of `cp`. It was already in one of the three transcripts that I read before the other 33 runs, and I missed it. Fixed before repetition 2. R in repetition 1 and 2: errors in the text 15 and 9, right 4 and 5, cost $0.76 and $0.63. Claims refused stayed the same, 18 and 19.
- The cost was twice the estimate for R, because of the price step.
- The author of the language wrote the tasks, the tests and these verdicts. Nobody else has checked them.

## What I would do next

None of this has been started.

1. **Gate, false rejections.** Don't ask for tests of lines that only the old version has. Don't count a crash of the old version as a difference. Report a crash in a state that `main` can't produce, and don't refuse for it. That covers 20 of the 27.
2. **Gate, wide conditions.** Show every kind of difference that a condition hides, not just the smallest one, and ask for an example of each. That is aimed at the bug in `leases R 2`.
3. **Cost.** Keep Ratchet runs under 100,000 tokens: say in the first refusal everything that is wrong, leave forbidden options out of the usage text, and fix the copying in `attempt`.
4. **Tasks.** Replace `holds`, `stock` and `intake`, and use more changes to code that exists. Today 12 of 188 tests are about that, and it is what the gate is for.

## Check it yourself

No model needed. All runs are in [`pilot2/`](pilot2), all tables in [`pilot2/table.md`](pilot2/table.md).

```sh
python3 pilot.py report                    # grade again, 10 minutes
python3 after.py causes                    # one repaired line per failed program
python3 after.py planted                   # would the gate have seen the bugs of the Python runs?
python3 after.py refused                   # what each refused edit would have done
python3 pilot.py read --name desk-R-2      # one transcript
```
