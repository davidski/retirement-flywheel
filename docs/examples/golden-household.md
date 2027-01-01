# Golden example: household (couple, death, survivor)

Synthetic household. Test: `tests/test_golden_household.py`. Worked from `flywheel/data/2026.toml` and
`flywheel/data/2027.toml`. The federal indexing rate is 0 (SPEC 8.1), so 2028 and 2029 use the 2027 figures
unchanged. `Round_To` = $0.01, `parity` off. Every amount is rounded to the cent where it is
computed (SPEC 3.2), halves away from zero, and later steps use the rounded value.

It covers: a joint return, then a single return for the survivor; per-person 65+ additions; the
senior deduction with its phase-out (2026 only); Social Security at claiming with delayed credits and
a half first year; the survivor taking the deceased's larger benefit; the Pub. 915 worksheet (50% and
85% tiers, and the 85% cap); a pension with a survivor share, other income that survives in full, and
earned income that ends; RMDs, with the survivor's age driving the deceased's IRA.

## Inputs

| Input                               | Value                                                                          |
| ----------------------------------- | ------------------------------------------------------------------------------ |
| Person 1                            | born 1952 (74 in 2026), dies at 76 (last income year 2028); RMD start age 73   |
| Person 2                            | born 1956 (70 in 2026); RMD start age 73; FRA 66 years 4 months = 796 months   |
| Plan                                | 2026-2029; filing joint until the year after the first death, single from 2029 |
| IRA 1 (person 1) / IRA 2 (person 2) | $300,000 / $100,000, 0% return                                                 |
| IRA 1 scheduled withdrawal          | $60,000 a year, ages 74-75                                                     |
| Taxable account                     | $200,000, 0% return                                                            |
| Living expenses                     | $80,000 a year, no inflation                                                   |
| Person 1 Social Security            | already started: $30,000 now, COLA 2%                                          |
| Person 2 Social Security            | PIA $20,000, born in July, claims at 70 (2026): 6 months paid, COLA 2%         |
| Pension (person 1)                  | $24,000, no change, from age 70, survivor share 50%                            |
| Other income (person 1)             | $5,000, +3% a year, from age 70, survivor share 100% (default)                 |
| Earned income (person 2)            | $30,000, ages 60-70                                                            |

## Tax figures used

| Figure                                   |     2026 (file) |   2027 (file); also 2028 | 2029 (2027 figures) |
| ---------------------------------------- | --------------: | -----------------------: | ------------------: |
| Standard deduction                       |    32,200 joint |             33,200 joint |       16,600 single |
| 65+ addition                             |      1,650 each |               1,700 each |   2,100 (unmarried) |
| Senior deduction (before phase-out)      |      6,000 each |               6,000 each |   none (after 2028) |
| 12% bracket starts                       |          24,800 |                   25,600 |              12,800 |
| 22% bracket starts                       |         100,800 |                  104,050 |              52,025 |
| Uniform Lifetime factor                  |   25.5 (age 74) | 24.6 (age 75), 23.7 (76) |       26.5 (age 73) |
| Social Security base / additional amount | 32,000 / 12,000 |          32,000 / 12,000 |      25,000 / 9,000 |

Senior deduction phase-out, each person: 6,000 − 6% × (AGI − 150,000 joint), not below 0.
Pub. 915 worksheet: provisional income P = half of benefits + other income. Taxable = the smaller of
85% of benefits and [the smaller of half the benefits and half of min(P − base, additional)] +
85% × max(0, P − base − additional).

## 2026 (ages 74 and 70, joint)

