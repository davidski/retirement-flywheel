# Golden example conversions: contributions, QCD, Joint Life RMD, Roth conversions (2026-2028)

Synthetic household. Golden test for the conversions slice (`tests/test_golden_conversions.py`).
Worked from `flywheel/data/2026.toml` and `flywheel/data/2027.toml`; the federal indexing rate is 0, so 2028 uses the 2027
figures unchanged (SPEC sec. 8.1). One person, so the single-filer rules only. `Round_To` = $0.01: every amount
is rounded to the cent where it is computed (SPEC sec. 3.2), halves away from zero, and later steps use the
rounded value. The taxable account earns 0% so that the cash flows stay readable.

It covers: a deductible IRA contribution and a Roth contribution (SPEC 7.1), a Joint Life RMD (SPEC 7.3), a
QCD that counts toward the RMD (7.5) and whose exclusion is reduced by the deductible contributions made from
age 70½ (IRC 408(d)(8)(A), last sentence), calculated Roth conversions into a conversion account with an opening
balance, and a scheduled withdrawal from the conversion account (7.6), with the tax paid from the taxable account.

## Inputs

| Input                           | Value                                                                                           |
| ------------------------------- | ----------------------------------------------------------------------------------------------- |
| Filing status                   | single, born 1953 (age 73 in 2026; RMD start age 73)                                            |
| Plan                            | 2026, 2027, 2028                                                                                |
| Traditional IRA, Dec 31 2025    | $300,000, 5% return; sole beneficiary a spouse born 1966 (13 years younger)                     |
| IRA contribution                | $6,000 from age 73 to 74, growing 10% a year (deductible)                                       |
| Roth IRA, Dec 31 2025           | $50,000, 4% return; contribution $1,000 a year, no change                                       |
| Conversion account, Dec 31 2025 | $20,000, 6% return; scheduled withdrawal $5,000 from age 75                                     |
| Taxable account, start of 2026  | $100,000, 0% return                                                                             |
| Living expenses                 | $30,000 a year, no inflation                                                                    |
| Calculated conversion           | IRA to conversion account: $30,000 at age 73, +10% a year, to age 75                            |
| QCD                             | $10,000 a year from the IRA, from age 73 for 2 years (limit $111,000 in 2026, $114,000 in 2027) |
| `Round_To`                      | $0.01; federal indexing rate 0; `parity` off                                                    |

## Figures used

| Figure                                               |                            2026 |                            2027 | 2028 (2027 unindexed) |
| ---------------------------------------------------- | ------------------------------: | ------------------------------: | --------------------: |
| Joint Life factor (owner age, spouse age)            |                  (73, 60): 28.6 |                  (74, 61): 27.7 |        (75, 62): 26.8 |
| Standard deduction + 65+ addition + senior deduction | 16,100 + 2,050 + 6,000 = 24,150 | 16,600 + 2,100 + 6,000 = 24,700 |                24,700 |
| 12% bracket starts                                   |                          12,400 |                          12,800 |                12,800 |

AGI is far below $75,000, so the senior deduction is not phased out.

**QCD offset (IRC 408(d)(8)(A), last sentence).** The QCD excluded from income is reduced by the deductible IRA
contributions for years the owner is 70½ or older, less the reductions already made in earlier years. The owner
is 73 and 74 when contributing, so both contributions count; there is no pre-plan offset. The reduced part is
taxable like an IRA distribution; the whole QCD still goes to charity (no cash to the taxable account).

