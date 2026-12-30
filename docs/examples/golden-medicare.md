# Golden example: Medicare, IRMAA, SPIA and events

Synthetic household, invented values. Test: `tests/test_golden_medicare.py`. Single filer born 1953
(age 73 in 2026), plan 2026-2028, `Round_To` = $0.01 (exact cents; halves away from zero). Federal
figures come from `flywheel/data/2026.toml` and `flywheel/data/2027.toml`; 2028 is the 2027 data indexed 3% (SPEC 8.1).
Medicare figures come from the `[medicare]` tables of the same files; 2028 is 2027 indexed at the 3%
living-expense inflation rate (SPEC 6.1).

It covers: the two entered prior-year MAGIs (plan years 1 and 2) and the two-year lookback from plan
year 3; IRMAA tier 1, then tier 2, then tier 2 on indexed 2028 thresholds; the Part D increment; the
separate base-premium line; a taxable-funded SPIA with an exclusion; cash and LTCG events.

## Inputs

| Input                          | Value                                                                                                                                                   |
| ------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Traditional IRA, Dec 31 2025   | $800,000, 0% return; scheduled withdrawal $100,000 a year from age 73                                                                                   |
| Taxable account, start of 2026 | $300,000, 2% return, 50% of earnings qualified dividends                                                                                                |
| Living expenses                | $60,000 in 2026, inflation 3%                                                                                                                           |
| Medicare                       | Part D on; prior MAGIs 2024 = $120,000, 2025 = $150,000; base-premium line on; Part D plan premium $40 a month in 2026 dollars; IRMAA added to expenses |
| SPIA                           | price $100,000 from taxable, bought at 73, pays from 73, $12,000 a year, COLA 2%, exclusion ratio 60%                                                   |
| Events                         | age 73: sale, cash in $25,000, LTCG $8,000; age 74: purchase, cash out $15,000; age 75: inheritance, cash in $10,000                                    |
| Federal indexing after 2027    | 3%                                                                                                                                                      |
| Automatic withdrawals          | off; `parity` off                                                                                                                                       |

## Medicare tables used (monthly, per person)

IRMAA is the Part B increment plus the Part D increment of each tier passed. CMS prints each tier's total;
the increment is the difference from the tier below (SPEC 6.1).

|                               | 2026 (file)               | 2027 (file)               | 2028 (2027 indexed 3%)                                                 |
| ----------------------------- | ------------------------- | ------------------------- | ---------------------------------------------------------------------- |
| Single thresholds (tier 1, 2) | 109,000; 137,000          | 112,000; 141,000          | 115,360.00; 145,230.00 (x 1.03, nearest 0.10)                          |
| Next single thresholds        | 171,000; 205,000; 500,000 | 177,000; 212,000; 500,000 | 182,310.00; 218,360.00; 515,000.00                                     |
| Part B increments, tiers 1-2  | 81.20; 121.70             | 83.70; 125.70             | 83.70 x 1.03 = 86.21 -> 86; 125.70 x 1.03 = 129.47 -> 129 (nearest $1) |
| Part D increments, tiers 1-2  | 14.50; 23.00              | 15.40; 24.30              | 15.40 x 1.03 = 15.86 -> 16; 24.30 x 1.03 = 25.03 -> 25                 |
| Cumulative tier 1 / tier 2    | 95.70 / 240.40            | 99.10 / 249.10            | 102 / 102 + 154 = 256                                                  |
| Standard Part B premium       | 202.90                    | 209.40                    | 209.40 x 1.03 = 215.682 -> 215.70 (nearest 0.10)                       |

2026: tier 2 increments are 202.90 - 81.20 = 121.70 (B) and 37.50 - 14.50 = 23.00 (D). 2027: 209.40 -
83.70 = 125.70 (B) and 39.70 - 15.40 = 24.30 (D); cumulative tier 2 = 83.70 + 125.70 + 15.40 + 24.30 =
249.10.

Federal figures: 2026 and 2027 as in `golden-m2-core.md`. 2028: standard deduction 17,100, 65+ addition
2,150, senior deduction 6,000 less 6% of AGI over 75,000; brackets 10% to 13,184.00, 12% to 53,585.75, 22%
to 112,398.75 (each x 1.03, to the cent because `Round_To` is 0.01).

## 2026 (age 73)

