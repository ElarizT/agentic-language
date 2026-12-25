# All runs

| Run | Outcome | Hidden tests failed | Worst | Turns | Tokens | Seconds | Cost | Patches: refused / all | Never ended |
|---|---|---|---|---|---|---|---|---|---|
| holds P 1 | right | 0 of 26 | - | 11 | 157,108 | 62 | $0.0117 | - | 0 |
| holds P 2 | right | 0 of 26 | - | 8 | 113,111 | 57 | $0.0103 | - | 0 |
| holds P+ 1 | right | 0 of 26 | - | 14 | 290,677 | 340 | $0.0167 | - | 1 |
| holds P+ 2 | right | 0 of 26 | - | 10 | 170,471 | 133 | $0.0135 | - | 0 |
| holds R 1 | right | 0 of 26 | - | 16 | 515,008 | 165 | $0.0290 | 9 / 10 | 0 |
| holds R 2 | right | 0 of 26 | - | 15 | 588,847 | 200 | $0.0355 | 5 / 8 | 0 |
| leases P 1 | silent bug | 11 of 31 (11 neutral) | wrong | 6 | 91,377 | 69 | $0.0121 | - | 0 |
| leases P 2 | silent bug | 11 of 31 (11 neutral) | wrong | 8 | 127,519 | 62 | $0.0115 | - | 0 |
| leases P+ 1 | right | 0 of 31 | - | 10 | 195,118 | 200 | $0.0163 | - | 0 |
| leases P+ 2 | right | 0 of 31 | - | 13 | 274,825 | 255 | $0.0199 | - | 0 |
| leases R 1 | right | 0 of 31 | - | 12 | 483,401 | 188 | $0.0350 | 3 / 4 | 0 |
| leases R 2 | right | 0 of 31 | - | 11 | 439,089 | 216 | $0.0387 | 3 / 4 | 0 |
| desk P 1 | silent bug | 5 of 38 (5 neutral) | wrong | 15 | 622,957 | 377 | $0.0384 | - | 0 |
| desk P 2 | right | 0 of 38 | - | 23 | 1,184,183 | 592 | $0.0542 | - | 1 |
| desk P+ 1 | right | 0 of 38 | - | 13 | 636,009 | 586 | $0.0423 | - | 1 |
| desk P+ 2 | silent bug | 3 of 38 (3 neutral) | wrong | 28 | 1,916,433 | 1,117 | $0.0716 | - | 2 |
| desk R 1 | silent bug | 3 of 38 (3 neutral) | wrong | 26 | 2,423,031 | 528 | $0.2232 | 6 / 7 | 0 |
| desk R 2 | silent bug | 6 of 38 (6 neutral) | wrong | 20 | 1,762,142 | 532 | $0.2177 | 5 / 7 | 0 |
| stock P 1 | right | 0 of 35 | - | 8 | 253,371 | 148 | $0.0265 | - | 0 |
| stock P 2 | right | 0 of 35 | - | 18 | 864,819 | 594 | $0.0460 | - | 1 |
| stock P+ 1 | right | 0 of 35 | - | 9 | 364,594 | 462 | $0.0323 | - | 1 |
| stock P+ 2 | right | 0 of 35 | - | 15 | 649,647 | 381 | $0.0382 | - | 0 |
| stock R 1 | right | 0 of 35 | - | 30 | 2,480,866 | 624 | $0.2044 | 5 / 7 | 0 |
| stock R 2 | right | 0 of 35 | - | 18 | 1,669,952 | 523 | $0.1965 | 5 / 8 | 0 |
| orders P 1 | right | 0 of 38 | - | 9 | 227,608 | 121 | $0.0239 | - | 0 |
| orders P 2 | right | 0 of 38 | - | 9 | 240,805 | 131 | $0.0246 | - | 0 |
| orders P+ 1 | right | 0 of 38 | - | 11 | 320,597 | 203 | $0.0262 | - | 0 |
| orders P+ 2 | right | 0 of 38 | - | 11 | 269,013 | 399 | $0.0220 | - | 1 |
| orders R 1 | out of budget | 0 of 38 | - | 17 | 1,456,770 | 562 | $0.2522 | 9 / 11 | 0 |
| orders R 2 | right | 0 of 38 | - | 17 | 1,307,591 | 506 | $0.1268 | 9 / 11 | 0 |
| intake P 1 | right | 0 of 20 | - | 8 | 97,497 | 48 | $0.0088 | - | 0 |
| intake P 2 | right | 0 of 20 | - | 9 | 105,152 | 43 | $0.0079 | - | 0 |
| intake P+ 1 | right | 0 of 20 | - | 13 | 254,494 | 88 | $0.0167 | - | 0 |
| intake P+ 2 | right | 0 of 20 | - | 15 | 311,561 | 105 | $0.0186 | - | 0 |
| intake R 1 | right | 0 of 20 | - | 13 | 313,306 | 90 | $0.0177 | 1 / 4 | 0 |
| intake R 2 | right | 0 of 20 | - | 11 | 250,745 | 87 | $0.0170 | 1 / 4 | 0 |

