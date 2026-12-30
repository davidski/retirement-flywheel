# Golden example M4: plan against baseline, summary metrics (2026-2028)

Synthetic single filer. Golden test for scenario comparison (`tests/test_golden_m4.py`). Worked from
`flywheel/data/2026.toml` and `flywheel/data/2027.toml`; the federal indexing rate is 0, so 2028 uses the 2027 tax figures.
`Round_To` = $1, so every amount is rounded to the dollar where it is computed, halves away from zero (SPEC sec.
3.2); later steps use the rounded value. One person, so single-filer rules.

The **plan** converts $200,000, then $50,000, then $30,000 from the traditional IRA to the conversion account. The
**baseline** (SPEC 9.1) is the same scenario without conversions. Nothing else differs, so the baseline's conversion
account stays at 0. The example shows: a conversion year that loses the $6,000 senior deduction to its phase-out and
pays NIIT, an IRMAA surcharge two years later, and each summary metric (SPEC 9.2, 9.3) for both cases.

## Inputs

| Input                          | Value                                                                                                                                      |
| ------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------ |
| Filing status                  | single, born 1953 (age 73 in 2026; RMD start age 73, Uniform factors 26.5, 25.5, 24.6)                                                     |
| Plan                           | 2026, 2027, 2028                                                                                                                           |
| Traditional IRA, Dec 31 2025   | $900,000, 5% return                                                                                                                        |
| Conversion account             | $0, 5% return                                                                                                                              |
| Taxable account, start of 2026 | $400,000, 3% return, all of it ordinary interest (qualified share 0)                                                                       |
| Living expenses                | $60,000 in 2026, inflation 2% (61,200; 62,424)                                                                                             |
| Conversions (plan only)        | 2026: 200,000; 2027: 50,000; 2028: 30,000                                                                                                  |
| State                          | flat 5% of federal AGI, no deduction or exemption                                                                                          |
| Medicare                       | on: IRMAA from two years earlier, added to living expenses; prior-year MAGIs 0, so no surcharge in 2026-2027                               |
| Output settings                | real discount rate 3%, heirs' tax rate 20%, heirs' divisor 14.8 (one-year estimate), draw-down `even`, heirs' discount rate = inflation 2% |
| `Round_To`                     | $1; federal indexing rate 0; `parity` off                                                                                                  |

## Figures used

| Figure                                     |                                    2026 |                                    2027 | 2028 (2027 unindexed) |
| ------------------------------------------ | --------------------------------------: | --------------------------------------: | --------------------: |
| Standard deduction + 65+ addition          |                 16,100 + 2,050 = 18,150 |                 16,600 + 2,100 = 18,700 |                18,700 |
| Senior deduction, before phase-out         |                                   6,000 |                                   6,000 |                 6,000 |
| 10% / 12% / 22% / 24% / 32% bracket starts | 0 / 12,400 / 50,400 / 105,700 / 201,775 | 0 / 12,800 / 52,025 / 109,125 / 208,325 |          same as 2027 |

The senior deduction is cut by 6% of AGI over $75,000 (IRC 151(d)(5)(C)(iii)), not below 0.

**IRMAA for 2028** uses 2026 MAGI and the 2027 table indexed once at 2% (SPEC 6.1, 3.2): thresholds to $0.10, monthly
increments to $1. 2027 single thresholds 112,000 / 141,000 / 177,000 / 212,000 give 114,240 / 143,820 / 180,540 /
216,240. The 2027 Part B tier totals 83.70, 209.40, 335.00, 460.60 give increments 83.70, 125.70, 125.60, 125.60,
which index to 85, 128, 128, 128.

## Plan, year by year

### 2026 (age 73)

| Line                               | Working                                                                                          |                Amount |
| ---------------------------------- | ------------------------------------------------------------------------------------------------ | --------------------: |
| Start balances                     | taxable / IRA / conversion                                                                       | 400,000 / 900,000 / 0 |
| RMD                                | 900,000 / 26.5 = 33,962.26                                                                       |                33,962 |
| Conversion                         | below the 866,038 available                                                                      |               200,000 |
| IRA before earnings, earnings, end | 900,000 − 33,962 − 200,000 = 666,038; 5% × (900,000 + 666,038) / 2 = 39,150.95; 666,038 + 39,151 |               705,189 |
| Conversion account earnings, end   | 5% × (0 + 200,000) / 2 = 5,000; 200,000 + 5,000                                                  |               205,000 |
| Taxable cash before earnings       | 400,000 + 33,962 − 60,000                                                                        |               373,962 |
| Taxable earnings (all interest)    | 3% × (400,000 + 373,962) / 2 = 11,609.43                                                         |                11,609 |
| AGI                                | 33,962 + 200,000 + 11,609                                                                        |               245,571 |
| Senior deduction                   | 6,000 − 6% × (245,571 − 75,000) = 6,000 − 10,234.26, not below 0                                 |                     0 |
| Deduction, taxable income          | 18,150 + 0; 245,571 − 18,150                                                                     |       18,150; 227,421 |
| Ordinary tax                       | 1,240 + 4,560 + 12,166 + 23,058 + 8,207                                                          |                49,231 |
|                                    | 10% × 12,400; 12% × 38,000; 22% × 55,300; 24% × 96,075; 32% × 25,646 = 8,206.72                  |                       |
| NIIT                               | 3.8% × min(11,609, 245,571 − 200,000) = 441.14                                                   |                   441 |
| Federal tax                        | 49,231 + 441                                                                                     |                49,672 |
| State tax                          | 5% × 245,571 = 12,278.55                                                                         |                12,279 |
| Taxable end                        | 373,962 + 11,609 − 49,672 − 12,279                                                               |               323,620 |

