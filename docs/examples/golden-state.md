# Golden example: state tax, a move, and two escalating states (2026-2028)

Synthetic household; test `tests/test_golden_state.py`. Single retiree born 1953 (age 73 in 2026), a
traditional IRA and a taxable account, no automatic withdrawals. `Round_To` = $100, `parity` off.
The two states are invented; their rules are SPEC 8.2 inputs, not real law. Federal figures are worked
from `flywheel/data/2026.toml`, `flywheel/data/2027.toml` and 2027 indexed 3% for 2028 (as in `golden-m2-core.md`).

## Inputs

| Input                          | Value                                                                                                                                                           |
| ------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Traditional IRA, Dec 31 2025   | $600,000, 5% return; scheduled withdrawal $30,000 from age 73, +10% a year                                                                                      |
| Taxable account, start of 2026 | $100,000, 2% return, 50% of earnings qualified                                                                                                                  |
| Living expenses                | $60,000 in 2026, inflation 3%                                                                                                                                   |
| Federal indexing after 2027    | 3%                                                                                                                                                              |
| **Statia** (2026-2027)         | brackets 2% from $0, 4% from $20,000, 6% from $40,000; standard deduction $5,000 and exemption $2,000 per person; escalation 5%; keeps 50% of IRA distributions |
| **Flatland** (from 2028)       | flat 3% of state taxable income; standard deduction $6,000, exemption $2,000; escalation 4%; excludes LTCG/qualified dividends                                  |

Both states escalate from plan year 1, so Flatland's figures in 2028 are already two steps on, each
from the prior year's rounded figure: deduction and exemption to the nearest $50, bracket tops to the
nearest min(`Round_To`, $100) = $100.

| Figure                        |            2026 |                 2027 |                                  2028 |
| ----------------------------- | --------------: | -------------------: | ------------------------------------: |
| Statia deduction              |           5,000 | 5,000 × 1.05 = 5,250 |                          not in force |
| Statia exemption              |           2,000 | 2,000 × 1.05 = 2,100 |                          not in force |
| Statia 4% / 6% bracket starts | 20,000 / 40,000 |      21,000 / 42,000 |                          not in force |
| Flatland deduction            |    not in force |         not in force |         6,000 → 6,240 → 6,250 → 6,500 |
| Flatland exemption            |    not in force |         not in force | 2,000 → 2,080 → 2,100 → 2,184 → 2,200 |

## Pre-tax flows

| Line                                                |                            2026 (73) |                      2027 (74) |                      2028 (75) |
| --------------------------------------------------- | -----------------------------------: | -----------------------------: | -----------------------------: |
| IRA start                                           |                              600,000 |                        576,100 |                        547,900 |
| RMD (÷ 26.5 / 25.5 / 24.6)                          |                   22,641.51 → 22,600 |             22,592.16 → 22,600 |             22,272.36 → 22,300 |
| Scheduled withdrawal                                |                               30,000 |                         33,000 |                         36,300 |
| Living expenses                                     |                               60,000 |                         61,800 |                63,654 → 63,700 |
| Taxable start                                       |                              100,000 |                         90,900 |                         82,400 |
| Taxable before earnings and tax                     | + RMD + withdrawal − living = 92,600 |                         84,700 |                         77,300 |
| Taxable earnings, 2% of the average                 |          2% × 96,300 = 1,926 → 1,900 |    2% × 87,800 = 1,756 → 1,800 |    2% × 79,850 = 1,597 → 1,600 |
| Qualified (50%) / interest                          |                    950 → 1,000 / 900 |                      900 / 900 |                      800 / 800 |
| IRA distributions                                   |                               52,600 |                         55,600 |                         58,600 |
| IRA earnings, 5% of (start + start after draws) / 2 |       5% × 573,700 = 28,685 → 28,700 | 5% × 548,300 = 27,415 → 27,400 | 5% × 518,600 = 25,930 → 25,900 |

## Federal tax (single)

| Line                                                         |                                     2026 |                            2027 |                                     2028 |
| ------------------------------------------------------------ | ---------------------------------------: | ------------------------------: | ---------------------------------------: |
| AGI = IRA + interest + qualified                             |            52,600 + 900 + 1,000 = 54,500 |     55,600 + 900 + 900 = 57,400 |              58,600 + 800 + 800 = 60,200 |
| Deduction: standard + 65+ + senior (6,000; AGI under 75,000) | 16,100 + 2,050 + 6,000 = 24,150 → 24,200 | 16,600 + 2,100 + 6,000 = 24,700 | 17,100 + 2,150 + 6,000 = 25,250 → 25,300 |
| Taxable income                                               |                                   30,300 |                          32,700 |                                   34,900 |
| Ordinary taxable (less qualified)                            |                                   29,300 |                          31,800 |                                   34,100 |
| 10% bracket, to 12,400 / 12,800 / 13,200                     |                            1,240 → 1,200 |                   1,280 → 1,300 |                            1,320 → 1,300 |
| 12% bracket                                                  |             12% × 16,900 = 2,028 → 2,000 |    12% × 19,000 = 2,280 → 2,300 |             12% × 20,900 = 2,508 → 2,500 |
| Qualified tax (all in the 0% band), NIIT                     |                                     0, 0 |                            0, 0 |                                     0, 0 |
| **Federal tax**                                              |                                **3,200** |                       **3,600** |                                **3,800** |

## State tax

| Line                  |           2026 Statia |                                 2027 Statia |               2028 Flatland |
| --------------------- | --------------------: | ------------------------------------------: | --------------------------: |
| Federal AGI           |                54,500 |                                      57,400 |                      60,200 |
| Excluded by the state | 50% × 52,600 = 26,300 |                       50% × 55,600 = 27,800 |          LTCG/qualified 800 |
| State AGI             |                28,200 |                                      29,600 |                      59,400 |
| Deduction + exemption |         5,000 + 2,000 |                               5,250 + 2,100 |               6,500 + 2,200 |
| State taxable income  |                21,200 |                                      22,250 |                      50,700 |
| 2% bracket            |     2% × 20,000 = 400 |                     2% × 21,000 = 420 → 400 |                             |
| 4% bracket            |   4% × 1,200 = 48 → 0 | 4% × 1,250 = 50 → 100 (half away from zero) |                             |
| Flat 3%               |                       |                                             | 3% × 50,700 = 1,521 → 1,500 |
| **State tax**         |               **400** |                                     **500** |                   **1,500** |

## Year end (tax is paid from the taxable account)

| Line                                                   |                                    2026 |                                    2027 |                                    2028 |
| ------------------------------------------------------ | --------------------------------------: | --------------------------------------: | --------------------------------------: |
| Total tax (federal + state)                            |                                   3,600 |                                   4,100 |                                   5,300 |
| End taxable = before earnings and tax + earnings − tax |     92,600 + 1,900 − 3,600 = **90,900** |     84,700 + 1,800 − 4,100 = **82,400** |     77,300 + 1,600 − 5,300 = **73,600** |
| End IRA = start − RMD − withdrawal + earnings          | 600,000 − 52,600 + 28,700 = **576,100** | 576,100 − 55,600 + 27,400 = **547,900** | 547,900 − 58,600 + 25,900 = **515,200** |

State tax lowers the taxable balance, but not enough here to change a later year's rounded earnings.
