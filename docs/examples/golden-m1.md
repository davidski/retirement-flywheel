# Golden example M1: single retiree, one year (2027)

Synthetic household. Hand-worked from `flywheel/data/2027.toml`. Milestone 1 golden test.
2027 is the first tax year built into RPM v27, so the example can be checked
against it.

## Inputs

| Input                                                    | Value                                        |
| -------------------------------------------------------- | -------------------------------------------- |
| Filing status                                            | single                                       |
| Birth year                                               | 1952 (age 75 in 2027; RMDs began at 73)      |
| Traditional IRA, Dec 31 2026                             | $984,000, 0% return                          |
| Taxable account, start of 2027                           | $1,000,000                                   |
| Taxable return                                           | 4%, all distributed; 80% qualified dividends |
| RMD                                                      | deposited into the taxable account           |
| Living expenses                                          | $0                                           |
| Other income, SS, conversions, QCDs, itemized deductions | none                                         |
| `Round_To` (SPEC sec. 3.2)                               | $0.01 (exact cents)                          |

## Expected results

| Line                                  | Working                                          |       Amount |
| ------------------------------------- | ------------------------------------------------ | -----------: |
| RMD                                   | 984,000 / 24.6 (age 75)                          |    40,000.00 |
| Taxable end before earnings and taxes | 1,000,000 + 40,000                               | 1,040,000.00 |
| Taxable earnings                      | 4% × (1,000,000 + 1,040,000) / 2 (SPEC sec. 4.1) |    40,800.00 |
| Interest (ordinary)                   | 20% × 40,800                                     |     8,160.00 |
| Qualified dividends                   | 80% × 40,800                                     |    32,640.00 |
| Ordinary income                       | 40,000 + 8,160                                   |    48,160.00 |
| AGI                                   | 48,160 + 32,640                                  |    80,800.00 |
| MAGI for the senior deduction         | AGI, no excluded foreign income                  |    80,800.00 |
| Standard deduction                    | single                                           |    16,600.00 |
| 65+ addition                          | single                                           |     2,100.00 |
| Senior deduction                      | 6,000 − 6% × (80,800 − 75,000) = 6,000 − 348     |     5,652.00 |
| Deduction                             | 16,600 + 2,100 + 5,652                           |    24,352.00 |
| Taxable income                        | 80,800 − 24,352                                  |    56,448.00 |
| Ordinary taxable                      | 56,448 − 32,640                                  |    23,808.00 |
| Tax at 10%                            | 10% × 12,800                                     |     1,280.00 |
| Tax at 12%                            | 12% × (23,808 − 12,800) = 12% × 11,008           |     1,320.96 |
| Tax on ordinary                       | 1,280.00 + 1,320.96                              |     2,600.96 |
| QD at 0%                              | 51,050 − 23,808 = 27,242                         |         0.00 |
| QD at 15%                             | (32,640 − 27,242) × 15% = 5,398 × 15%            |       809.70 |
| QD at 20%                             | taxable income below 563,200                     |         0.00 |
| NIIT                                  | MAGI 80,800 < 200,000                            |         0.00 |
| **Federal tax**                       | 2,600.96 + 809.70                                | **3,410.66** |

## RPM v27 parity check

RPM v27 with these inputs (private oracle copy) gives $3,300 federal tax.
Retirement Flywheel reproduces it with the `parity` switch off and:

- `Round_To` = 100 (SPEC sec. 3.2);
- RPM's senior-deduction phase-out rate of 0 (D2) loaded in place of the 6% in
  `flywheel/data/2027.toml`: no phase-out, so the full 6,000 (the law gives 24,352);
- RPM's 2026 single brackets (D1) loaded in place of those in
  `flywheel/data/2027.toml` (10% to $12,400, 12% to $50,400). LTCG thresholds stay at
  2027 figures, as in RPM.

| Line                | Working                                   |   RPM v27 |
| ------------------- | ----------------------------------------- | --------: |
| RMD                 | 984,000 / 24.6                            |    40,000 |
| Taxable earnings    | 40,800, already a multiple of 100         |    40,800 |
| Qualified dividends | 80% × 40,800 = 32,640, rounded            |    32,600 |
| Interest (ordinary) | 40,800 − 32,600                           |     8,200 |
| AGI                 | 40,000 + 8,200 + 32,600                   |    80,800 |
| Deduction           | 16,600 + 2,100 + 6,000 (D2), rounded      |    24,700 |
| Taxable income      | 80,800 − 24,700                           |    56,100 |
| Ordinary taxable    | 56,100 − 32,600                           |    23,500 |
| Tax at 10%          | 10% × 12,400 = 1,240, rounded             |     1,200 |
| Tax at 12%          | 12% × (23,500 − 12,400) = 1,332, rounded  |     1,300 |
| Tax on ordinary     | 1,200 + 1,300                             |     2,500 |
| QD at 0%            | 51,050 − 23,500 = 27,550                  |         0 |
| QD at 15%           | (32,600 − 27,550) × 15% = 757.50, rounded |       800 |
| NIIT                | MAGI below 200,000                        |         0 |
| **Federal tax**     | 2,500 + 800                               | **3,300** |

For reference, Retirement Flywheel's defaults (`Round_To` = 100,
`flywheel/data/2027.toml`) give $3,400: deduction 24,352 rounds to 24,400, ordinary
taxable 23,800, ordinary tax 1,300 + 1,300, LTCG tax 5,350 × 15% = 802.50,
rounded to 800.