### 2027 (age 74)

| Line                      | Working                                                                           |                      Amount |
| ------------------------- | --------------------------------------------------------------------------------- | --------------------------: |
| Start balances            | taxable / IRA / conversion                                                        | 323,620 / 705,189 / 205,000 |
| RMD, conversion           | 705,189 / 25.5 = 27,654.47; entered                                               |              27,654; 50,000 |
| IRA before earnings, end  | 705,189 − 27,654 − 50,000 = 627,535; 5% × (705,189 + 627,535) / 2 = 33,318.1; sum |                     660,853 |
| Conversion account end    | 205,000 + 50,000 = 255,000; 5% × (205,000 + 255,000) / 2 = 11,500; sum            |                     266,500 |
| Taxable cash, earnings    | 323,620 + 27,654 − 61,200 = 290,074; 3% × (323,620 + 290,074) / 2 = 9,205.41      |                       9,205 |
| AGI                       | 27,654 + 50,000 + 9,205                                                           |                      86,859 |
| Senior deduction          | 6,000 − 6% × (86,859 − 75,000) = 6,000 − 711.54 = 5,288.46                        |                    5,288.46 |
| Deduction, taxable income | 18,700 + 5,288.46 = 23,988.46; 86,859 − 23,988                                    |              23,988; 62,871 |
| Ordinary tax              | 10% × 12,800 = 1,280; 12% × 39,225 = 4,707; 22% × 10,846 = 2,386.12               |                       8,373 |
| NIIT                      | AGI is below 200,000                                                              |                           0 |
| State tax                 | 5% × 86,859 = 4,342.95                                                            |                       4,343 |
| Taxable end               | 290,074 + 9,205 − 8,373 − 4,343                                                   |                     286,563 |

### 2028 (age 75)

| Line                                        | Working                                                                            |                      Amount |
| ------------------------------------------- | ---------------------------------------------------------------------------------- | --------------------------: |
| Start balances                              | taxable / IRA / conversion                                                         | 286,563 / 660,853 / 266,500 |
| IRMAA                                       | 2026 MAGI 245,571 is above 216,240, so tier 4: (85 + 128 + 128 + 128) × 12         |                       5,628 |
| Living expenses                             | 62,424 + 5,628                                                                     |                      68,052 |
| RMD, conversion                             | 660,853 / 24.6 = 26,863.54; entered                                                |              26,864; 30,000 |
| IRA before earnings, end                    | 660,853 − 26,864 − 30,000 = 603,989; 5% × (660,853 + 603,989) / 2 = 31,621.05; sum |                     635,610 |
| Conversion account end                      | 266,500 + 30,000 = 296,500; 5% × (266,500 + 296,500) / 2 = 14,075; sum             |                     310,575 |
| Taxable cash, earnings                      | 286,563 + 26,864 − 68,052 = 245,375; 3% × (286,563 + 245,375) / 2 = 7,979.07       |                       7,979 |
| AGI                                         | 26,864 + 30,000 + 7,979                                                            |                      64,843 |
| Senior deduction, deduction, taxable income | 6,000 (AGI under 75,000); 18,700 + 6,000 = 24,700; 64,843 − 24,700                 |       6,000; 24,700; 40,143 |
| Ordinary tax                                | 1,280 + 12% × 27,343 = 3,281.16                                                    |                       4,561 |
| State tax                                   | 5% × 64,843 = 3,242.15                                                             |                       3,242 |
| Taxable end                                 | 245,375 + 7,979 − 4,561 − 3,242                                                    |                     245,551 |

## Baseline, year by year

The baseline has no conversion and no IRMAA: 2026 MAGI is 45,571, below the first tier.

