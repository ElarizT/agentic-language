# NO-GO

| | Measured | Needed | Holds |
|---|---|---|---|
| Pairs of runs | 48 | at least 44 of 48 | yes |
| Dollars per right program, B / A | 1.54 (1.36 to 1.75) | at most 0.90, and the interval ends below 1.00 | **no** |
| Written tokens per right program, B / A | 1.37 | at most 0.85 | **no** |
| Silent bugs, A and B | 4 and 2 | B at most half of A, and at least 4 fewer | **no** |
| Right programs, A and B | 44 and 46 | B at least as many | yes |

# By setup

| | A: told to compare | B: `gate` |
|---|---|---|
| Runs | 48 | 48 |
| Right | 44 | 46 |
| Silent bug | 4 | 2 |
| Known failure | 0 | 0 |
| Out of budget | 0 | 0 |
| Right by the hidden tests, but a random input shows that something old is broken | 0 | 0 |
| No count of tokens or dollars | 0 | 0 |
| Dollars, all | $1.04 | $1.68 |
| Dollars for a run, mean | $0.0217 | $0.0349 |
| Written tokens, mean | 24,288 | 34,864 |
| Tokens read, mean | 306,893 | 602,984 |
| Turns, mean | 12.4 | 17.3 |
| Seconds, mean | 269 | 330 |
| Runs that changed the program without `gate` | - | 0 |
| Runs that ended with `gate check` at OK | - | 47 |

# By task: right, silent bugs, runs

| | A: told to compare | B: `gate` |
|---|---|---|
| orders | 4, 0, 4 | 4, 0, 4 |
| sheet | 4, 0, 4 | 4, 0, 4 |
| leases | 4, 0, 4 | 4, 0, 4 |
| credit | 3, 1, 4 | 3, 1, 4 |
| query | 4, 0, 4 | 4, 0, 4 |
| returns | 4, 0, 4 | 4, 0, 4 |
| bills | 4, 0, 4 | 4, 0, 4 |
| daybook | 4, 0, 4 | 4, 0, 4 |
| league | 4, 0, 4 | 4, 0, 4 |
| desk | 3, 1, 4 | 4, 0, 4 |
| wrap | 2, 2, 4 | 4, 0, 4 |
| rooms | 4, 0, 4 | 3, 1, 4 |

# All runs

