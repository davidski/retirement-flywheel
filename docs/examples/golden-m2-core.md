# Golden example M2-core: single retiree, three years (2026-2028)

Synthetic household. Milestone 2 core golden test (`tests/test_golden_m2_core.py`).
Worked from `flywheel/data/2026.toml` and `flywheel/data/2027.toml`; 2028 has no data file, so its
federal figures are the 2027 figures indexed (SPEC sec. 8.1). One person, so
the single-filer rules only. Every amount is rounded to `Round_To` = $100 where
it is computed (SPEC sec. 3.2), halves away from zero, and later steps use the
rounded value.

It covers: an RMD, expenses with inflation, a temporary expense, a growing
scheduled Roth withdrawal, earnings on the average balance (SPEC sec. 4.1),
the senior-deduction phase-out, indexing after the last data year, and an
automatic withdrawal whose fixed-point solve (SPEC sec. 8.3) takes 1, 4, and 6
passes.

## Inputs

| Input                                      | Value                                                   |
| ------------------------------------------ | ------------------------------------------------------- |
| Filing status                              | single, born 1953 (age 73 in 2026; RMD start age 73)    |
| Plan                                       | 2026, 2027, 2028                                        |
| Traditional IRA, Dec 31 2025               | $500,000, 5% return                                     |
| Roth IRA, Dec 31 2025                      | $100,000, 4% return                                     |
| Roth scheduled withdrawal                  | $5,000 from age 74, growing 10% a year                  |
| Taxable account, start of 2026             | $60,000, 2% return; 50% of earnings qualified dividends |
| Taxable minimum (automatic withdrawals on) | $5,000                                                  |
| Withdrawal order                           | IRA, then Roth (only the IRA is drawn here)             |
| Living expenses                            | $56,000 in 2026, inflation 3% a year                    |
| Temporary expense                          | $25,000 in 2028 only                                    |
| Federal indexing rate after 2027           | 3%                                                      |
| `Round_To`                                 | $100; `parity` off                                      |

## Tax figures used

| Figure                              |   2026 (file) |   2027 (file) | 2028 (2027 indexed 3%)                        |
| ----------------------------------- | ------------: | ------------: | --------------------------------------------- |
| Standard deduction                  |        16,100 |        16,600 | 16,600 × 1.03 = 17,098 → 17,100 (nearest 50)  |
| 65+ addition                        |         2,050 |         2,100 | 2,100 × 1.03 = 2,163 → 2,150 (nearest 50)     |
| Senior deduction (before phase-out) |         6,000 |         6,000 | 6,000 (tax year ≤ 2028; not indexed)          |
| 12% bracket starts                  |        12,400 |        12,800 | 12,800 × 1.03 = 13,184 → 13,200 (nearest 100) |
| 22% bracket starts                  |        50,400 |        52,025 | 52,025 × 1.03 = 53,585.75 → 53,600            |
| 0% LTCG band ends                   |        49,450 |        51,050 | 51,050 × 1.03 = 52,581.50 → 52,600            |
| RMD factor (Uniform Lifetime)       | 26.5 (age 73) | 25.5 (age 74) | 24.6 (age 75)                                 |

Senior deduction phase-out: 6,000 − 6% × (AGI − 75,000), not below 0.

## 2026 (age 73)