| Year |                     RMD |                    IRA end | Taxable cash; earnings                      |                      AGI |               Deduction | Taxable income |                         Ordinary tax | State |                                Taxable end |
| ---- | ----------------------: | -------------------------: | ------------------------------------------- | -----------------------: | ----------------------: | -------------: | -----------------------------------: | ----: | -----------------------------------------: |
| 2026 | 900,000 / 26.5 = 33,962 | 866,038 + 44,151 = 910,189 | 373,962; 11,609                             | 33,962 + 11,609 = 45,571 | 18,150 + 6,000 = 24,150 |         21,421 |  1,240 + 12% × 9,021 = 1,083 → 2,323 | 2,279 | 373,962 + 11,609 − 2,323 − 2,279 = 380,969 |
| 2027 | 910,189 / 25.5 = 35,694 | 874,495 + 44,617 = 919,112 | 380,969 + 35,694 − 61,200 = 355,463; 11,046 | 35,694 + 11,046 = 46,740 | 18,700 + 6,000 = 24,700 |         22,040 |  1,280 + 12% × 9,240 = 1,109 → 2,389 | 2,337 | 355,463 + 11,046 − 2,389 − 2,337 = 361,783 |
| 2028 | 919,112 / 24.6 = 37,362 | 881,750 + 45,022 = 926,772 | 361,783 + 37,362 − 62,424 = 336,721; 10,478 | 37,362 + 10,478 = 47,840 |                  24,700 |         23,140 | 1,280 + 12% × 10,340 = 1,241 → 2,521 | 2,392 | 336,721 + 10,478 − 2,521 − 2,392 = 342,286 |

IRA earnings: 5% × (900,000 + 866,038) / 2 = 44,150.95; 5% × (910,189 + 874,495) / 2 = 44,617.1; 5% × (919,112 +
881,750) / 2 = 45,021.55. Taxable earnings: 3% × (400,000 + 373,962) / 2 = 11,609.43; 3% × (380,969 + 355,463) / 2 =
11,046.48; 3% × (361,783 + 336,721) / 2 = 10,477.56.

## Summary metrics (SPEC 9.2)

Lifetime figures are plain sums of the rounded years. **After-tax income** is RPM's definition: earnings of all
accounts + Social Security + pensions and other income − federal and state tax. Here that is earnings − tax (no
income streams), and it is not spendable income.

| Year | Plan: earnings (taxable + IRA + conversion) |                Plan: tax | Plan: after-tax income | Baseline: earnings       | Baseline: tax | Baseline: after-tax income |
| ---- | ------------------------------------------- | -----------------------: | ---------------------: | ------------------------ | ------------: | -------------------------: |
| 2026 | 11,609 + 39,151 + 5,000 = 55,760            | 49,672 + 12,279 = 61,951 |                 −6,191 | 11,609 + 44,151 = 55,760 |         4,602 |                     51,158 |
| 2027 | 9,205 + 33,318 + 11,500 = 54,023            |   8,373 + 4,343 = 12,716 |                 41,307 | 11,046 + 44,617 = 55,663 |         4,726 |                     50,937 |
| 2028 | 7,979 + 31,621 + 14,075 = 53,675            |    4,561 + 3,242 = 7,803 |                 45,872 | 10,478 + 45,022 = 55,500 |         4,913 |                     50,587 |

| Metric                          | Working                                                          |      Plan |  Baseline | Plan − baseline |
| ------------------------------- | ---------------------------------------------------------------- | --------: | --------: | --------------: |
| Ending portfolio (end of 2028)  | plan 245,551 + 635,610 + 310,575; baseline 342,286 + 926,772     | 1,191,736 | 1,269,058 |         −77,322 |
| Federal tax (with NIIT)         | plan 49,672 + 8,373 + 4,561; baseline 2,323 + 2,389 + 2,521      |    62,606 |     7,233 |          55,373 |
| of which NIIT                   | plan 441 in 2026                                                 |       441 |         0 |             441 |
| State tax                       | plan 12,279 + 4,343 + 3,242; baseline 2,279 + 2,337 + 2,392      |    19,864 |     7,008 |          12,856 |
| Total taxes                     | federal + state                                                  |    82,470 |    14,241 |          68,229 |
| IRMAA surcharges (not in taxes) | plan 5,628 in 2028                                               |     5,628 |         0 |           5,628 |
| After-tax income                | −6,191 + 41,307 + 45,872; 51,158 + 50,937 + 50,587               |    80,988 |   152,682 |         −71,694 |
| RMDs, owner's IRA               | plan 33,962 + 27,654 + 26,864; baseline 33,962 + 35,694 + 37,362 |    88,480 |   107,018 |         −18,538 |
| RMDs, inherited IRAs            | none                                                             |         0 |         0 |               0 |

Years the plan's end-of-year portfolio is above / below the baseline's (SPEC 9.2): plan 1,233,809, 1,213,916,
1,191,736 against baseline 1,291,158, 1,280,895, 1,269,058; differences −57,349, −66,979, −77,322. **0 above, 3 below.**