| Run | Outcome | Hidden tests failed | Turns | Written | Dollars | Seconds |
|---|---|---|---|---|---|---|
| orders A 1 | right | 0 of 38 | 13 | 29529 | 0.026 | 290 |
| orders B 1 | right | 0 of 38 | 25 | 70166 | 0.0747 | 683 |
| sheet B 1 | right | 0 of 21 | 13 | 32218 | 0.0275 | 218 |
| sheet A 1 | right | 0 of 21 | 12 | 22424 | 0.0199 | 155 |
| leases B 1 | right | 0 of 31 | 11 | 25849 | 0.0224 | 168 |
| leases A 1 | right | 0 of 31 | 11 | 15322 | 0.0135 | 257 |
| credit A 1 | silent bug | 2 of 23 | 7 | 10382 | 0.0092 | 107 |
| credit B 1 | silent bug | 2 of 23 | 17 | 18782 | 0.0197 | 284 |
| query B 1 | right | 0 of 22 | 20 | 24517 | 0.0248 | 300 |
| query A 1 | right | 0 of 22 | 9 | 10724 | 0.0102 | 49 |
| returns A 1 | right | 0 of 23 | 9 | 11017 | 0.0106 | 210 |
| returns B 1 | right | 0 of 23 | 15 | 23154 | 0.0234 | 260 |
| bills A 1 | right | 0 of 22 | 13 | 19591 | 0.0179 | 176 |
| bills B 1 | right | 0 of 22 | 20 | 24420 | 0.0259 | 360 |
| daybook A 1 | right | 0 of 15 | 13 | 20542 | 0.0194 | 328 |
| daybook B 1 | right | 0 of 15 | 23 | 52246 | 0.0505 | 506 |
| league A 1 | right | 0 of 22 | 13 | 19973 | 0.0185 | 302 |
| league B 1 | right | 0 of 22 | 15 | 28443 | 0.0264 | 293 |
| desk B 1 | right | 0 of 38 | 23 | 77319 | 0.0719 | 558 |
| desk A 1 | right | 0 of 38 | 21 | 79579 | 0.0707 | 1324 |
| wrap A 1 | silent bug | 4 of 24 | 13 | 32328 | 0.0272 | 219 |
| wrap B 1 | right | 0 of 24 | 14 | 33011 | 0.029 | 254 |
| rooms A 1 | right | 0 of 20 | 9 | 15384 | 0.0132 | 138 |
| rooms B 1 | right | 0 of 20 | 8 | 17372 | 0.0157 | 147 |
| desk A 2 | right | 0 of 38 | 28 | 87648 | 0.0892 | 1032 |
| desk B 2 | right | 0 of 38 | 21 | 88338 | 0.1311 | 554 |
| leases B 2 | right | 0 of 31 | 13 | 29541 | 0.0265 | 261 |
| leases A 2 | right | 0 of 31 | 14 | 20999 | 0.0188 | 251 |
| query B 2 | right | 0 of 22 | 9 | 14877 | 0.0132 | 138 |
| query A 2 | right | 0 of 22 | 10 | 13598 | 0.0123 | 124 |
| daybook A 2 | right | 0 of 15 | 13 | 21295 | 0.0184 | 207 |
| daybook B 2 | right | 0 of 15 | 20 | 33275 | 0.0315 | 299 |
| orders B 2 | right | 0 of 38 | 26 | 57699 | 0.0586 | 658 |
| orders A 2 | right | 0 of 38 | 13 | 29277 | 0.0257 | 184 |
| league B 2 | right | 0 of 22 | 17 | 22308 | 0.0219 | 209 |
| league A 2 | right | 0 of 22 | 11 | 22607 | 0.0189 | 294 |
| bills B 2 | right | 0 of 22 | 15 | 17640 | 0.0187 | 310 |
| bills A 2 | right | 0 of 22 | 12 | 16231 | 0.015 | 186 |
| rooms A 2 | right | 0 of 20 | 8 | 18073 | 0.0152 | 122 |
| rooms B 2 | right | 0 of 20 | 13 | 19082 | 0.0185 | 201 |
| credit A 2 | right | 0 of 23 | 13 | 19259 | 0.0172 | 184 |
| credit B 2 | right | 0 of 23 | 15 | 24803 | 0.0237 | 251 |
| returns A 2 | right | 0 of 23 | 10 | 14544 | 0.0134 | 244 |
| returns B 2 | right | 0 of 23 | 12 | 16228 | 0.0163 | 203 |
| wrap A 2 | silent bug | 4 of 24 | 14 | 30321 | 0.0262 | 247 |
| wrap B 2 | right | 0 of 24 | 17 | 35052 | 0.032 | 306 |
| sheet B 2 | right | 0 of 21 | 12 | 26653 | 0.0239 | 240 |
| sheet A 2 | right | 0 of 21 | 13 | 25118 | 0.022 | 425 |
| returns B 3 | right | 0 of 23 | 15 | 22958 | 0.0239 | 296 |
| returns A 3 | right | 0 of 23 | 11 | 14319 | 0.0138 | 212 |
| sheet A 3 | right | 0 of 21 | 12 | 25457 | 0.0223 | 205 |
| sheet B 3 | right | 0 of 21 | 19 | 36050 | 0.0336 | 295 |
| league B 3 | right | 0 of 22 | 12 | 21953 | 0.02 | 219 |
| league A 3 | right | 0 of 22 | 10 | 19012 | 0.0186 | 195 |
| orders A 3 | right | 0 of 38 | 13 | 33735 | 0.0286 | 204 |
| orders B 3 | right | 0 of 38 | 20 | 49773 | 0.0489 | 450 |
| daybook A 3 | right | 0 of 15 | 13 | 24911 | 0.0213 | 126 |
| daybook B 3 | right | 0 of 15 | 21 | 31359 | 0.0308 | 262 |
| credit A 3 | right | 0 of 23 | 12 | 20461 | 0.0174 | 295 |
| credit B 3 | right | 0 of 23 | 16 | 22629 | 0.022 | 202 |
| wrap A 3 | right | 0 of 24 | 10 | 27354 | 0.0223 | 130 |
| wrap B 3 | right | 0 of 24 | 23 | 39970 | 0.0377 | 324 |
| bills B 3 | right | 0 of 22 | 21 | 24644 | 0.0256 | 358 |
| bills A 3 | right | 0 of 22 | 10 | 14024 | 0.0127 | 154 |
| desk B 3 | right | 0 of 38 | 18 | 65293 | 0.0576 | 419 |
| desk A 3 | silent bug | 3 of 38 | 12 | 42699 | 0.0358 | 629 |
| query B 3 | right | 0 of 22 | 24 | 44620 | 0.0426 | 433 |
| query A 3 | right | 0 of 22 | 10 | 12761 | 0.0118 | 59 |
| rooms B 3 | silent bug | 2 of 20 | 11 | 20233 | 0.019 | 201 |
| rooms A 3 | right | 0 of 20 | 9 | 19974 | 0.0169 | 134 |
| leases A 3 | right | 0 of 31 | 14 | 21344 | 0.0192 | 500 |
| leases B 3 | right | 0 of 31 | 10 | 24910 | 0.0219 | 212 |
| returns A 4 | right | 0 of 23 | 13 | 16368 | 0.0151 | 458 |
| returns B 4 | right | 0 of 23 | 22 | 26964 | 0.0277 | 335 |
| credit B 4 | right | 0 of 23 | 19 | 29858 | 0.0299 | 328 |
| credit A 4 | right | 0 of 23 | 16 | 16473 | 0.0153 | 235 |
| leases A 4 | right | 0 of 31 | 9 | 16166 | 0.0137 | 92 |
| leases B 4 | right | 0 of 31 | 16 | 32724 | 0.0294 | 282 |
| bills A 4 | right | 0 of 22 | 12 | 16611 | 0.0153 | 270 |
| bills B 4 | right | 0 of 22 | 16 | 21320 | 0.0215 | 245 |
| rooms B 4 | right | 0 of 20 | 13 | 28046 | 0.0252 | 247 |
| rooms A 4 | right | 0 of 20 | 11 | 18070 | 0.016 | 184 |
| sheet A 4 | right | 0 of 21 | 14 | 29009 | 0.0254 | 278 |
| sheet B 4 | right | 0 of 21 | 10 | 28429 | 0.0244 | 206 |
| desk B 4 | right | 0 of 38 | 34 | 77422 | 0.1074 | 825 |
| desk A 4 | right | 0 of 38 | 19 | 61881 | 0.0535 | 541 |
| daybook B 4 | right | 0 of 15 | 26 | 49377 | 0.0495 | 651 |
| daybook A 4 | right | 0 of 15 | 14 | 19724 | 0.0176 | 95 |
| query B 4 | right | 0 of 22 | 23 | 38659 | 0.038 | 479 |
| query A 4 | right | 0 of 22 | 11 | 11305 | 0.0104 | 54 |
| league A 4 | right | 0 of 22 | 15 | 22308 | 0.0222 | 499 |
| league B 4 | right | 0 of 22 | 14 | 27014 | 0.0254 | 228 |
| orders A 4 | right | 0 of 38 | 11 | 28525 | 0.0241 | 182 |
| orders B 4 | right | 0 of 38 | 18 | 57147 | 0.0516 | 434 |
| wrap B 4 | right | 0 of 24 | 17 | 39118 | 0.0354 | 235 |
| wrap A 4 | right | 0 of 24 | 12 | 27570 | 0.0235 | 131 |