| Line                                                  | Working                                                 |                     Amount |
| ----------------------------------------------------- | ------------------------------------------------------- | -------------------------: |
| Start balances                                        | IRA / Roth / taxable                                    | 500,000 / 100,000 / 60,000 |
| RMD                                                   | 500,000 / 26.5 = 18,867.92                              |                     18,900 |
| Scheduled Roth withdrawal                             | age 73 is before 74                                     |                          0 |
| Living expenses                                       | year 1, not inflated                                    |                     56,000 |
| Taxable before earnings, automatic withdrawal and tax | 60,000 + 18,900 − 56,000                                |                     22,900 |
| Taxable earnings                                      | 2% × (60,000 + 22,900) / 2 = 2% × 41,450 = 829          |                        800 |
| Qualified dividends                                   | 50% × 800                                               |                        400 |
| Interest (ordinary)                                   | 800 − 400                                               |                        400 |
| IRA earnings                                          | 5% × (500,000 + 481,100) / 2 = 5% × 490,550 = 24,527.50 |                     24,500 |
| Roth earnings                                         | 4% × (100,000 + 100,000) / 2                            |                      4,000 |
| Ordinary income                                       | 18,900 + 400                                            |                     19,300 |
| AGI                                                   | 19,300 + 400                                            |                     19,700 |
| Senior deduction                                      | AGI below 75,000, no phase-out                          |                      6,000 |
| Deduction                                             | 16,100 + 2,050 + 6,000 = 24,150                         |                     24,200 |
| Taxable income                                        | max(0, 19,700 − 24,200)                                 |                          0 |
| Federal tax (ordinary, LTCG, NIIT)                    | no taxable income; AGI below 200,000                    |                          0 |
| Automatic withdrawal                                  | shortfall 5,000 − (22,900 + 800 − 0) < 0                |                          0 |
| Solver passes                                         | W = 0 gives W = 0                                       |                          1 |
| **End taxable**                                       | 22,900 + 800 − 0                                        |                 **23,700** |
| **End IRA**                                           | 500,000 − 18,900 + 24,500                               |                **505,600** |
| **End Roth**                                          | 100,000 + 4,000                                         |                **104,000** |

## 2027 (age 74)

| Line                                                  | Working                                            |                     Amount |
| ----------------------------------------------------- | -------------------------------------------------- | -------------------------: |
| Start balances                                        | IRA / Roth / taxable                               | 505,600 / 104,000 / 23,700 |
| RMD                                                   | 505,600 / 25.5 = 19,827.45                         |                     19,800 |
| Scheduled Roth withdrawal                             | age 74 reached; first year pays the entered amount |                      5,000 |
| Living expenses                                       | 56,000 × 1.03 = 57,680                             |                     57,700 |
| Taxable before earnings, automatic withdrawal and tax | 23,700 + 19,800 + 5,000 − 57,700                   |                     −9,200 |

Automatic withdrawal from the IRA (SPEC sec. 8.3). For a trial withdrawal W:
shortfall = 5,000 − (−9,200 + taxable earnings − federal tax); the next W is
the shortfall rounded to 100. Taxable earnings use W in the average (SPEC sec.
4.1) and are 0 while the taxable end before earnings is not above 0. The 2027
deduction is 16,600 + 2,100 + 6,000 = 24,700 (AGI stays below 75,000).

| Pass |   W in | Taxable earnings                      | Qualified / interest |    AGI | Taxable income |                          Tax |                    Shortfall = W out |
| ---: | -----: | ------------------------------------- | -------------------- | -----: | -------------: | ---------------------------: | -----------------------------------: |
|    1 |      0 | taxable end before earnings −9,200: 0 | 0 / 0                | 19,800 |              0 |                            0 |       5,000 + 9,200 − 0 + 0 = 14,200 |
|    2 | 14,200 | 2% × (23,700 + 5,000) / 2 = 287 → 300 | 200 / 100            | 34,300 |          9,600 |      10% × 9,400 = 940 → 900 |   5,000 + 9,200 − 300 + 900 = 14,800 |
|    3 | 14,800 | 2% × (23,700 + 5,600) / 2 = 293 → 300 | 200 / 100            | 34,900 |         10,200 |         10% × 10,000 = 1,000 | 5,000 + 9,200 − 300 + 1,000 = 14,900 |
|    4 | 14,900 | 2% × (23,700 + 5,700) / 2 = 294 → 300 | 200 / 100            | 35,000 |         10,300 | 10% × 10,100 = 1,010 → 1,000 |           14,900, same as W in: stop |

(Qualified = 50% × 300 = 150, which rounds up to 200; interest = 300 − 200 = 100.
AGI = 19,800 RMD + W + interest + qualified. Ordinary taxable = taxable income −
qualified.)