### Present value (SPEC 9.2)

Year t is divided by ((1 + inflation) × (1 + discount rate))^t = 1.0506^t, with t = 1 for 2026 (end-of-year timing).
The ending portfolio uses t = 3. The sum is rounded once, to $1. Powers: 1.0506, 1.10376036, 1.159610634216.

| Metric              | Working                                                                                                                                                                 |      Plan |  Baseline | Plan − baseline |
| ------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------: | --------: | --------------: |
| Ending portfolio PV | plan 1,191,736 / 1.159610634216 = 1,027,703.58; baseline 1,269,058 / 1.159610634216 = 1,094,382.86                                                                      | 1,027,704 | 1,094,383 |         −66,679 |
| Total taxes PV      | plan 61,951 / 1.0506 + 12,716 / 1.10376036 + 7,803 / 1.159610634216 = 58,967.26 + 11,520.62 + 6,728.98 = 77,216.86; baseline 4,380.35 + 4,281.73 + 4,236.77 = 12,898.85 |    77,217 |    12,899 |          64,318 |
| After-tax income PV | plan −5,892.82 + 37,423.88 + 39,558.11 = 71,089.17; baseline 48,694.08 + 46,148.60 + 43,624.13 = 138,466.81                                                             |    71,089 |   138,467 |         −67,378 |

## Heirs' tax benefit under the 10-year rule (SPEC 9.3)

The IRA's end-of-2028 balance is drawn over 2029-2038 at an even pattern (balance / years left), earning the IRA's 5%
on the SPEC 4.1 average. The taxable account is stepped up (no tax); the conversion account is Roth (none). Tax is 20% of
each draw, discounted to the end of 2028 at 2% (the scenario's inflation) and summed. Plan, year 1: draw 635,610 / 10 =
63,561; earnings 5% × (635,610 + 572,049) / 2 = 30,191.475 → 30,191; balance 602,240. Year 2: 602,240 / 9 = 66,915.6 →
66,916. Tax each year: 20% × draw (12,712; 13,383; ...; year 10 empties the account with 105,428 → 21,086).

|                                 |             Plan |         Baseline |
| ------------------------------- | ---------------: | ---------------: |
| IRA balance, end of 2028        |          635,610 |          926,772 |
| Year 1 draw → tax               |  63,561 → 12,712 |  92,677 → 18,535 |
| Year 10 draw → tax              | 105,428 → 21,086 | 153,724 → 30,745 |
| Tax discounted at 2% and summed |          145,819 |          212,617 |

**Heirs' benefit** = 212,617 − 145,819 = **66,798**. The `rmd` pattern (heirs aged 50, Single Life 36.2 less 1 a year,
the rest in year 10) gives 157,402 and 229,502 (benefit 72,100). Tests: `tests/test_compare.py`.

## Heirs' tax benefit, one-year estimate (SPEC 9.3, parity P17)

Under `parity` the heirs' tax is RPM's one-year estimate on the end-of-2028 balances, 20% rate, divisor 14.8. The taxable return is the 3% of 2028;
the share of its earnings that is qualified or LTCG is 0. Each step is rounded to $1. The conversion account is a Roth
account and bears no tax. The IRA is the only traditional account.

|                               |               Plan |           Baseline |
| ----------------------------- | -----------------: | -----------------: |
| Taxable balance               |            245,551 |            342,286 |
| Earnings: 3% of the balance   |   7,366.53 → 7,367 | 10,268.58 → 10,269 |
| Tax: earnings × (1 − 0) × 20% |    1,473.4 → 1,473 |    2,053.8 → 2,054 |
| IRA balance                   |            635,610 |            926,772 |
| RMD: balance / 14.8           | 42,946.62 → 42,947 | 62,619.73 → 62,620 |
| Tax: RMD × 20%                |    8,589.4 → 8,589 |             12,524 |
| Heirs' tax                    |             10,062 |             14,578 |

**Heirs' benefit** (SPEC 9.3 sign) = baseline tax − plan tax = 14,578 − 10,062 = **4,516**. Positive means the plan
leaves heirs less tax. In the plan-minus-baseline table the same heirs' tax difference is −4,516.

## Parity P3 (present value)

With `parity` on, flows are discounted at the discount rate alone (1.03^t, as if nominal), the ending portfolio is
divided by 1.02^3 = 1.061208 (inflation alone), and only the plan gets an ending PV. For the plan above: ending
1,191,736 / 1.061208 = 1,122,999.45 → 1,122,999; total taxes PV 79,274 (baseline 13,419); after-tax income PV 74,905
(baseline 143,975). The golden test computes these from the same projection with the P3 convention switched on
(the engine's parity switch would also change IRMAA, quirk P2, which this example keeps off).
