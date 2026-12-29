# Pilot: 36 runs, 24 December 2026

> The language is now called **Oopsie**. This record keeps the name it had at the time, Ratchet, with the command `ratchet` and files that end in `.rat`.

Six tasks, three arms, two runs each, `claude-haiku-5-5`. Cost: $0.74. No full batch was started. The rules were fixed before the runs; raw data in `pilot/`.

**This is the report of 24 December, for commit `1f33a4e`.** Its causes were fixed since, and three tasks were replaced: see [V2.md](../V2.md#what-has-changed-since-pilot-1). `pilot.py report --out pilot` gives these tables only at that commit.

## Result

**Ratchet did worse than Python.** 4 of 12 Ratchet runs ended with a silent bug, against 1 of 12 in each Python arm. Both Python failures come from a task text that I wrote unclearly; without them it is 4 against 0 and 0.

- **All four have one cause:** `len` and `slice` count bytes in Ratchet. The tasks say "characters", so names with accents are padded or cut wrongly. It happened in both runs of `holds` and both runs of `leases`. The spec says `str` (bytes) in one place; no check warns.
- **The claim gate stopped no bug.** It refused 11 patches: 4 with errors in the text, 7 with right edits.
- **These tasks are too easy for Python.** Without the unclear tests no Python run failed. Rule 8 wanted 15 to 85% failures per task; `replicas`, `units` and `journal` have none in any arm. So this set can show that Ratchet is worse or equal, but not that it is better.
- **Cost per right program:** $0.013 Python, $0.022 Python that compares, $0.044 Ratchet.

With 12 runs per arm, 4 of 12 means somewhere between 10% and 65%, and 0 of 12 means up to 26%.

## All runs

| Run | Outcome | Hidden tests failed | Worst | Turns | Tokens | Seconds | Cost | Patches: refused / all | Never ended |
|---|---|---|---|---|---|---|---|---|---|
| holds P 1 | right | 0 of 25 | - | 7 | 102,396 | 62 | $0.0114 | - | 0 |
| holds P 2 | right | 0 of 25 | - | 8 | 109,541 | 53 | $0.0095 | - | 0 |
| holds P+ 1 | right | 0 of 25 | - | 15 | 330,754 | 423 | $0.0203 | - | 0 |
| holds P+ 2 | right | 0 of 25 | - | 13 | 293,824 | 420 | $0.0191 | - | 0 |
| holds R 1 | silent bug | 2 of 25 (2 ratchet) | wrong | 18 | 605,649 | 135 | $0.0283 | 2 / 6 | 0 |
| holds R 2 | silent bug | 2 of 25 (2 ratchet) | wrong | 16 | 477,045 | 125 | $0.0250 | 1 / 5 | 0 |
| leases P 1 | right | 0 of 30 | - | 7 | 113,393 | 67 | $0.0123 | - | 0 |
| leases P 2 | right | 0 of 30 | - | 8 | 113,339 | 66 | $0.0117 | - | 0 |
| leases P+ 1 | right | 0 of 30 | - | 16 | 607,482 | 654 | $0.0337 | - | 0 |
| leases P+ 2 | right | 0 of 30 | - | 27 | 722,155 | 1,479 | $0.0265 | - | 0 |
| leases R 1 | silent bug | 1 of 30 (1 ratchet) | wrong | 15 | 559,951 | 166 | $0.0333 | 2 / 6 | 0 |
| leases R 2 | silent bug | 1 of 30 (1 ratchet) | wrong | 18 | 797,466 | 204 | $0.0418 | 1 / 5 | 0 |
| replicas P 1 | right | 0 of 33 | - | 12 | 192,023 | 224 | $0.0132 | - | 0 |
| replicas P 2 | right | 0 of 33 | - | 12 | 213,308 | 919 | $0.0148 | - | 1 |
| replicas P+ 1 | right | 0 of 33 | - | 16 | 324,950 | 1,059 | $0.0171 | - | 1 |
| replicas P+ 2 | right | 0 of 33 | - | 21 | 420,232 | 1,107 | $0.0183 | - | 0 |
| replicas R 1 | right | 0 of 33 | - | 21 | 728,606 | 276 | $0.0317 | 1 / 7 | 0 |
| replicas R 2 | right | 0 of 33 | - | 24 | 922,007 | 562 | $0.0363 | 1 / 5 | 0 |
| units P 1 | right | 0 of 24 | - | 9 | 129,889 | 63 | $0.0123 | - | 0 |
| units P 2 | right | 0 of 24 | - | 11 | 151,854 | 52 | $0.0100 | - | 0 |
| units P+ 1 | right | 0 of 24 | - | 14 | 297,045 | 102 | $0.0189 | - | 0 |
| units P+ 2 | right | 0 of 24 | - | 13 | 245,410 | 181 | $0.0169 | - | 0 |
| units R 1 | right | 0 of 24 | - | 19 | 708,670 | 161 | $0.0340 | 0 / 7 | 0 |
| units R 2 | right | 0 of 24 | - | 13 | 376,592 | 121 | $0.0234 | 0 / 9 | 0 |
| journal P 1 | right | 0 of 17 | - | 7 | 111,555 | 68 | $0.0118 | - | 0 |
| journal P 2 | right | 0 of 17 | - | 8 | 148,474 | 101 | $0.0145 | - | 0 |
| journal P+ 1 | right | 0 of 17 | - | 12 | 270,352 | 179 | $0.0192 | - | 0 |
| journal P+ 2 | right | 0 of 17 | - | 13 | 293,481 | 173 | $0.0185 | - | 0 |
| journal R 1 | right | 0 of 17 | - | 17 | 587,718 | 167 | $0.0314 | 1 / 3 | 0 |
| journal R 2 | right | 0 of 17 | - | 15 | 426,496 | 131 | $0.0234 | 1 / 3 | 0 |
| intake P 1 | silent bug (unsettled text) | 7 of 19 (7 neutral) | wrong | 8 | 128,453 | 68 | $0.0121 | - | 0 |
| intake P 2 | right | 0 of 19 | - | 10 | 145,889 | 60 | $0.0108 | - | 0 |
| intake P+ 1 | silent bug (unsettled text) | 1 of 19 (1 python) | wrong | 10 | 192,787 | 109 | $0.0155 | - | 0 |
| intake P+ 2 | right | 0 of 19 | - | 22 | 512,502 | 743 | $0.0214 | - | 0 |
| intake R 1 | right | 0 of 19 | - | 13 | 363,439 | 113 | $0.0225 | 1 / 3 | 0 |
| intake R 2 | right | 0 of 19 | - | 11 | 277,341 | 98 | $0.0185 | 0 / 2 | 0 |

## By arm

| | Python | Python that compares | Ratchet through `patch` |
|---|---|---|---|
| Right | 11 of 12 | 11 of 12 | 8 of 12 |
| Silent bug | 1 of 12 | 1 of 12 | 4 of 12 |
| Known failure | 0 of 12 | 0 of 12 | 0 of 12 |
| Out of budget | 0 of 12 | 0 of 12 | 0 of 12 |
| Silent bug, without tests that the text doesn't settle | 0 of 12 | 0 of 12 | 4 of 12 |
| Silent bug, neutral tests alone | 1 of 12 | 0 of 12 | 0 of 12 |
| Silent bug, without `intake` | 0 of 10 | 0 of 10 | 4 of 10 |
| Turns, median | 8 | 14 | 16 |
| Tokens, median | 129,171 | 310,998 | 573,834 |
| Seconds, median | 67 | 421 | 148 |
| Cost of all runs | $0.14 | $0.25 | $0.35 |
| Commands that never ended | 1 | 1 | 0 |
| Commands of 60 s or more | 2 | 35 | 4 |
| Runs without a token count | 0 | 0 | 0 |

## By task

| | Python | Python that compares | Ratchet through `patch` |
|---|---|---|---|
| holds: right | 2 of 2 | 2 of 2 | 0 of 2 |
| leases: right | 2 of 2 | 2 of 2 | 0 of 2 |
| replicas: right | 2 of 2 | 2 of 2 | 2 of 2 |
| units: right | 2 of 2 | 2 of 2 | 2 of 2 |
| journal: right | 2 of 2 | 2 of 2 | 2 of 2 |
| intake: right | 1 of 2 | 1 of 2 | 2 of 2 |

## The gate

| | Ratchet, 12 runs |
|---|---|
| Patches, trials with `--dry` among them | 61, 7 |
| Refused | 11 |
| ... for an error in the text (syntax, compile) | 4 |
| ... because a generated input crashes (check) | 4 |
| ... for a claim | 3 |
| **Refused although the edit was right** | 7 |
| ... and the claim was true, too | 5 |
| ... of these refused for the claim itself | 1 |
| **Harmless edits refused as untested** | 1 |
| ... with "no input told them apart" | 0 |
| **Refused edits with a real bug** | 0 |
| **Accepted edits with `removed_guards`** | 2 (4 notes) |
| ... where a guard was really lost | 0 |

"(unsettled text)": right as soon as the tests that the text doesn't settle are left out, see below. "Never ended": the command was still running when the run ended.

## What the gate did

**False rejections.** One claim was true and still refused (`intake R 1`, `@extend date`): three defaults `parse_int(..) ?? 0` can never be used, because the digits are checked before. The edit renamed a variable next to them, so the gate wanted a test for them. This is the friction pattern of the 17 cases. It showed up once, and "no input told them apart" never. But agents hardly made claims that can be refused this way: 5 `@extend`, no `@same`, `@faster` or `@fix`, against 73 accepted `@change`. Replayed as `@extend`, two more true claims would have been refused for the same reason.

**Crashes that can't happen.** Four patches were refused because a generated input crashed: a hold without its account, a history without versions (twice), an empty word. The programs never make such values. I put each refused version back into the program: all hidden tests give the same result.

**Wrong claim, right edit.** `@extend words` was refused in both `holds` runs, because `none` counts as an answer that has to stay. Correct by the rules; both agents sent the same edit as `@change`.

**Guards removed together with a rename.** Two accepted patches have `removed_guards` notes, four in all. All are false alarms: `parse_int(cents) ?? 0` became `parse_int(amount) ?? 0`, and three defaults moved into a new function. I also read every guard that is gone from the text of a changed function: none was lost, and no `none => {}` was put in place of one.

**A new gap: no comparison after a type changes.** Of 69 accepted `@change` claims on functions, 30 were not compared with the old version at all, because the patch or an earlier edit had changed a type that they use. In 25 of them the answer doesn't say so. The biggest edits get the weakest check.

**Edits past the gate:** 10 between two calls of `ratchet`, all to comments, constants, a struct or a `use` line. No existing function was changed that way.

## Missing data and hung commands

- **Token counts and costs:** none missing.
- **Commands that never ended:** 2, in `replicas P 2` and `replicas P+ 1`. Both timed inputs that were too large, and the agents stopped them or went on without them.
- **Commands of 60 seconds or more:** 41, of them 35 in the comparing arm, which starts the program once per random input.

## Sample size

For a two-sided test at 5%, in runs per arm (`power.py`):

| If the true silent-bug rates are | 80% power | 90% power |
|---|---|---|
| 33% and 0%, as here without the unclear tests | 24 to 30 | 24 to 30 |
| 33% and 8%, as here with them | 48 | 60 |
| 30% and 15%, still possible after 12 runs | 120 | about 180 |

A run costs $0.02 on average: 60 per arm about $3.70, 90 about $5.50, 180 about $11.

**These numbers are not a reason to run the batch.** Both runs of a task fail in the same way, so more runs of the same six tasks would measure one known cause again. More tasks help, more runs don't.

## My mistakes in this pilot

- **`intake` was unclear.** "Stored exactly as they wrote it, or be refused" can mean that the quantity `007` stays `007` (today it becomes `7`), and that odd characters are refused. One Python run did the first, one comparing run the second, and both said so. The table counts them as fixed before the runs; the row "without tests that the text doesn't settle" leaves those tests out for all arms.
- **Scoring:** `pilot.py` first took two right runs for known failures, because it looked for DONE in the last 600 characters only, and then one because of a remark after DONE. It now takes the last answer with the word. No hidden test was changed for the first score.
- **Speed:** logging adds 27 ms to each start of a program, and output of commands in the background could not be read. Both slow down the comparing arm most, so don't compare seconds.
- **Independence:** I wrote the language, the tasks, the tests and the verdicts in `pilot/verdicts.json`.

## Three runs to read

| Run | What it shows |
|---|---|
| [`holds R 2`](pilot/read/holds-R-2.md) | Miss: `width - len(name)` counts bytes, and nothing says so |
| [`intake R 1`](pilot/read/intake-R-1.md) | False rejection of a true claim; the agent gets around it with a new function |
| [`journal R 2`](pilot/read/journal-R-2.md) | Win: right after one error in the patch text |
