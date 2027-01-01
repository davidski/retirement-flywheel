# Golden example: asset-class returns, r-t rebalancing, glide path, taxable split

Synthetic household. Test: `tests/test_golden_allocation.py`. Single person born
1966 (age 60 in 2026), plan 2026-2028, `Round_To` = $0.01, `parity` off, no
inflation, no automatic withdrawals. Covers SPEC 4.2 (class returns, glide path
at age 62), 4.3 (`r-t`: surplus stock cut from the end of the order, then a
shortfall filled by headroom), and 4.4 (tax-exempt, undistributed, qualified). The cost basis is left blank, so it is the opening
taxable balance (4.5): selling realizes the undistributed part as gain.

## Inputs

| Input                                                          | Value                                                            |
| -------------------------------------------------------------- | ---------------------------------------------------------------- |
| Class returns                                                  | stocks 8%, bonds 4%, tax-exempt bonds 3%, money market 1%        |
| Start balances                                                 | taxable 100,000; IRA 200,000; Roth 100,000                       |
| Living expenses                                                | 20,000 a year (paid from taxable)                                |
| Scheduled withdrawals                                          | IRA 10,000 from age 60; Roth 5,000 from age 61 (both to taxable) |
| Mix before 62 (stocks / bonds / tax-exempt, rest money market) | taxable 40 / 20 / 30; IRA 70 / 30 / 0; Roth 80 / 20 / 0          |
| Mix from 62                                                    | taxable 20 / 40 / 30; IRA 40 / 60 / 0; Roth 50 / 50 / 0          |
| Portfolio stock target                                         | 60% before 62, 50% from 62                                       |
| Split of non-tax-exempt taxable earnings                       | 50% undistributed, 25% qualified/LTCG, rest interest             |

No RMD (age under 73). AGI is far below the standard deduction ($16,100 in
2026, $16,600 in 2027 and, with indexing 0, 2028), so federal tax is 0 every year
and the taxable account pays nothing.

Order for `r-t` here: Roth, taxable, IRA 1 (IRA 1 last, residual). Shortfall order:
Roth, taxable, IRA 1.

## 2026 (age 60)

| Line                          | Working                                                                                                                                                                                                   |                                  Amount |
| ----------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------: |
| Flows before earnings         | taxable +10,000 − 20,000; IRA −10,000; Roth 0                                                                                                                                                             |                   −10,000 / −10,000 / 0 |
| End before earnings           | 90,000 / 190,000 / 100,000                                                                                                                                                                                |                           total 380,000 |
| Stock target                  | 60% × 380,000                                                                                                                                                                                             |                                 228,000 |
| Desired stock (start × share) | Roth 80,000; taxable 40,000; IRA 140,000                                                                                                                                                                  |                                 260,000 |
| Flow stock (flow × share)     | Roth 0; taxable −4,000; IRA −7,000                                                                                                                                                                        |                                 −11,000 |
| Shortfall                     | 228,000 + 11,000 − 260,000 = −21,000                                                                                                                                                                      |                                    none |
| Roth stock                    | min(80,000, 228,000)                                                                                                                                                                                      |                                  80,000 |
| Taxable stock                 | min(40,000, 148,000 + 4,000); left 148,000 − 40,000 + 4,000 = 112,000                                                                                                                                     |                                  40,000 |
| IRA stock (residual)          | 112,000 + 7,000                                                                                                                                                                                           |                                 119,000 |
| Check                         | 80,000 + (40,000 − 4,000) + (119,000 − 7,000)                                                                                                                                                             |                                 228,000 |
| Roth earnings                 | stock avg 80,000 × 8% = 6,400; non-stock avg 20,000 × 4% = 800                                                                                                                                            |                                7,200.00 |
| Taxable non-stock mix         | 20 / 30 / 10 of 60: bonds ⅓, tax-exempt ½, money market ⅙                                                                                                                                                 |                                         |
| Taxable stock earnings        | avg (40,000 + 36,000) / 2 = 38,000 × 8%                                                                                                                                                                   |                                   3,040 |
| Taxable non-stock earnings    | start 60,000, end 54,000, avg 57,000 × (⅓·4% + ½·3% + ⅙·1% = 3%)                                                                                                                                          |                                   1,710 |
| **Taxable earnings**          | 3,040 + 1,710                                                                                                                                                                                             |                            **4,750.00** |
| Tax-exempt earnings           | 57,000 × ½ × 3%                                                                                                                                                                                           |                                  855.00 |
| IRA earnings                  | stock avg (119,000 + 112,000) / 2 = 115,500 × 8% = 9,240; non-stock avg (81,000 + 78,000) / 2 = 79,500 × 4% = 3,180                                                                                       |                               12,420.00 |
| Taxable split                 | 4,750 − 855 = 3,895; undistributed 50% = 1,947.50; qualified 25% = 973.75; interest 3,895 − 1,947.50 − 973.75                                                                                             |                                  973.75 |
| Realized gain (4.5)           | basis blank, so the opening 100,000; sale 10,000 − cash 2,802.50 (973.75 + 973.75 + 855) = 7,197.50 of holdings 100,000 + 1,947.50 = 101,947.50; 7,197.50 × (1 − 100,000 / 101,947.50); basis → 92,939.99 |                                  137.49 |
| AGI                           | IRA 10,000 + interest 973.75 + qualified 973.75 + gain 137.49                                                                                                                                             |                               12,084.99 |
| **End balances**              | taxable 90,000 + 4,750; IRA 190,000 + 12,420; Roth 100,000 + 7,200                                                                                                                                        | **94,750.00 / 202,420.00 / 107,200.00** |