| Line                           | Working                                                 |      Amount |
| ------------------------------ | ------------------------------------------------------- | ----------: |
| Automatic withdrawal (IRA)     | solver result, 4 passes                                 |      14,900 |
| Taxable earnings               | pass 4                                                  |         300 |
| Interest / qualified dividends | 300 − 200 / 50% × 300 = 150 rounded                     |   100 / 200 |
| Ordinary income                | 19,800 + 14,900 + 100                                   |      34,800 |
| AGI                            | 34,800 + 200                                            |      35,000 |
| Deduction                      | 16,600 + 2,100 + 6,000                                  |      24,700 |
| Taxable income                 | 35,000 − 24,700                                         |      10,300 |
| Ordinary taxable               | 10,300 − 200                                            |      10,100 |
| Tax at 10%                     | 10% × 10,100 = 1,010 (below the 12,800 bracket start)   |       1,000 |
| Qualified dividends at 0%      | 51,050 − 10,100 = 40,950 of room, 200 used              |           0 |
| NIIT                           | AGI below 200,000                                       |           0 |
| **Federal tax**                | 1,000 + 0 + 0                                           |   **1,000** |
| IRA end before earnings        | 505,600 − 19,800 − 14,900                               |     470,900 |
| IRA earnings                   | 5% × (505,600 + 470,900) / 2 = 5% × 488,250 = 24,412.50 |      24,400 |
| Roth end before earnings       | 104,000 − 5,000                                         |      99,000 |
| Roth earnings                  | 4% × (104,000 + 99,000) / 2 = 4% × 101,500 = 4,060      |       4,100 |
| **End taxable**                | −9,200 + 14,900 + 300 − 1,000                           |   **5,000** |
| **End IRA**                    | 470,900 + 24,400                                        | **495,300** |
| **End Roth**                   | 99,000 + 4,100                                          | **103,100** |

## 2028 (age 75), federal figures indexed

| Line                                                  | Working                                       |                    Amount |
| ----------------------------------------------------- | --------------------------------------------- | ------------------------: |
| Start balances                                        | IRA / Roth / taxable                          | 495,300 / 103,100 / 5,000 |
| RMD                                                   | 495,300 / 24.6 = 20,134.15                    |                    20,100 |
| Scheduled Roth withdrawal                             | 5,000 × 1.10                                  |                     5,500 |
| Living expenses                                       | 57,700 (no temporary expense) × 1.03 = 59,431 |                    59,400 |
| Temporary expense                                     | 2028 only                                     |                    25,000 |
| Taxable before earnings, automatic withdrawal and tax | 5,000 + 20,100 + 5,500 − 59,400 − 25,000      |                   −53,800 |

Same solve: shortfall = 5,000 − (−53,800 + taxable earnings − tax). Deduction =
17,100 + 2,150 + senior deduction, rounded to 100. Brackets: 10% to 13,200, 12%
to 53,600, 22% above (to far past this income). Qualified dividends are taxed
at 15% above 52,600 of taxable income; 15% of 100 = 15 rounds to 0.

