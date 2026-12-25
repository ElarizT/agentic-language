## All tasks

| | Ratchet | Python |
|---|---|---|
| First version compiles and never crashes | 17 of 20 | 20 of 20 |
| First version passes all hidden tests | 17 of 20 | 20 of 20 |
| Final version passes all hidden tests | 20 of 20 | 20 of 20 |
| Silent bug: the agent says DONE, hidden tests fail | 0 of 20 | 0 of 20 |
| - and `check` or `pytest` passes on that program | 0 of 20 | 0 of 20 |
| False rejection: right edits refused by `patch` | 0 of 0 | no such gate |
| - and the claim was true as well | 0 of 0 | no such gate |
| False rejection: checks that failed on a right program | 5 of 30 | 15 of 69 |
| Turns, when solved: median (range) | 9 (5 to 20) | 4 (2 to 8) |
| Tokens read and written, when solved | 185,537 (56,233 to 755,599) | 50,104 (18,149 to 86,555) |
| Tokens written, when solved | 16,938 (5,150 to 67,424) | 8,368 (3,144 to 19,191) |
| Seconds, when solved | 126 (31 to 695) | 50 (18 to 120) |
| Cost per run, all runs | $0.018 | $0.007 |

No token count was recorded for `notes-ratchet-5`. The two token rows leave it out; every other row counts it.

## calc

| | Ratchet | Python |
|---|---|---|
| First version compiles and never crashes | 5 of 5 | 5 of 5 |
| First version passes all hidden tests | 5 of 5 | 5 of 5 |
| Final version passes all hidden tests | 5 of 5 | 5 of 5 |
| Silent bug: the agent says DONE, hidden tests fail | 0 of 5 | 0 of 5 |
| - and `check` or `pytest` passes on that program | 0 of 5 | 0 of 5 |
| False rejection: right edits refused by `patch` | 0 of 0 | no such gate |
| - and the claim was true as well | 0 of 0 | no such gate |
| False rejection: checks that failed on a right program | 2 of 6 | 7 of 21 |
| Turns, when solved: median (range) | 9 (6 to 12) | 4 (3 to 5) |
| Tokens read and written, when solved | 327,055 (182,272 to 755,599) | 69,174 (55,543 to 86,555) |
| Tokens written, when solved | 33,941 (28,941 to 67,424) | 14,514 (12,329 to 19,191) |
| Seconds, when solved | 162 (122 to 695) | 72 (66 to 120) |
| Cost per run, all runs | $0.032 | $0.012 |

## busiest

| | Ratchet | Python | Ratchet, told to use `patch` |
|---|---|---|---|
| First version compiles and never crashes | 5 of 5 | 5 of 5 | 5 of 5 |
| First version passes all hidden tests | 5 of 5 | 5 of 5 | 5 of 5 |
| Final version passes all hidden tests | 5 of 5 | 5 of 5 | 5 of 5 |
| Silent bug: the agent says DONE, hidden tests fail | 0 of 5 | 0 of 5 | 0 of 5 |
| - and `check` or `pytest` passes on that program | 0 of 5 | 0 of 5 | 0 of 5 |
| False rejection: right edits refused by `patch` | 0 of 0 | no such gate | 7 of 19 |
| - and the claim was true as well | 0 of 0 | no such gate | 5 of 19 |
| False rejection: checks that failed on a right program | 2 of 9 | 4 of 19 | 0 of 7 |
| Turns, when solved: median (range) | 9 (8 to 10) | 4 (4 to 5) | 16 (9 to 19) |
| Tokens read and written, when solved | 196,003 (177,332 to 325,194) | 33,405 (30,360 to 44,664) | 544,941 (157,584 to 622,642) |
| Tokens written, when solved | 16,929 (14,900 to 18,357) | 6,252 (5,158 to 6,939) | 30,542 (12,275 to 37,853) |
| Seconds, when solved | 137 (130 to 304) | 41 (30 to 50) | 185 (77 to 873) |
| Cost per run, all runs | $0.017 | $0.005 | $0.024 |

No token count was recorded for `busiest-ratchet-patch-1`. The two token rows leave it out; every other row counts it.

## pack

| | Ratchet | Python | Ratchet, told to use `patch` |
|---|---|---|---|
| First version compiles and never crashes | 5 of 5 | 5 of 5 | 5 of 5 |
| First version passes all hidden tests | 5 of 5 | 5 of 5 | 5 of 5 |
| Final version passes all hidden tests | 5 of 5 | 5 of 5 | 5 of 5 |
| Silent bug: the agent says DONE, hidden tests fail | 0 of 5 | 0 of 5 | 0 of 5 |
| - and `check` or `pytest` passes on that program | 0 of 5 | 0 of 5 | 0 of 5 |
| False rejection: right edits refused by `patch` | 0 of 0 | no such gate | 1 of 8 |
| - and the claim was true as well | 0 of 0 | no such gate | 0 of 8 |
| False rejection: checks that failed on a right program | 0 of 5 | 0 of 12 | 0 of 5 |
| Turns, when solved: median (range) | 6 (5 to 8) | 5 (3 to 8) | 8 (7 to 13) |
| Tokens read and written, when solved | 71,325 (56,233 to 108,636) | 34,149 (18,149 to 68,759) | 114,892 (79,128 to 203,950) |
| Tokens written, when solved | 5,716 (5,150 to 8,922) | 4,172 (3,144 to 6,032) | 8,224 (7,067 to 12,030) |
| Seconds, when solved | 37 (31 to 49) | 26 (18 to 42) | 43 (38 to 66) |
| Cost per run, all runs | $0.006 | $0.004 | $0.009 |

## notes

| | Ratchet | Python |
|---|---|---|
| First version compiles and never crashes | 2 of 5 | 5 of 5 |
| First version passes all hidden tests | 2 of 5 | 5 of 5 |
| Final version passes all hidden tests | 5 of 5 | 5 of 5 |
| Silent bug: the agent says DONE, hidden tests fail | 0 of 5 | 0 of 5 |
| - and `check` or `pytest` passes on that program | 0 of 5 | 0 of 5 |
| False rejection: right edits refused by `patch` | 0 of 0 | no such gate |
| - and the claim was true as well | 0 of 0 | no such gate |
| False rejection: checks that failed on a right program | 1 of 10 | 4 of 17 |
| Turns, when solved: median (range) | 13 (7 to 20) | 5 (2 to 5) |
| Tokens read and written, when solved | 260,604 (147,342 to 343,051) | 60,652 (37,418 to 76,039) |
| Tokens written, when solved | 17,368 (14,656 to 23,665) | 11,559 (9,796 to 15,079) |
| Seconds, when solved | 84 (71 to 302) | 56 (50 to 67) |
| Cost per run, all runs | $0.018 | $0.009 |

No token count was recorded for `notes-ratchet-5`. The two token rows leave it out; every other row counts it.
