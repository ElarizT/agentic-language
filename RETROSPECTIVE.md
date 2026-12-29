# What Oopsie showed

Oopsie is a programming language for AI agents. Its main idea is a gate: an agent may change a function only if it says what stays the same, and the gate runs old and new code to check that. Two pilots with 36 agent runs each tested it against Python, both times with `claude-haiku-5-5`. **Work on the language stops here for now.** The part worth keeping is the comparison of old and new, and it doesn't need a language.

| Arm | What the agent was told |
|---|---|
| **P** | Python |
| **P+** | Python; keep the old version and compare the two on random inputs |
| **R** | Oopsie; change existing functions only through `oopsie patch`, the *gate*. It refuses a patch if old and new differ where the agent didn't say they would |

## Pilot 1

Six tasks, two runs each per arm, $0.74 ([report](benchmarks/agent_ab/v2/PILOT.md)).

| | P | P+ | R |
|---|---|---|---|
| Right | 11 of 12 | 11 of 12 | 8 of 12 |
| Silent bug | 1 of 12 | 1 of 12 | 4 of 12 |
| Cost of all runs | $0.14 | $0.25 | $0.35 |

All four silent bugs of Oopsie had one cause, a flaw of the language: `len` and `slice` counted bytes. That was fixed before pilot 2. The two in Python came from a sentence in a task that could be read in two ways.

## Pilot 2

Three easy tasks replaced by harder ones, same size, $2.00 ([report](benchmarks/agent_ab/v2/PILOT2.md)). The tables are copied from there.

| | P | P+ | R |
|---|---|---|---|
| Right | 9 of 12 | **11 of 12** | 9 of 12 |
| Silent bug: says DONE, a hidden test fails | 3 | **1** | 2 |
| Out of budget | 0 | 0 | 1 |
| Something old broken | 3 | **0** | **0** |
| Something new wrong | 0 | 1 | 2 |
| Cost of a right program | $0.031 | **$0.030** | $0.155 |

**What was there before, and what is new**

| | P | P+ | R |
|---|---|---|---|
| **Old:** hidden tests passed | 22 of 24 | 24 of 24 | 24 of 24 |
| Old: random inputs answered as before | 3,317 of 3,600 | 3,600 of 3,600 | 3,600 of 3,600 |
| Old: runs with a failure, all silent | **3 of 12 (25%)** | 0 | 0 |
| **New:** hidden tests passed | 327 of 352 | 349 of 352 | 343 of 352 |
| New: runs with a failure, all silent | 3 of 12 (25%) | 1 of 12 (8%) | 2 of 12 (17%) |
| **By cause:** the bug is in old behavior | **3** | 0 | 0 |
| By cause: the bug is in new behavior | 0 | 1 | 2 |

**Why the gate refused 37 patches.** It refused 61 of 85 in all; the other 24 had an error in the text.

| Reason | Patches | Needed? |
|---|---|---|
| The claim was false | 9 | yes, though the claim was wrong and not the program |
| An example in the patch was wrong | 1 | yes |
| A crash in a state that the program never has, such as working hours without any entry | 11 | no |
| A type had changed: the gate asked for tests of lines that only the old version has, or accepted no form of the claim | 7 | no |
| The wrong kind of claim, such as `where` for a struct | 5 | no |
| Only the *old* version crashes there | 2 | no |
| A new line that no input reached | 2 | no; one patch was asked to test two lines that can never run |

**Cost**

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

## Why comparing helped

- **The old program knows the right answer.** For everything that should stay, nobody has to work out what is right. Running both is enough.
- **The bugs were easy to see that way.** All three programs of plain Python that broke something old show it on small changes to the tests that the agent already had. A throwaway script of 100 lines found each one within 63 inputs and two seconds, with four different random seeds.
- **Plain Python didn't look, or looked at the wrong thing.** One of the three did test 100 random logs, but against a program made from its own changed code.
- **It cost nothing extra per right program:** $0.0304 against $0.0307. It did take longer, 6.5 minutes against 4.3.

P+ is not a tool. It is an instruction in the prompt, and the agent writes the comparison itself.

## Why the language lost

- **It has to be learned in every run**, and the agents wrote 2.5 times as much. Half of the runs went over 100,000 tokens in one prompt, where this model costs five times as much. Without that step Oopsie still costs 2.6 times as much as P+.
- **The gate asked for claims before it had seen a difference.** So agents guessed: wrong hash, wrong kind of claim, forbidden option.
- **It made up states that the program never has**, and refused edits because of them. Of the 37 refusals above, 27 were not needed.
- **It stopped no bug.** 11 of the 37 refused edits did have a bug or were too slow, but they were refused for something else. None of the 35 that could be tested would have broken anything old.
- **It was no safer than P+.** Both arms kept the old behavior in all runs of pilot 2.

## What this does not prove

- **That comparing removes such bugs.** 3 of 12 against 0 of 12 can be chance (p = 0.22, Fisher's exact test), and two of the three are the same bug in the same task. 0 of 12 still allows a true rate of up to 26%.
- **Pilot 1 shows no such effect.** In the three tasks that both pilots share, one run of P and one of P+ changed old answers. Both did it on purpose, because of the unclear sentence.
- **That comparing helps with what is new.** There is no old answer to compare with. Bugs there: 0 of 12 for P, 1 for P+, 2 for R.
- **Which part of Oopsie cost how much.** R differs from P+ in language, gate and patch format at once.
- **Anything about outside text.** Oopsie refuses an edit that lets outside text reach further than before. No task had a place where that matters, so it was never tested with agents.
- **Anything about other models or bigger programs.** One small model, starting programs of 100 to 370 lines. The author of the language wrote the tasks and the tests, and judged the refusals.

## Left open

Written before `oopsie edit` was built. That one never refuses an edit for what it does, and shows every kind of difference, which was meant to answer 1 and 2 (in [pilot 3](benchmarks/agent_ab/v2/PILOT3.md) 12 agents used it: all were right, at 1.6 times the cost of Python instead of 5.2). Claims still have both faults. 3 is fixed.

1. **A wide condition hides bugs.** `where` says for which inputs old and new may differ. 24 of 86 were wider than needed. In `leases R 2` such a condition let a planted bug through that breaks 129 of 300 old inputs. The gate must show every kind of difference inside, not only the smallest.
2. **Needless refusals.** Crashes in states that can't happen (11 of 37), and changed types (7). When a type changes, agents write the function again under a new name, and then only its callers are compared.
3. **`attempt` copied a map in full** if any function in it could replace that map. 40,000 commands took 5.9 s instead of 0.005 s. Fixed: a map that is replaced is set aside, and comes back if the attempt fails.

The full list is in the [audit](benchmarks/AUDIT.md#what-the-second-pilot-found).