## 2027 (age 61)

| Line                | Working                                                                                                                              |                                  Amount |
| ------------------- | ------------------------------------------------------------------------------------------------------------------------------------ | --------------------------------------: |
| Flows               | taxable +10,000 + 5,000 − 20,000 = −5,000; IRA −10,000; Roth −5,000                                                                  |                                         |
| End before earnings | 89,750 / 192,420 / 102,200                                                                                                           |                           total 384,370 |
| Stock target        | 60% × 384,370                                                                                                                        |                                 230,622 |
| Desired stock       | Roth 107,200 × 80% = 85,760; taxable 94,750 × 40% = 37,900; IRA 202,420 × 70% = 141,694                                              |                                 265,354 |
| Flow stock          | Roth −4,000; taxable −2,000; IRA −7,000                                                                                              |                                 −13,000 |
| Shortfall           | 230,622 + 13,000 − 265,354 = −21,732                                                                                                 |                                    none |
| Roth stock          | 85,760; left 230,622 − 85,760 + 4,000 = 148,862                                                                                      |                                  85,760 |
| Taxable stock       | 37,900; left 148,862 − 37,900 + 2,000 = 112,962                                                                                      |                                  37,900 |
| IRA stock           | 112,962 + 7,000                                                                                                                      |                                 119,962 |
| Roth earnings       | stock avg 85,760 − 2,000 = 83,760 × 8% = 6,700.80; non-stock avg (21,440 + 20,440) / 2 = 20,940 × 4% = 837.60                        |                                7,538.40 |
| Taxable earnings    | stock avg 37,900 − 1,000 = 36,900 × 8% = 2,952; non-stock avg (56,850 + 53,850) / 2 = 55,350 × 3% = 1,660.50                         |                                4,612.50 |
| Tax-exempt earnings | 55,350 × ½ × 3%                                                                                                                      |                                  830.25 |
| IRA earnings        | stock avg 119,962 − 3,500 = 116,462 × 8% = 9,316.96; non-stock avg (82,458 + 79,458) / 2 = 80,958 × 4% = 3,238.32                    |                               12,555.28 |
| Taxable split       | 4,612.50 − 830.25 = 3,782.25; undistributed 1,891.125 → 1,891.13; qualified 945.5625 → 945.56; interest 3,782.25 − 1,891.13 − 945.56 |                                  945.56 |
| Realized gain (4.5) | sale 5,000 − cash 2,721.37 = 2,278.63 of holdings 94,750 + 1,891.13 = 96,641.13 with basis 92,939.99; basis → 90,748.63              |                                   87.27 |
| AGI                 | 10,000 + 945.56 + 945.56 + 87.27                                                                                                     |                               11,978.39 |
| **End balances**    | taxable 89,750 + 4,612.50; IRA 192,420 + 12,555.28; Roth 102,200 + 7,538.40                                                          | **94,362.50 / 204,975.28 / 109,738.40** |

