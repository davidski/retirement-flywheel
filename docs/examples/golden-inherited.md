# Golden example: inherited IRAs, single person, two years (2026-2027)

Synthetic household. Slice golden test (`tests/test_golden_inherited.py`), `Round_To` = $0.01 so
every line is exact cents. Worked from `flywheel/data/2026.toml` and `flywheel/data/2027.toml`. It covers SPEC 7.4: a
stretch IRA inherited before the plan (first RMD in plan year 1, Single Life factor falling 1 a
year), a 10-year IRA inherited during the plan (arrives at the end of its year: no RMD or
earnings, but a scheduled withdrawal may draw it; first schedule entry the next year), and the
scheduled withdrawal from an inherited IRA. No traditional or Roth IRA of the person's own.

## Inputs

| Input                                        | Value                                                                                                                                                  |
| -------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Person                                       | single, born 1980 (age 46 in 2026, 47 in 2027); no 65+ deductions                                                                                      |
| Stretch IRA `hstr`                           | inherited 2025, $200,000 at the start of 2026, 4% return; first RMD age = age in 2026 = 46                                                             |
| 10-year IRA `h10`                            | inherited 2026, $150,000 arrives at the end of 2026, 5% return, default schedule 1/10, 1/9, ... , 1/1; scheduled withdrawal $12,000 a year from age 46 |
| Taxable account                              | $40,000, 2% return, 50% of earnings qualified dividends                                                                                                |
| Living expenses                              | $30,000 a year, no inflation; automatic withdrawals off; `parity` off                                                                                  |
| Single Life factors (IRS Pub. 590-B Table I) | age 46: 40.0, age 47: 39.0                                                                                                                             |

## 2026 (age 46)

| Line                            | Working                                              |          Amount |
| ------------------------------- | ---------------------------------------------------- | --------------: |
| `hstr` RMD                      | 200,000.00 / 40.0                                    |        5,000.00 |
| `h10` start balance             | arrives at year end                                  |            0.00 |
| `h10` RMD                       | none in the arrival year                             |            0.00 |
| `h10` scheduled withdrawal      | age 46 reached; the arriving 150,000.00 is available |       12,000.00 |
| Taxable before earnings and tax | 40,000 + 5,000 + 12,000 - 30,000                     |       27,000.00 |
| Taxable earnings                | 2% x (40,000 + 27,000) / 2 = 2% x 33,500             |          670.00 |
| Qualified / interest            | 50% x 670 / 670 - 335                                | 335.00 / 335.00 |
| `hstr` earnings                 | 4% x (200,000 + 195,000) / 2 = 4% x 197,500          |        7,900.00 |
| `h10` earnings                  | arrival year                                         |            0.00 |
| Ordinary income                 | 5,000 + 12,000 + 335                                 |       17,335.00 |
| AGI                             | 17,335 + 335                                         |       17,670.00 |
| Deduction                       | standard only                                        |       16,100.00 |
| Taxable income                  | 17,670 - 16,100                                      |        1,570.00 |
| Ordinary taxable                | 1,570 - 335                                          |        1,235.00 |
| Ordinary tax                    | 10% x 1,235                                          |          123.50 |
| Qualified dividends             | in the 0% band                                       |            0.00 |
| **Federal tax**                 | 123.50 + 0 + 0                                       |      **123.50** |
| **End taxable**                 | 27,000 + 670 - 123.50                                |   **27,546.50** |
| **End `hstr`**                  | 200,000 - 5,000 + 7,900                              |  **202,900.00** |
| **End `h10`**                   | 0 + 150,000 - 12,000 + 0                             |  **138,000.00** |

## 2027 (age 47)

| Line                            | Working                                                                         |          Amount |
| ------------------------------- | ------------------------------------------------------------------------------- | --------------: |
| `h10` RMD                       | schedule entry 1 (the first year after the year inherited): 1/10 x 138,000.00   |       13,800.00 |
| `hstr` RMD                      | factor 40.0 - 1 = 39.0: 202,900.00 / 39.0 = 5,202.5641                          |        5,202.56 |
| Inherited RMDs                  | 13,800.00 + 5,202.56                                                            |       19,002.56 |
| `h10` scheduled withdrawal      | 138,000 - 13,800 = 124,200 available                                            |       12,000.00 |
| Taxable before earnings and tax | 27,546.50 + 19,002.56 + 12,000 - 30,000                                         |       28,549.06 |
| Taxable earnings                | 2% x (27,546.50 + 28,549.06) / 2 = 2% x 28,047.78 = 560.9556                    |          560.96 |
| Qualified / interest            | 50% x 560.96 / 560.96 - 280.48                                                  | 280.48 / 280.48 |
| `h10` earnings                  | 5% x (138,000 + 112,200) / 2 = 5% x 125,100                                     |        6,255.00 |
| `hstr` earnings                 | 4% x (202,900 + 197,697.44) / 2 = 4% x 200,298.72 = 8,011.9488                  |        8,011.95 |
| Ordinary income                 | 19,002.56 + 12,000 + 280.48                                                     |       31,283.04 |
| AGI                             | 31,283.04 + 280.48                                                              |       31,563.52 |
| Deduction                       | standard only                                                                   |       16,600.00 |
| Taxable income                  | 31,563.52 - 16,600                                                              |       14,963.52 |
| Ordinary taxable                | 14,963.52 - 280.48                                                              |       14,683.04 |
| Ordinary tax                    | 10% x 12,800 = 1,280.00; 12% x (14,683.04 - 12,800) = 12% x 1,883.04 = 225.9648 |        1,505.96 |
| Qualified dividends             | 14,963.52 is below the 0% band top (51,050)                                     |            0.00 |
| **Federal tax**                 | 1,505.96 + 0 + 0                                                                |    **1,505.96** |
| **End taxable**                 | 28,549.06 + 560.96 - 1,505.96                                                   |   **27,604.06** |
| **End `hstr`**                  | 202,900 - 5,202.56 + 8,011.95                                                   |  **205,709.39** |
| **End `h10`**                   | 138,000 - 13,800 - 12,000 + 6,255                                               |  **118,455.00** |

No warnings: the 10-year deadline of `h10` is the end of 2036.