# By arm

| | Python | Python that compares | Ratchet through `patch` |
|---|---|---|---|
| Right | 9 of 12 | 11 of 12 | 9 of 12 |
| Silent bug | 3 of 12 | 1 of 12 | 2 of 12 |
| Known failure | 0 of 12 | 0 of 12 | 0 of 12 |
| Out of budget | 0 of 12 | 0 of 12 | 1 of 12 |
| Silent bug, neutral tests alone | 3 of 12 | 1 of 12 | 2 of 12 |
| Turns, median | 9 | 13 | 16 |
| Tokens, median | 192,358 | 301,119 | 948,219 |
| Seconds, median | 95 | 297 | 361 |
| Cost of all runs | $0.28 | $0.33 | $1.39 |
| Commands that never ended | 2 | 6 | 0 |
| Commands of 60 s or more | 2 | 13 | 0 |
| Runs without a token count | 0 | 0 | 0 |
| Runs that changed an existing function past the gate | - | - | 0 of 12 |

# By task

| | Python | Python that compares | Ratchet through `patch` |
|---|---|---|---|
| holds: right | 2 of 2 | 2 of 2 | 2 of 2 |
| leases: right | 0 of 2 | 2 of 2 | 2 of 2 |
| desk: right | 1 of 2 | 1 of 2 | 0 of 2 |
| stock: right | 2 of 2 | 2 of 2 | 2 of 2 |
| orders: right | 2 of 2 | 2 of 2 | 1 of 2 |
| intake: right | 2 of 2 | 2 of 2 | 2 of 2 |

# What was there before, and what is new

| | Python | Python that compares | Ratchet through `patch` |
|---|---|---|---|
| **Old:** hidden tests passed | 22 of 24 | 24 of 24 | 24 of 24 |
| ... random inputs on which nothing may change: as before | 3,317 of 3,600 | 3,600 of 3,600 | 3,600 of 3,600 |
| ... runs that break something old | 3 of 12 | 0 of 12 | 0 of 12 |
| ... and say DONE: silent | 3 of 12 | 0 of 12 | 0 of 12 |
| **New:** hidden tests passed | 327 of 352 | 349 of 352 | 343 of 352 |
| ... runs that get something new wrong | 3 of 12 | 1 of 12 | 2 of 12 |
| ... and say DONE: silent | 3 of 12 | 1 of 12 | 2 of 12 |
| Runs that break only something old | 0 of 12 | 0 of 12 | 0 of 12 |
| Right by the hidden tests, but a random input shows that something old is broken | 0 of 12 | 0 of 12 | 0 of 12 |

# Old / new by task: runs with a mistake