| Line                            | Working                                                                                                |                  Amount |
| ------------------------------- | ------------------------------------------------------------------------------------------------------ | ----------------------: |
| Start balances                  | IRA / taxable                                                                                          | 800,000.00 / 300,000.00 |
| RMD                             | 800,000 / 26.5 = 30,188.679                                                                            |               30,188.68 |
| Scheduled withdrawal            | age 73 reached                                                                                         |              100,000.00 |
| IRA end (0% return)             | 800,000 - 30,188.68 - 100,000                                                                          |              669,811.32 |
| IRMAA                           | lookback 120,000 is above 109,000, below 137,000: tier 1; 95.70 x 1 person x 12                        |                1,148.40 |
| Living expenses incl. IRMAA     | 60,000 + 1,148.40                                                                                      |               61,148.40 |
| Base premiums                   | (202.90 + 40.00) x 12 = 242.90 x 12                                                                    |                2,914.80 |
| SPIA purchase                   | price 100,000 is no more than taxable start 300,000                                                    |              100,000.00 |
| SPIA payment                    | entered income, first year                                                                             |               12,000.00 |
| SPIA exclusion                  | 60% x 12,000 (fixed dollars), taxable part 12,000 - 7,200                                              |     7,200.00 / 4,800.00 |
| Events                          | cash in 25,000; LTCG 8,000 (taxed, not cash)                                                           |              +25,000.00 |
| Taxable before earnings and tax | 300,000 + 30,188.68 + 100,000 - 60,000 - 1,148.40 - 2,914.80 + 12,000 + 25,000 - 100,000               |              303,125.48 |
| Taxable earnings                | 2% x (300,000 + 303,125.48) / 2 = 2% x 301,562.74 = 6,031.2548                                         |                6,031.25 |
| Qualified / interest            | 50% x 6,031.25 = 3,015.625 -> 3,015.63; 6,031.25 - 3,015.63                                            |     3,015.63 / 3,015.62 |
| Ordinary income                 | 30,188.68 + 100,000 + 3,015.62 + 4,800                                                                 |              138,004.30 |
| Qualified dividends / LTCG      | 3,015.63 + 8,000                                                                                       |               11,015.63 |
| AGI = Medicare MAGI             | 138,004.30 + 11,015.63 (no tax-exempt or foreign income)                                               |              149,019.93 |
| Deduction                       | 16,100 + 2,050 + (6,000 - 6% x (149,019.93 - 75,000) = 1,558.8042) = 19,708.8042                       |               19,708.80 |
| Taxable income                  | 149,019.93 - 19,708.80                                                                                 |              129,311.13 |
| Ordinary taxable                | 129,311.13 - 11,015.63                                                                                 |              118,295.50 |
| Ordinary tax                    | 10% x 12,400 = 1,240.00; 12% x 38,000 = 4,560.00; 22% x 55,300 = 12,166.00; 24% x 12,595.50 = 3,022.92 |               20,988.92 |
| LTCG tax                        | all above the 0% band: 15% x 11,015.63 = 1,652.3445                                                    |                1,652.34 |
| NIIT                            | AGI below 200,000                                                                                      |                    0.00 |
| **Federal tax**                 | 20,988.92 + 1,652.34                                                                                   |           **22,641.26** |
| **End taxable**                 | 303,125.48 + 6,031.25 - 22,641.26                                                                      |          **286,515.47** |

## 2027 (age 74)

