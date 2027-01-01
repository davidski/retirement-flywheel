# Validation

How Retirement Flywheel's results have been checked, what each check covers,
and what it does not. There are three kinds of evidence:

1. Reference data is copied from primary sources, and each value cites its source.
2. Results are checked against RPM v27, the model the engine is derived from.
3. Results are checked against PolicyEngine-US, a separate tax implementation.

Matching RPM shows that Flywheel behaves like RPM, including RPM's mistakes.
The external comparison tests whether the tax arithmetic is correct.

## 1. Reference data

`flywheel/data/<year>.toml` holds each year's federal figures: brackets, deductions,
capital-gains bands, NIIT, Social Security taxation, IRMAA tiers, poverty
guidelines, and the ACA applicable-percentage table. Each figure cites the IRS
publication, Revenue Procedure, CMS fact sheet, or Federal Register notice it
came from. Years after the last data file are projected by indexing
(SPEC 8.1). These projections are estimates, not published figures.

## 2. Agreement with RPM v27

RPM is the behavioral reference (SPEC section 2). Flywheel follows law where
RPM departs from it. RPM's modeling choices that change results within the
parity scope are reproduced only behind the engine's `parity` switch. Confirmed
calculation or law errors are never reproduced; the golden runs put back the
ones their cases reach with test-only code. SPEC section 13 lists both and the
data differences.

| Check                       | What it compares                                                                                       | Tolerance                                 | Test                                                  |
| --------------------------- | ------------------------------------------------------------------------------------------------------ | ----------------------------------------- | ----------------------------------------------------- |
| Hand-worked golden examples | Every line of a synthetic household, worked by hand from the data files and SPEC                       | exact cents (or the example's `Round_To`) | `docs/examples/golden-*.md`, `tests/test_golden_*.py` |
| RPM v27 golden runs         | Four synthetic households run through RPM v27. Only the outputs are stored, in `tests/golden_m6.json`  | $100 per line                             | `tests/test_golden_m6.py`                             |
| Parity quirks               | Each reproduced RPM quirk, with `parity` on and off                                                    | exact                                     | named in SPEC 13a                                     |

The RPM workbook and any real household data stay outside the repository
(`oracle/` is private).

## 3. Agreement with PolicyEngine-US

[PolicyEngine-US](https://github.com/PolicyEngine/policyengine-us) is an
independent, open-source US tax and benefit model. It models the 2025 law
changes (OBBBA), including the senior deduction and its phase-out.

Run it with:

```sh
just validate-pe                     # --n 300 (plus 150 ACA-range) = 450 random, seed 2026, plus boundary cases
just validate-pe --n 1000 --seed 99  # more households, another seed
```

`tests/external/policyengine_compare.py` builds seeded synthetic households.
Each one runs through Retirement Flywheel's `taxable_ss`, `federal_tax`, and `aca_credit` (at
`Round_To` = $0.01) and through PolicyEngine. The script fails if any line
differs by more than $1. PolicyEngine is a large install, so the check runs on
demand and not in CI.

**Lines compared:** taxable Social Security, AGI, taxable income, regular
tax (ordinary plus capital-gains rates, before AMT and credits), and NIIT. For
households aged 64 or under, also the ACA premium tax credit.

**Households:** tax years 2026 and 2027, single and joint filers. The first
300 are aged 58 to 85, and another 150 are aged 50 to 64 with incomes in the
ACA range. Each one has traditional IRA distributions, taxable interest, long-term
capital gains, and Social Security, and about half of those amounts are zero.
The state is Texas, so no state tax applies.

**Boundary cases:** for each year and filing status, households $1 below, at,
and $1 above each of these edges:

- each ordinary bracket edge (by taxable income)
- the 0% and 15% capital-gains band tops, with capital gains stacked on
  ordinary income
- the NIIT threshold
- the senior-deduction phase-out start
- both Pub. 915 provisional-income thresholds for Social Security
- for households of one and two, ACA MAGI at 100% of the poverty line, at the
  start of each applicable-percentage tier, and at the 400% cliff

**ACA benchmark:** the web UI's default of $9,000 a person a year
(`flywheel/app/form.py`), entered as PolicyEngine's second-lowest-cost silver plan
premium (`slcsp`). PolicyEngine then skips its own premium lookup by location.

### Results

| Date       | PolicyEngine-US | Run                                   | Households                                                          | Largest difference |
| ---------- | --------------- | ------------------------------------- | ------------------------------------------------------------------- | ------------------ |
| 2026-12-30 | 2.299.11        | `just validate-pe` (seed 2026)        | 678 (450 random + 228 boundary; 418 with the ACA credit): all match | $0.01              |
| 2026-12-30 | 2.299.11        | `just validate-pe --n 1000 --seed 99` | 1,728 (890 with the ACA credit): all match                          | $0.01              |

### Form 8962 rounding (resolved)

The first ACA comparison found one difference. Retirement Flywheel read the
applicable percentage at the exact income ratio. Form 8962, and PolicyEngine,
drop the fraction from the ratio (191.69% becomes 191%) and round the
applicable figure to four decimals. Credits in the middle tiers differed by
$9.46 at the median and $21.55 at most, across 88 of 418 households. The two
models agreed at 100% of the poverty line, at the 400% cliff, and above it.
Retirement Flywheel now follows the form (SPEC 6.2, `tests/test_aca.py`), and
the credits match.

### Can the harness detect errors?

Yes. Changing the 2026 single 12% rate to 13% in `flywheel/data/2026.toml` made 15 of
100 households fail, which is every 2026 single filer in that sample. Raising
the 2026 150% tier's initial applicable percentage from 4.19% to 4.29% made 13
households fail, with a largest difference of $31.73.

## 4. Checked only against RPM

These calculations have no independent implementation to compare against.
They are covered by unit tests, the hand-worked golden examples, and the RPM
v27 golden runs:

- IRMAA tiers and the two-year MAGI lookback. Tier edges are unit-tested
  to $0.01 against CMS figures in `tests/test_medicare_events.py`.
- ACA benchmark premiums other than the web UI default, and benchmark growth
  over the years
- Itemized deductions and the SALT cap
- Social Security benefit amounts, RMDs, and inherited IRAs. RPM has its own
  copies of the IRS life-expectancy tables and SSA claiming factors, so the
  golden runs compare these year by year.
- State tax. You enter your state's figures (SPEC 8.2.1), so results depend
  on those inputs as well as the arithmetic.
- The multi-year projection loop. No independent model uses the same
  year-to-year accounting. Beyond RPM, `tests/test_stress.py` and
  `tests/test_integration_m3.py` check that balances stay consistent.

## 5. Not modeled

These are outside the model, so no check covers them (the full list ends
SPEC 8.3):

- AMT and tax credits (except the ACA premium tax credit, SPEC 6.2)
- Deduction phase-outs other than the OBBBA 65+ deduction's
- Non-deductible IRA basis: every IRA withdrawal and conversion is taxable
- Roth rules beyond the conversion five-year clock and ordering
- Contribution limits, payroll tax, and the Social Security earnings test
- Capital losses and carryforwards; taxable cost basis is one average, not
  per lot

## 6. Using results near a threshold

The checks above show that the arithmetic is correct for years with
published figures. They do not make projections precise. For any future year,
the tax brackets, IRMAA tiers, and poverty guidelines are indexed estimates,
and IRMAA is set from MAGI two years earlier, against thresholds that have not
been published yet. Leave a margin below IRMAA and ACA thresholds. Do not
plan Roth conversions to within a few dollars of one.