| Line                         | Working                                                                       |                      Amount |
| ---------------------------- | ----------------------------------------------------------------------------- | --------------------------: |
| RMD, IRA 1                   | 300,000 / 25.5 = 11,764.7058                                                  |                   11,764.71 |
| RMD, IRA 2                   | person 2 is 70, start age 73                                                  |                           0 |
| Scheduled withdrawal, IRA 1  | person 1 is 74                                                                |                   60,000.00 |
| Pension / other / earned     | start-year amounts, earned still paid at 70                                   |     24,000 / 5,000 / 30,000 |
| Social Security, person 1    | started: entered amount                                                       |                   30,000.00 |
| Social Security, person 2    | factor 1 + 44 months × 2/3% = 1.293333; 20,000 × 1.293333 = 25,866.67; 6/12   |                   12,933.34 |
| Other income before benefits | 24,000 + 5,000 + 30,000 + 11,764.71 + 60,000                                  |                  130,764.71 |
| Half of benefits             | (30,000 + 12,933.34) / 2                                                      |                   21,466.67 |
| Provisional income           | 21,466.67 + 130,764.71 = 152,231.38; minus base 32,000                        |             120,231.38 over |
| 50% tier                     | half of min(120,231.38, 12,000) = 6,000 (below half of benefits)              |                    6,000.00 |
| 85% tier                     | 0.85 × (120,231.38 − 12,000) = 91,996.673                                     |                   91,996.67 |
| Taxable benefits             | tiers 97,996.67 exceed the cap 0.85 × 42,933.34 = 36,493.339                  |                   36,493.34 |
| AGI                          | 130,764.71 + 36,493.34                                                        |                  167,258.05 |
| Senior deduction             | each: 6,000 − 0.06 × 17,258.05 = 4,964.517; two people                        |                    9,929.03 |
| Deduction                    | 32,200 + 2 × 1,650 + 9,929.034 = 45,429.034                                   |                   45,429.03 |
| Taxable income               | 167,258.05 − 45,429.03                                                        |                  121,829.02 |
| Federal tax                  | 10% × 24,800 = 2,480.00; 12% × 76,000 = 9,120.00; 22% × 21,029.02 = 4,626.384 |                   16,226.38 |
| **End taxable**              | 200,000 + 42,933.34 + 59,000 + 11,764.71 + 60,000 − 80,000 − 16,226.38        |              **277,471.67** |
| **End IRA 1 / IRA 2**        | 300,000 − 11,764.71 − 60,000 / unchanged                                      | **228,235.29 / 100,000.00** |

## 2027 (ages 75 and 71, joint)

| Line                         | Working                                                                                          |                        Amount |
| ---------------------------- | ------------------------------------------------------------------------------------------------ | ----------------------------: |
| RMD, IRA 1                   | 228,235.29 / 24.6 = 9,277.857                                                                    |                      9,277.86 |
| Scheduled withdrawal         | age 75 is the last paid age                                                                      |                     60,000.00 |
| Pension / other / earned     | 24,000; 5,000 × 1.03; person 2 is past 70                                                        |            24,000 / 5,150 / 0 |
| Social Security              | 30,000 × 1.02 = 30,600.00; 25,866.67 × 1.02 = 26,384.0034 (full year, from the full 2026 amount) |         30,600.00 / 26,384.00 |
| Other income before benefits | 24,000 + 5,150 + 9,277.86 + 60,000                                                               |                     98,427.86 |
| Half of benefits / over base | 28,492.00; 28,492.00 + 98,427.86 − 32,000                                                        |                     94,919.86 |
| Tiers                        | 6,000.00; 0.85 × 82,919.86 = 70,481.881; sum 76,481.88                                           | cap 0.85 × 56,984 = 48,436.40 |
| Taxable benefits             |                                                                                                  |                     48,436.40 |
| AGI                          | 98,427.86 + 48,436.40                                                                            |                    146,864.26 |
| Senior deduction             | AGI is below 150,000: no phase-out, 2 × 6,000                                                    |                     12,000.00 |
| Deduction                    | 33,200 + 2 × 1,700 + 12,000                                                                      |                     48,600.00 |
| Taxable income               | 146,864.26 − 48,600                                                                              |                     98,264.26 |
| Federal tax                  | 10% × 25,600 = 2,560.00; 12% × 72,664.26 = 8,719.711                                             |                     11,279.71 |
| **End taxable**              | 277,471.67 + 56,984 + 29,150 + 9,277.86 + 60,000 − 80,000 − 11,279.71                            |                **341,603.82** |
| **End IRA 1**                | 228,235.29 − 9,277.86 − 60,000                                                                   |                **158,957.43** |

