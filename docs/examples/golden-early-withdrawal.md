# Golden example: 10% early-withdrawal penalty, single person

Synthetic household. Slice golden tests (`tests/test_golden_early_withdrawal.py`). Worked from
`flywheel/data/2027.toml` (single: standard deduction $16,600; 10% bracket to $12,800 of taxable
income, then 12%; penalty 10%, age 59.5). It covers SPEC 8.4: the penalty on a scheduled draw, the age
boundary, and an automatic draw sized with the penalty inside the solve (8.3). No inflation, no
earnings on any account (return 0), so every line is a plain sum. Other cases (exemptions, parity,
Roth warning) are in `tests/test_early_withdrawal.py`.

Age rule (8.4): the engine has a birth year only, and an age is the age reached in the year. The penalty
applies while that age is below 59.5, so through 59, and stops in the year the age is 60. The law turns on
the day the owner reaches 59.5 (IRC 72(t)(2)(A)(i)), so the rule errs both ways: an owner born January to
June reaches 59.5 in the age-59 year, and that year's draws after that day are penalized here but not by
law; an owner born July to December reaches it in January to June of the age-60 year, and that year's
draws before that day escape the penalty here but not by law. A birth-month input would remove both.

## A. Scheduled draw across the boundary (`Round_To` = $0.01)

| Input            | Value                                                                       |
| ---------------- | --------------------------------------------------------------------------- |
| Person           | single, born 1968 (age 59 in 2027, 60 in 2028)                              |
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
| Person          | single, born 1968 (age 59 in 2027); one year                              |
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