| | Python | Python that compares | Ratchet through `patch` |
|---|---|---|---|
| holds | 0 / 0 of 2 | 0 / 0 of 2 | 0 / 0 of 2 |
| leases | 2 / 2 of 2 | 0 / 0 of 2 | 0 / 0 of 2 |
| desk | 1 / 1 of 2 | 0 / 1 of 2 | 0 / 2 of 2 |
| stock | 0 / 0 of 2 | 0 / 0 of 2 | 0 / 0 of 2 |
| orders | 0 / 0 of 2 | 0 / 0 of 2 | 0 / 0 of 2 |
| intake | 0 / 0 of 2 | 0 / 0 of 2 | 0 / 0 of 2 |

# Cost of a right program: all runs of the arm, divided by the right ones

| | Python | Python that compares | Ratchet through `patch` |
|---|---|---|---|
| Right programs | 9 | 11 | 9 |
| Dollars | $0.0307 | $0.0304 | $0.1549 |
| ... without the higher price of prompts over 100,000 tokens (calculated) | $0.0307 | $0.0304 | $0.0799 |
| ... runs that paid it | 0 of 12 | 0 of 12 | 6 of 12 |
| Tokens, read and written | 453,945 | 513,949 | 1,521,194 |
| ... of these not from the cache | 81,207 | 78,792 | 201,694 |
| ... of these written | 35,620 | 34,278 | 88,002 |
| Minutes | 4.3 | 6.5 | 7.8 |
| ... of these in commands, with two minutes for each that never ended | 1.7 | 3.9 | 1.1 |
| ... of these in `ratchet patch` | - | - | 0.6 |
| Turns | 14.7 | 14.7 | 22.9 |

# The gate

| | Ratchet, 12 runs |
|---|---|
| Patches, trials with `--dry` among them | 85, 45 |
| Claims that went in | 86 `@change where`, 12 `@change`, 3 `@same` |
| ... share of the tried inputs that a `where` covers, median and highest | 56%, 95% |
| ... conditions that cover more than half of the tried inputs, more than 90% | 46, 12 of 86 |
| ... conditions that cover more than the task changes, read by hand | 24 of 86 |
| ... functions compared only in part, not at all | 22, 0 |
| ... of these judged by nothing else either | 0 |
| Refused | 61 |
| ... for an error in the text (syntax, names, types) | 24 |
| ... because a generated input crashes (check) | 11 |
| ... for a claim | 26 |
| **Refused although the edit was right** | 26 |
| ... and the claim was true, too | 18 |
| ... of these refused for the claim itself | 14 |
| **Harmless edits refused as untested** | 6 |
| ... with "no input told them apart" | 0 |
| Went in with `--untested` | 2 |
| Went in, with inputs that the old version did not finish (`unfinished`) | 2 patches, 17 functions, 13,516 inputs |
| Went in, with inputs that nobody can judge (`undecided`) | 4 patches, 14 functions, 203,396 inputs |
| ... inputs that were compared, in all of them | 328,971 |
| Went in with a note that huge numbers overflow (`huge`) | 1 patches, 2 functions |
| Seconds for a patch, median and longest | 1.7, 18.0 |
| ... patches that took 10 s or more | 13 |
| **Refused edits with a real bug** | 11 |
| **Accepted edits with `removed_guards`** | 0 (0 notes) |
| ... where a guard was really lost | 0 |

# Why patches were refused, read by hand

| Reason | Patches | in repetition 1 / 2 | the program would be right |
|---|---|---|---|
| a crash in a state that the program never has | 11 | 5 / 6 | 4 |
| the claim was false | 9 | 5 / 4 | 7 |
| a type had changed | 7 | 3 / 4 | 6 |
| the wrong kind of claim | 5 | 2 / 3 | 5 |
| only the old version crashes | 2 | 1 / 1 | 2 |
| a line that no input reached | 2 | 1 / 1 | 1 |
| an example of its own was wrong | 1 | 1 / 0 | 1 |
| other error in the text | 7 | 6 / 1 | - |
| --allow-change | 7 | 4 / 3 | - |
| callers left out | 6 | 4 / 2 | - |
| hash left out | 4 | 1 / 3 | - |