## 2028 (ages 76 and 72, joint; person 1's last year)

| Line                         | Working                                                                    |                Amount |
| ---------------------------- | -------------------------------------------------------------------------- | --------------------: |
| RMD, IRA 1                   | 158,957.43 / 23.7 = 6,707.056                                              |              6,707.06 |
| Scheduled withdrawal         | age 76 is past the end age                                                 |                     0 |
| Pension / other              | 24,000; 5,150 × 1.03 = 5,304.50                                            |     24,000 / 5,304.50 |
| Social Security              | 30,600 × 1.02; 26,384.00 × 1.02 = 26,911.68                                | 31,212.00 / 26,911.68 |
| Other income before benefits | 24,000 + 5,304.50 + 6,707.06                                               |             36,011.56 |
| Half of benefits / over base | 29,061.84; 29,061.84 + 36,011.56 − 32,000                                  |             33,073.40 |
| Tiers                        | 6,000.00; 0.85 × (33,073.40 − 12,000) = 17,912.39; below the cap 49,405.13 |             23,912.39 |
| AGI                          | 36,011.56 + 23,912.39                                                      |             59,923.95 |
| Deduction                    | 33,200 + 3,400 + 12,000 (no phase-out)                                     |             48,600.00 |
| Taxable income               | 59,923.95 − 48,600                                                         |             11,323.95 |
| Federal tax                  | 10% × 11,323.95 = 1,132.395 (half up)                                      |              1,132.40 |
| **End taxable**              | 341,603.82 + 58,123.68 + 29,304.50 + 6,707.06 − 80,000 − 1,132.40          |        **354,606.66** |
| **End IRA 1**                | 158,957.43 − 6,707.06                                                      |        **152,250.37** |

## 2029 (person 1 died at 76; person 2 is 73, single)

| Line                               | Working                                                                                                          |                     Amount |
| ---------------------------------- | ---------------------------------------------------------------------------------------------------------------- | -------------------------: |
| Filing status                      | the year after the first death                                                                                   |                     single |
| RMD, IRA 1 (inherited by person 2) | person 2's age 73: 152,250.37 / 26.5 = 5,745.296 (not person 1's age 77, factor 22.9)                            |                   5,745.30 |
| RMD, IRA 2                         | 100,000 / 26.5 = 3,773.585                                                                                       |                   3,773.58 |
| Pension                            | 24,000 × 50% survivor share                                                                                      |                  12,000.00 |
| Other income                       | 5,304.50 × 1.03 = 5,463.635; survivor share 100%                                                                 |                   5,463.64 |
| Social Security                    | own 26,911.68 × 1.02 = 27,449.91; deceased's 31,212.00 × 1.02 = 31,836.24; the larger is paid, the smaller stops |                  31,836.24 |
| Other income before benefits       | 12,000 + 5,463.64 + 9,518.88                                                                                     |                  26,982.52 |
| Half of benefits / over base       | 15,918.12; 15,918.12 + 26,982.52 − 25,000                                                                        |                  17,900.64 |
| Tiers                              | half of min(17,900.64, 9,000) = 4,500; 0.85 × 8,900.64 = 7,565.544                                               |                  12,065.54 |
| AGI                                | 26,982.52 + 12,065.54                                                                                            |                  39,048.06 |
| Deduction                          | single 16,600 + 2,100 (65+); the senior deduction ended after 2028                                               |                  18,700.00 |
| Taxable income                     | 39,048.06 − 18,700                                                                                               |                  20,348.06 |
| Federal tax                        | 10% × 12,800 = 1,280.00; 12% × 7,548.06 = 905.767                                                                |                   2,185.77 |
| **End taxable**                    | 354,606.66 + 31,836.24 + 17,463.64 + 9,518.88 − 80,000 − 2,185.77                                                |             **331,239.65** |
| **End IRA 1 / IRA 2**              | 152,250.37 − 5,745.30 / 100,000 − 3,773.58                                                                       | **146,505.07 / 96,226.42** |