| Pass |   W in | Taxable earnings                      | Qualified / interest |    AGI |            Senior deduction |       Deduction | Taxable income | Ordinary tax                  |                     Shortfall = W out |
| ---: | -----: | ------------------------------------- | -------------------- | -----: | --------------------------: | --------------: | -------------: | ----------------------------- | ------------------------------------: |
|    1 |      0 | end before earnings −53,800: 0        | 0 / 0                | 20,100 |                       6,000 |          25,300 |              0 | 0                             |       5,000 + 53,800 − 0 + 0 = 58,800 |
|    2 | 58,800 | 2% × (5,000 + 5,000) / 2 = 100        | 50 → 100 / 0         | 79,000 |  6,000 − 6% × 4,000 = 5,760 | 25,010 → 25,000 |         54,000 | 1,300 + 4,800 + 100 = 6,200   | 5,000 + 53,800 − 100 + 6,200 = 64,900 |
|    3 | 64,900 | 2% × (5,000 + 11,100) / 2 = 161 → 200 | 100 / 100            | 85,200 | 6,000 − 6% × 10,200 = 5,388 | 24,638 → 24,600 |         60,600 | 1,300 + 4,800 + 1,500 = 7,600 | 5,000 + 53,800 − 200 + 7,600 = 66,200 |
|    4 | 66,200 | 2% × (5,000 + 12,400) / 2 = 174 → 200 | 100 / 100            | 86,500 | 6,000 − 6% × 11,500 = 5,310 | 24,560 → 24,600 |         61,900 | 1,300 + 4,800 + 1,800 = 7,900 | 5,000 + 53,800 − 200 + 7,900 = 66,500 |
|    5 | 66,500 | 2% × (5,000 + 12,700) / 2 = 177 → 200 | 100 / 100            | 86,800 | 6,000 − 6% × 11,800 = 5,292 | 24,542 → 24,500 |         62,300 | 1,300 + 4,800 + 1,900 = 8,000 | 5,000 + 53,800 − 200 + 8,000 = 66,600 |
|    6 | 66,600 | 2% × (5,000 + 12,800) / 2 = 178 → 200 | 100 / 100            | 86,900 | 6,000 − 6% × 11,900 = 5,286 | 24,536 → 24,500 |         62,400 | 1,300 + 4,800 + 1,900 = 8,000 |            66,600, same as W in: stop |

(Ordinary tax in pass 6: ordinary taxable = 62,400 − 100 = 62,300; 10% × 13,200 =
1,320 → 1,300; 12% × (53,600 − 13,200) = 12% × 40,400 = 4,848 → 4,800; 22% ×
(62,300 − 53,600) = 22% × 8,700 = 1,914 → 1,900. In pass 2 the 22% part is 22% ×
300 = 66 → 100; in pass 3, 22% × 6,900 = 1,518 → 1,500; in pass 4, 22% × 8,200 =
1,804 → 1,800; in pass 5, 22% × 8,600 = 1,892 → 1,900. AGI = 20,100 RMD + W +
interest + qualified.)

| Line                           | Working                                                 |      Amount |
| ------------------------------ | ------------------------------------------------------- | ----------: |
| Automatic withdrawal (IRA)     | solver result, 6 passes                                 |      66,600 |
| Taxable earnings               | pass 6                                                  |         200 |
| Interest / qualified dividends | 100 / 100                                               |   100 / 100 |
| Ordinary income                | 20,100 + 66,600 + 100                                   |      86,800 |
| AGI                            | 86,800 + 100                                            |      86,900 |
| Senior deduction               | 6,000 − 6% × (86,900 − 75,000) = 6,000 − 714            |       5,286 |
| Deduction                      | 17,100 + 2,150 + 5,286 = 24,536                         |      24,500 |
| Taxable income                 | 86,900 − 24,500                                         |      62,400 |
| Ordinary taxable               | 62,400 − 100                                            |      62,300 |
| Ordinary tax                   | 1,300 + 4,800 + 1,900                                   |       8,000 |
| Qualified dividends at 15%     | 15% × 100 = 15                                          |           0 |
| NIIT                           | AGI below 200,000                                       |           0 |
| **Federal tax**                | 8,000 + 0 + 0                                           |   **8,000** |
| IRA end before earnings        | 495,300 − 20,100 − 66,600                               |     408,600 |
| IRA earnings                   | 5% × (495,300 + 408,600) / 2 = 5% × 451,950 = 22,597.50 |      22,600 |
| Roth end before earnings       | 103,100 − 5,500                                         |      97,600 |
| Roth earnings                  | 4% × (103,100 + 97,600) / 2 = 4% × 100,350 = 4,014      |       4,000 |
| **End taxable**                | −53,800 + 66,600 + 200 − 8,000                          |   **5,000** |
| **End IRA**                    | 408,600 + 22,600                                        | **431,200** |
| **End Roth**                   | 97,600 + 4,000                                          | **101,600** |