| Year | Offset before (prior offset + this year's contribution) |    QCD | Not excluded | Excluded | Offset after |
| ---- | ------------------------------------------------------: | -----: | -----------: | -------: | -----------: |
| 2026 |                                               0 + 6,000 | 10,000 |        6,000 |    4,000 |            0 |
| 2027 |                                               0 + 6,600 | 10,000 |        6,600 |    3,400 |            0 |
| 2028 |                                                   0 + 0 |      0 |            0 |        0 |            0 |

*Revision (milestone 3 integration).* This example first excluded the whole QCD. A confirmed review finding
added the offset above, so the 2026 and 2027 income, tax, and taxable balances changed (2028 changes only in the
taxable balance it carries). Balances of the IRA, Roth, and conversion account are unchanged: the taxable account
earns 0%, so nothing else depends on it. The spouse is more than 10 years younger
(13 years), so Table II applies (IRS Pub. 590-B Table II; 26 CFR 1.401(a)(9)-9(d)).

## 2026 (age 73)

| Line                                     | Working                                                                        |                              Amount |
| ---------------------------------------- | ------------------------------------------------------------------------------ | ----------------------------------: |
| Start balances                           | IRA / Roth / conversion / taxable                                              | 300,000 / 50,000 / 20,000 / 100,000 |
| IRA contribution                         | amount at start age                                                            |                               6,000 |
| Roth contribution                        |                                                                                |                               1,000 |
| RMD                                      | 300,000 / 28.6 = 10,489.5104                                                   |                           10,489.51 |
| QCD                                      | 10,000 (eligible: age 73 ≥ 70.5; below the limit)                              |                              10,000 |
| IRA pays toward the RMD                  | larger of RMD and QCD                                                          |                           10,489.51 |
| Taxable RMD, paid to the taxable account | 10,489.51 − 10,000                                                             |                              489.51 |
| Available to convert                     | 300,000 + 6,000 − 10,489.51 (no scheduled withdrawal)                          |                          295,510.49 |
| Conversion                               | start amount, below the available                                              |                              30,000 |
| IRA before earnings                      | 295,510.49 − 30,000                                                            |                          265,510.49 |
| IRA earnings                             | 5% × (300,000 + 265,510.49) / 2 = 5% × 282,755.245 = 14,137.76225              |                           14,137.76 |
| IRA end                                  | 265,510.49 + 14,137.76                                                         |                          279,648.25 |
| Roth before earnings; earnings, end      | 50,000 + 1,000 = 51,000; 4% × (50,000 + 51,000) / 2 = 2,020; 51,000 + 2,020    |                           53,020.00 |
| Conversion account before earnings       | 20,000 + 30,000                                                                |                              50,000 |
| Conversion account earnings, end         | 6% × (20,000 + 50,000) / 2 = 2,100; 50,000 + 2,100                             |                           52,100.00 |
| QCD not excluded                         | offset 6,000 (contribution at 73)                                              |                               6,000 |
| Ordinary income                          | 489.51 + 6,000 (QCD not excluded) + 30,000 − 6,000 (deducted IRA contribution) |                           30,489.51 |
| AGI, deduction, taxable income           | 30,489.51; 24,150; 6,339.51                                                    |                            6,339.51 |
| Federal tax                              | 10% × 6,339.51 = 633.951                                                       |                              633.95 |
| Taxable end                              | 100,000 + 489.51 − 7,000 − 30,000 − 633.95                                     |                           62,855.56 |

## 2027 (age 74)

| Line                             | Working                                                                  |                                   Amount |
| -------------------------------- | ------------------------------------------------------------------------ | ---------------------------------------: |
| Start balances                   | IRA / Roth / conversion / taxable                                        | 279,648.25 / 53,020 / 52,100 / 62,855.56 |
| IRA contribution                 | 6,000 × 1.10                                                             |                                    6,600 |
| Roth contribution                |                                                                          |                                    1,000 |
| RMD                              | 279,648.25 / 27.7 = 10,095.5974                                          |                                10,095.60 |
| QCD, taxable RMD                 | 10,000; 10,095.60 − 10,000                                               |                                    95.60 |
| Conversion                       | 30,000 × 1.10 (available 276,152.65)                                     |                                   33,000 |
| IRA before earnings              | 279,648.25 + 6,600 − 10,095.60 − 33,000                                  |                               243,152.65 |
| IRA earnings, end                | 5% × (279,648.25 + 243,152.65) / 2 = 13,070.0225; 243,152.65 + 13,070.02 |                               256,222.67 |
| Roth earnings, end               | 4% × (53,020 + 54,020) / 2 = 2,140.80; 54,020 + 2,140.80                 |                                56,160.80 |
| Conversion account earnings, end | 6% × (52,100 + 85,100) / 2 = 4,116; 85,100 + 4,116                       |                                89,216.00 |
| QCD not excluded                 | offset 6,600 (contribution at 74; 2026's offset is used up)              |                                    6,600 |
| Ordinary income                  | 95.60 + 6,600 + 33,000 − 6,600                                           |                                33,095.60 |
| Taxable income                   | 33,095.60 − 24,700                                                       |                                 8,395.60 |
| Federal tax                      | 10% × 8,395.60 = 839.56 (below the 12% bracket at 12,800)                |                                   839.56 |
| Taxable end                      | 62,855.56 + 95.60 − 7,600 − 30,000 − 839.56                              |                                24,511.60 |

## 2028 (age 75)

| Line                               | Working                                                                  |                                      Amount |
| ---------------------------------- | ------------------------------------------------------------------------ | ------------------------------------------: |
| Start balances                     | IRA / Roth / conversion / taxable                                        | 256,222.67 / 56,160.80 / 89,216 / 24,511.60 |
| IRA contribution                   | age 75 is past the end age 74                                            |                                           0 |
| Roth contribution                  |                                                                          |                                       1,000 |
| RMD                                | 256,222.67 / 26.8 = 9,560.5474                                           |                                    9,560.55 |
| QCD                                | the stream ran 2 years                                                   |                                           0 |
| Conversion                         | 33,000 × 1.10                                                            |                                      36,300 |
| IRA before earnings                | 256,222.67 − 9,560.55 − 36,300                                           |                                  210,362.12 |
| IRA earnings, end                  | 5% × (256,222.67 + 210,362.12) / 2 = 11,664.6198; 210,362.12 + 11,664.62 |                                  222,026.74 |
| Roth earnings, end                 | 4% × (56,160.80 + 57,160.80) / 2 = 2,266.432; 57,160.80 + 2,266.43       |                                   59,427.23 |
| Conversion account withdrawal      | scheduled, age 75                                                        |                                       5,000 |
| Conversion account before earnings | 89,216 + 36,300 − 5,000                                                  |                                     120,516 |
| Conversion account earnings, end   | 6% × (89,216 + 120,516) / 2 = 6,291.96; 120,516 + 6,291.96               |                                  126,807.96 |
| Ordinary income                    | 9,560.55 + 36,300 (the withdrawal is untaxed)                            |                                   45,860.55 |
| Taxable income                     | 45,860.55 − 24,700                                                       |                                   21,160.55 |
| Federal tax                        | 10% × 12,800 = 1,280; 12% × 8,360.55 = 1,003.266 → 1,003.27              |                                    2,283.27 |
| Taxable end                        | 24,511.60 + 9,560.55 + 5,000 − 1,000 − 30,000 − 2,283.27                 |                                    5,788.88 |

The three years finish with IRA 222,026.74, Roth 59,427.23, conversion account 126,807.96 and taxable 5,788.88,
and no warnings.