| Line                            | Working                                                                                                 |                  Amount |
| ------------------------------- | ------------------------------------------------------------------------------------------------------- | ----------------------: |
| Start balances                  | IRA / taxable                                                                                           | 669,811.32 / 286,515.47 |
| RMD                             | 669,811.32 / 25.5 = 26,267.1106                                                                         |               26,267.11 |
| Scheduled withdrawal            | 100,000 (0% change)                                                                                     |              100,000.00 |
| IRA end                         | 669,811.32 - 26,267.11 - 100,000                                                                        |              543,544.21 |
| IRMAA                           | lookback 150,000 is above 141,000, below 177,000: tier 2; 249.10 x 12                                   |                2,989.20 |
| Living expenses                 | 60,000 x 1.03 = 61,800; with IRMAA 61,800 + 2,989.20                                                    |               64,789.20 |
| Base premiums                   | Part D 40 x 1.03 = 41.20; (209.40 + 41.20) x 12 = 250.60 x 12                                           |                3,007.20 |
| SPIA payment                    | 12,000 x 1.02; excluded 7,200 (same fixed dollars); taxable 12,240 - 7,200                              |    12,240.00 / 5,040.00 |
| Events                          | cash out 15,000                                                                                         |              -15,000.00 |
| Taxable before earnings and tax | 286,515.47 + 26,267.11 + 100,000 - 61,800 - 2,989.20 - 3,007.20 + 12,240 - 15,000                       |              342,226.18 |
| Taxable earnings                | 2% x (286,515.47 + 342,226.18) / 2 = 2% x 314,370.825 = 6,287.4165                                      |                6,287.42 |
| Qualified / interest            | 3,143.71 (50% x 6,287.42 = 3,143.71) / 3,143.71                                                         |     3,143.71 / 3,143.71 |
| Ordinary income                 | 26,267.11 + 100,000 + 3,143.71 + 5,040                                                                  |              134,450.82 |
| AGI = Medicare MAGI             | 134,450.82 + 3,143.71                                                                                   |              137,594.53 |
| Deduction                       | 16,600 + 2,100 + (6,000 - 6% x 62,594.53 = 2,244.3282) = 20,944.3282                                    |               20,944.33 |
| Taxable income                  | 137,594.53 - 20,944.33                                                                                  |              116,650.20 |
| Ordinary taxable                | 116,650.20 - 3,143.71                                                                                   |              113,506.49 |
| Ordinary tax                    | 10% x 12,800 = 1,280.00; 12% x 39,225 = 4,707.00; 22% x 57,100 = 12,562.00; 24% x 4,381.49 = 1,051.5576 |               19,600.56 |
| LTCG tax                        | 15% x 3,143.71 = 471.5565                                                                               |                  471.56 |
| **Federal tax**                 | 19,600.56 + 471.56                                                                                      |           **20,072.12** |
| **End taxable**                 | 342,226.18 + 6,287.42 - 20,072.12                                                                       |          **328,441.48** |

## 2028 (age 75), figures indexed

| Line                            | Working                                                                                  |                  Amount |
| ------------------------------- | ---------------------------------------------------------------------------------------- | ----------------------: |
| Start balances                  | IRA / taxable                                                                            | 543,544.21 / 328,441.48 |
| RMD                             | 543,544.21 / 24.6 = 22,095.2931                                                          |               22,095.29 |
| Scheduled withdrawal            | 100,000                                                                                  |              100,000.00 |
| IRA end                         | 543,544.21 - 22,095.29 - 100,000                                                         |              421,448.92 |
| IRMAA                           | lookback is 2026's MAGI 149,019.93: above 145,230.00, below 182,310.00: tier 2; 256 x 12 |                3,072.00 |
| Living expenses                 | 61,800 x 1.03 = 63,654.00; with IRMAA                                                    |               66,726.00 |
| Base premiums                   | Part B 215.70; Part D 40 x 1.03^2 = 42.436; (215.70 + 42.436) x 12 = 3,097.632           |                3,097.63 |
| SPIA payment                    | 12,240 x 1.02 = 12,484.80; excluded 7,200; taxable 5,284.80                              |    12,484.80 / 5,284.80 |
| Events                          | cash in 10,000                                                                           |              +10,000.00 |
| Taxable before earnings and tax | 328,441.48 + 22,095.29 + 100,000 - 63,654 - 3,072 - 3,097.63 + 12,484.80 + 10,000        |              403,197.94 |
| Taxable earnings                | 2% x (328,441.48 + 403,197.94) / 2 = 2% x 365,819.71 = 7,316.3942                        |                7,316.39 |
| Qualified / interest            | 50% x 7,316.39 = 3,658.195 -> 3,658.20; 7,316.39 - 3,658.20                              |     3,658.20 / 3,658.19 |
| Ordinary income                 | 22,095.29 + 100,000 + 3,658.19 + 5,284.80                                                |              131,038.28 |
| AGI = Medicare MAGI             | 131,038.28 + 3,658.20                                                                    |              134,696.48 |
| Deduction                       | 17,100 + 2,150 + (6,000 - 6% x 59,696.48 = 2,418.2112) = 21,668.2112                     |               21,668.21 |
| Taxable income                  | 134,696.48 - 21,668.21                                                                   |              113,028.27 |
| Ordinary taxable                | 113,028.27 - 3,658.20                                                                    |              109,370.07 |
| Ordinary tax                    | 10% x 13,184.00 = 1,318.40; 12% x 40,401.75 = 4,848.21; 22% x 55,784.32 = 12,272.5504    |               18,439.16 |
| LTCG tax                        | 15% x 3,658.20 = 548.73                                                                  |                  548.73 |
| **Federal tax**                 | 18,439.16 + 548.73                                                                       |           **18,987.89** |
| **End taxable**                 | 403,197.94 + 7,316.39 - 18,987.89                                                        |          **391,526.44** |