## 2028 (age 62: second mixes, 50% target)

| Line                  | Working                                                                                                                                      |                                  Amount |
| --------------------- | -------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------: |
| Flows                 | taxable −5,000; IRA −10,000; Roth −5,000                                                                                                     |                                         |
| End before earnings   | 89,362.50 / 194,975.28 / 104,738.40                                                                                                          |                        total 389,076.18 |
| Stock target          | 50% × 389,076.18                                                                                                                             |                              194,538.09 |
| Desired stock         | Roth 109,738.40 × 50% = 54,869.20; taxable 94,362.50 × 20% = 18,872.50; IRA 204,975.28 × 40% = 81,990.112                                    |                             155,731.812 |
| Flow stock            | Roth −2,500; taxable −1,000; IRA −4,000                                                                                                      |                                  −7,500 |
| Shortfall             | 194,538.09 + 7,500 − 155,731.812                                                                                                             |                              46,306.278 |
| Shortfall placed      | Roth first: headroom 109,738.40 − 54,869.20 = 54,869.20 holds all of it; Roth 54,869.20 + 46,306.278                                         |                             101,175.478 |
| Taxable stock         | 18,872.50; Roth left 194,538.09 − 101,175.478 + 2,500 = 95,862.612; taxable left 95,862.612 − 18,872.50 + 1,000 = 77,990.112                 |                               18,872.50 |
| IRA stock             | 77,990.112 + 4,000                                                                                                                           |                              81,990.112 |
| Roth earnings         | stock avg 101,175.478 − 1,250 = 99,925.478 × 8% = 7,994.03824; non-stock avg (8,562.922 + 6,062.922) / 2 = 7,312.922 × 4% = 292.51688        |                                8,286.56 |
| Taxable non-stock mix | 40 / 30 / 10 of 80: bonds ½, tax-exempt ⅜, money market ⅛ = 3.25%                                                                            |                                         |
| Taxable earnings      | stock avg 18,872.50 − 500 = 18,372.50 × 8% = 1,469.80; non-stock avg (75,490 + 71,490) / 2 = 73,490 × 3.25% = 2,388.425                      |                                3,858.23 |
| Tax-exempt earnings   | 73,490 × ⅜ × 3% = 826.7625                                                                                                                   |                                  826.76 |
| IRA earnings          | stock avg 81,990.112 − 2,000 = 79,990.112 × 8% = 6,399.20896; non-stock avg (122,985.168 + 116,985.168) / 2 = 119,985.168 × 4% = 4,799.40672 |                               11,198.62 |
| Taxable split         | 3,858.23 − 826.76 = 3,031.47; undistributed 1,515.735 → 1,515.74; qualified 757.8675 → 757.87; interest 3,031.47 − 1,515.74 − 757.87         |                                  757.86 |
| Realized gain (4.5)   | sale 5,000 − cash 2,342.49 = 2,657.51 of holdings 94,362.50 + 1,515.74 = 95,878.24 with basis 90,748.63; basis → 88,233.30                   |                                  142.18 |
| AGI                   | 10,000 + 757.86 + 757.87 + 142.18                                                                                                            |                               11,657.91 |
| **End balances**      | taxable 89,362.50 + 3,858.23; IRA 194,975.28 + 11,198.62; Roth 104,738.40 + 8,286.56                                                         | **93,220.73 / 206,173.90 / 113,024.96** |
