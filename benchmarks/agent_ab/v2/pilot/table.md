# All runs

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

# By arm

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

# By task

| | Python | Python that compares | Ratchet through `patch` |
|---|---|---|---|
| holds: right | 2 of 2 | 2 of 2 | 0 of 2 |
| leases: right | 2 of 2 | 2 of 2 | 0 of 2 |
| replicas: right | 2 of 2 | 2 of 2 | 2 of 2 |
| units: right | 2 of 2 | 2 of 2 | 2 of 2 |
| journal: right | 2 of 2 | 2 of 2 | 2 of 2 |
| intake: right | 1 of 2 | 1 of 2 | 2 of 2 |

# The gate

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
