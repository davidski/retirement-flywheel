# Golden example: 10% early-withdrawal penalty, single person

Synthetic household. Slice golden tests (`tests/test_golden_early_withdrawal.py`). Worked from
`flywheel/data/2027.toml` (single: standard deduction $16,600; 10% bracket to $12,800 of taxable
income, then 12%; penalty 10%, age 59.5). It covers SPEC 8.4: the penalty on a scheduled draw, the age
boundary by birth month, and an automatic draw sized with the penalty inside the solve (8.3). No inflation, no
earnings on any account (return 0), so every line is a plain sum. Other cases (exemptions, parity,
survivor, Roth warning) are in `tests/test_early_withdrawal.py`.

Age rule (8.4): the penalty falls on the part of a year's draws that comes before the owner's 59.5 date.
The engine keeps a birth year and an optional birth month, and assumes birth on the 1st of the birth month
*m*, so 59.5 is reached on the 1st of month *m* + 6. The months of the year before that date are
*m* + 5 in the age-59 year (at most 12) and *m* - 7 in the age-60 year (at least 0); the penalty is that share
of the year's draws (pro rata, as if drawn evenly). Cases A and B use *m* = 7, where 59.5 falls on January 1
of the age-60 year: all of the age-59 year is penalized and none of the age-60 year, the whole-year rule.
Case C sets the month, and case B2 puts a part-year penalty inside the solve.

## A. Scheduled draw across the boundary (`Round_To` = $0.01)

| Input            | Value                                                                       |
| ---------------- | --------------------------------------------------------------------------- |
| Person           | single, born July 1968 (age 59 in 2027, 60 in 2028)                         |
| Traditional IRA  | $300,000, 0% return; scheduled withdrawal $20,000 a year from age 59        |
| Taxable account  | $50,000, 0% return                                                          |
| Living expenses  | $30,000 a year; automatic withdrawals off; `parity` off                     |

### 2027 (age 59: under 59.5)

| Line                     | Working                          |         Amount |
| ------------------------ | -------------------------------- | -------------: |
| Scheduled withdrawal     | 20,000 (IRA balance is ample)    |      20,000.00 |
| AGI                      | ordinary income only             |      20,000.00 |
| Taxable income           | 20,000 - 16,600                  |       3,400.00 |
| Ordinary tax             | 10% x 3,400                      |         340.00 |
| Early-withdrawal penalty | 10% x 20,000                     |       2,000.00 |
| **Total tax**            | 340 + 2,000                      |   **2,340.00** |
| **End taxable**          | 50,000 + 20,000 - 30,000 - 2,340 |  **37,660.00** |
| **End IRA**              | 300,000 - 20,000                 | **280,000.00** |

### 2028 (age 60: the penalty has stopped)

| Line                     | Working                                        |         Amount |
| ------------------------ | ---------------------------------------------- | -------------: |
| Ordinary tax             | same income and deduction as 2027: 10% x 3,400 |         340.00 |
| Early-withdrawal penalty | age 60                                         |           0.00 |
| **Total tax**            | 340 + 0                                        |     **340.00** |
| **End taxable**          | 37,660 + 20,000 - 30,000 - 340                 |  **27,320.00** |
| **End IRA**              | 280,000 - 20,000                               | **260,000.00** |

## B. Automatic draw covers the penalty (`Round_To` = $100, the default)

| Input           | Value                                                                     |
| --------------- | ------------------------------------------------------------------------- |
| Person          | single, born July 1968 (age 59 in 2027); one year                         |
| Traditional IRA | $300,000, 0% return; no scheduled withdrawal                              |
| Taxable account | $10,000, 0% return; minimum 0; automatic withdrawals on                   |
| Living expenses | $40,000                                                                   |

Shortfall before the draw W: 10,000 - 40,000 = -30,000, so the next trial is W = 30,000 + tax(W) (8.3).
Tax(W) is the ordinary tax on W - 16,600 plus 10% x W, each piece rounded to $100 (3.2): the 10%
bracket part 10% x 12,800 = 1,280 rounds to 1,300, and the 12% part is rounded on its own.

| Pass | Trial W | Taxable income | Ordinary tax                                | Penalty (10% x W) |   Tax | Next W = 30,000 + tax |
| ---: | ------: | -------------: | ------------------------------------------- | ----------------: | ----: | --------------------: |
|    1 |       0 |              0 | 0                                           |                 0 |     0 |                30,000 |
|    2 |  30,000 |         13,400 | 1,300 + r(12% x 600 = 72) = 100 -> 1,400    |             3,000 | 4,400 |                34,400 |
|    3 |  34,400 |         17,800 | 1,300 + r(12% x 5,000 = 600) = 600 -> 1,900 |  r(3,440) = 3,400 | 5,300 |                35,300 |
|    4 |  35,300 |         18,700 | 1,300 + r(12% x 5,900 = 708) = 700 -> 2,000 |  r(3,530) = 3,500 | 5,500 |                35,500 |
|    5 |  35,500 |         18,900 | 1,300 + r(12% x 6,100 = 732) = 700 -> 2,000 |  r(3,550) = 3,600 | 5,600 |                35,600 |
|    6 |  35,600 |         19,000 | 1,300 + r(12% x 6,200 = 744) = 700 -> 2,000 |  r(3,560) = 3,600 | 5,600 |                35,600 |

