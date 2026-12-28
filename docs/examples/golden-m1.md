# Golden example M1: single retiree, one year (2027)

Synthetic household. Hand-worked from `data/2027.toml`. Milestone 1 golden test.
2027 is the first tax year built into RPM v27, so the example can be checked
against it.

## Inputs

| Input | Value |
|---|---|
| Filing status | single |
| Birth year | 1952 (age 75 in 2027; RMDs began at 73) |
| Traditional IRA, Dec 31 2026 | $984,000, 0% return |
| Taxable account, start of 2027 | $1,000,000 |
| Taxable return | 4%, all distributed; 80% qualified dividends |
| RMD | deposited into the taxable account |
| Living expenses | $0 |
| Other income, SS, conversions, QCDs, itemized deductions | none |

## Expected results

| Line | Working | Amount |
|---|---|---:|
| RMD | 984,000 / 24.6 (age 75) | 40,000.00 |
| Taxable end before earnings and taxes | 1,000,000 + 40,000 | 1,040,000.00 |
| Taxable earnings | 4% × (1,000,000 + 1,040,000) / 2 (SPEC sec. 4) | 40,800.00 |
| Interest (ordinary) | 20% × 40,800 | 8,160.00 |
| Qualified dividends | 80% × 40,800 | 32,640.00 |
| Ordinary income | 40,000 + 8,160 | 48,160.00 |
| AGI | 48,160 + 32,640 | 80,800.00 |
| Deduction | 16,600 + 2,100 (65+) + 6,000 (senior) | 24,700.00 |
| Taxable income | 80,800 − 24,700 | 56,100.00 |
| Ordinary taxable | 56,100 − 32,640 | 23,460.00 |
| Tax on ordinary | 10% × 12,800 + 12% × 10,660 | 2,559.20 |
| QD at 0% | 51,050 − 23,460 | 27,590 → 0.00 |
| QD at 15% | (32,640 − 27,590) × 15% | 757.50 |
| NIIT | MAGI 80,800 < 200,000 | 0.00 |
| **Federal tax** | 2,559.20 + 757.50 | **3,316.70** |

## Note: senior-deduction phase-out

MAGI is $80,800. Under real law the $6,000 senior deduction phases out by 6% of
MAGI over $75,000 (here: −$348). RPM v27 does not apply the phase-out, and
neither does RPMng (SPEC section 8), so this example also checks that
parity rule.

## RPM v27 parity check

RPM v27 with these inputs (private oracle copy) gives $3,300 federal tax.
RPMng matches it with the `parity` switch on (Q4, Q5) and RPM's 2026 single
brackets loaded in place of `data/2027.toml` (D1):

| Line | RPM v27 | Cause of difference from above |
|---|---:|---|
| Ordinary taxable | 23,500 | Qualified dividends rounded to 32,600 |
| Tax on ordinary | 2,500 | 2026 single brackets (D1), $100 rounding (Q4) |
| LTCG tax | 800 | 5,050 × 15% = 757.50, $100 rounding (Q4) |
| Federal tax | 3,300 | |

Earnings ($40,800), RMD, AGI ($80,800) and deductions ($24,700) match exactly.