Pass 6 repeats W = 35,600 (the change from the prior pass is 0, within the $1 tolerance), so the solve
stops after 6 iterations. Halves round away from zero: 3,550 -> 3,600.

| Line                     | Working                          |      Amount |
| ------------------------ | -------------------------------- | ----------: |
| **Automatic withdrawal** | from the table                   |  **35,600** |
| AGI                      | the draw is the only income      |      35,600 |
| Taxable income           | 35,600 - 16,600                  |      19,000 |
| Ordinary tax             | 1,300 + 700                      |       2,000 |
| Early-withdrawal penalty | r(10% x 35,600 = 3,560)          |       3,600 |
| **Total tax**            | 2,000 + 3,600                    |   **5,600** |
| **End taxable**          | 10,000 + 35,600 - 40,000 - 5,600 |       **0** |
| **End IRA**              | 300,000 - 35,600                 | **264,400** |

Without the penalty in the solve, W would settle at 31,600 (tax 1,600 alone), and the penalty of
3,200 would then leave the taxable account 3,200 below its minimum.

## C. Birth month (`Round_To` = $0.01)

The scheduled draw of A ($20,000 a year, born 1968, so age 59 in 2027 and 60 in 2028), with the birth month
*m* set. Penalized months: 2027 (age 59) *m* + 5 up to 12; 2028 (age 60) *m* - 7 down to 0. Penalty =
10% x 20,000 x months / 12, rounded to the cent. Ordinary tax is 340 each year (A). Each end-taxable line is
the prior end + 20,000 - 30,000 - 340 - penalty.

| *m* | 59.5 date  | 2027 months | 2027 penalty             | 2028 months | 2028 penalty          | End taxable 2027 | End taxable 2028 |
| --- | ---------- | ----------: | ------------------------ | ----------: | --------------------- | ---------------: | ---------------: |
| 1   | Jul 1 2027 |           6 | 2,000 x 6/12 = 1,000.00  |           0 | 0                     |        38,660.00 |        28,320.00 |
| 6   | Dec 1 2027 |          11 | 2,000 x 11/12 = 1,833.33 |           0 | 0                     |        37,826.67 |        27,486.67 |
| 7   | Jan 1 2028 |          12 | 2,000.00                 |           0 | 0                     |        37,660.00 |        27,320.00 |
| 12  | Jun 1 2028 |          12 | 2,000.00                 |           5 | 2,000 x 5/12 = 833.33 |        37,660.00 |        26,486.67 |

For *m* = 1: 50,000 + 20,000 - 30,000 - 340 - 1,000 = 38,660; then 38,660 + 20,000 - 30,000 - 340 = 28,320.
For *m* = 12 in 2028: 37,660 + 20,000 - 30,000 - 340 - 833.33 = 26,486.67.

## B2. Automatic draw with a part-year penalty (`Round_To` = $100)

As B, but born December 1967: age 60 in 2027, and 59.5 is June 1 2027, so 5 of the 12 months are penalized
(*m* - 7 = 5). The penalty is 10% x W x 5/12. The solve is W = 30,000 + tax(W), with the ordinary tax as in B.

| Pass | Trial W | Taxable income | Ordinary tax                                | Penalty (10% x W x 5/12) |   Tax | Next W = 30,000 + tax |
| ---: | ------: | -------------: | ------------------------------------------- | -----------------------: | ----: | --------------------: |
|    1 |       0 |              0 | 0                                           |                        0 |     0 |                30,000 |
|    2 |  30,000 |         13,400 | 1,300 + r(12% x 600 = 72) = 100 -> 1,400    |         r(1,250) = 1,300 | 2,700 |                32,700 |
|    3 |  32,700 |         16,100 | 1,300 + r(12% x 3,300 = 396) = 400 -> 1,700 |       r(1,362.5) = 1,400 | 3,100 |                33,100 |
|    4 |  33,100 |         16,500 | 1,300 + r(12% x 3,700 = 444) = 400 -> 1,700 |      r(1,379.17) = 1,400 | 3,100 |                33,100 |

Pass 4 repeats W = 33,100, so the solve stops after 4 iterations.

| Line                     | Working                           |      Amount |
| ------------------------ | --------------------------------- | ----------: |
| **Automatic withdrawal** | from the table                    |  **33,100** |
| Taxable income           | 33,100 - 16,600                   |      16,500 |
| Ordinary tax             | 1,300 + 400                       |       1,700 |
| Early-withdrawal penalty | r(10% x 33,100 x 5/12 = 1,379.17) |       1,400 |
| **Total tax**            | 1,700 + 1,400                     |   **3,100** |
| **End taxable**          | 10,000 + 33,100 - 40,000 - 3,100  |       **0** |
| **End IRA**              | 300,000 - 33,100                  | **266,900** |

Born in January 1968 instead (age 59, 6 of 12 months), the draw settles at 33,500 with a penalty of 1,700
(10% x 33,500 x 6/12 = 1,675); born in July it is 35,600 with 3,600 (B).
