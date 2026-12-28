# RPMng specification

Status: draft 0.1, 2026-12-28.

## 1. Purpose

RPMng projects a US household's finances year by year from the current year to
a chosen horizon (up to 40 years). It answers "what happens if" questions about
retirement decisions, chiefly:

- How large should Roth conversions be each year?
- When should each spouse claim Social Security?
- What do required minimum distributions (RMDs), federal and state taxes, and
  Medicare surcharges (IRMAA) cost over the plan?
- How do balances, after-tax income and heirs' tax exposure compare between two
  scenarios?

It is deterministic: the user supplies return and inflation assumptions; there
is no Monte Carlo and no automatic optimizer in v1.

## 2. Relationship to RPM

RPMng is derived from RPM (Retiree Portfolio Model) v27, with the author's
permission. RPM is the reference for behavior: where this spec is silent, RPMng
does what RPM v27 does. Rules are restated here in plain language and
implemented as code from public sources (IRS, SSA, CMS, state revenue
departments).

Contributors must not commit spreadsheets (`*.xls*` is ignored) or any real
household's data. Only synthetic example households and pass/fail results may
enter this repository.

## 3. Household and timeline

- One or two people (married filing jointly or single). Each has a birthdate,
  an optional death age, and the plan year in which a survivor switches to
  single filing.
- Plan runs from a start year for N years. Age for a year is the age reached in
  that year.
- Amounts are annual; nothing is prorated except first-year Social Security
  (section 5). A person's death age is the last full year of their income.
- Filing status switches to single the year after the first death, unless the
  user overrides the switch year.
- Optional: on death, the survivor takes ownership of the deceased's traditional
  IRAs, and RMDs are recalculated on the survivor's age.
- All amounts are nominal dollars. A present-value view uses a user-set real
  discount rate.

## 4. Accounts

| Account | Owner | Notes |
|---|---|---|
| Taxable | joint | Earnings split into taxable interest/dividends, qualified dividends/LTCG, tax-exempt, and unrealized growth |
| Traditional IRA (one per person) | person | 401(k)s and IRAs pooled; all contributions assumed deductible |
| Roth IRA (one per person) | person | |
| Roth conversion account | person who converts | Tracked separately so conversions can be compared |
| Inherited IRA (per person, optional) | person | 10-year rule or life-expectancy stretch |
| Cash buffer (optional) | joint | Funds expenses during conversion years |

Each account has a starting balance and either a single nominal return or an
asset-class allocation (stocks, bonds, tax-exempt bonds, money market) with
per-class returns. An allocation may change at a chosen age (glide path).
Rebalancing either keeps each account's allocation or keeps the
whole-portfolio allocation.

**Earnings convention.** An account earns its rate on the average of its
start-of-year balance and its end-of-year balance before earnings and taxes:
`earnings = rate × (start + end_before_earnings_and_taxes) / 2`. So cash
flowing in or out during the year (an RMD deposited into the taxable account,
expenses paid from it) earns for half a year. Taxes are excluded from the
average, so earnings do not depend on the year's tax.

## 5. Income

- Social Security per person: benefit at claiming age, COLA, months of benefit
  in the first plan year (1-12, default 12; claiming months otherwise not
  modeled),
  spousal and survivor benefits, an optional across-the-board cut starting in a
  given year, and an optional year in which federal tax on benefits ends. On a
  death, the spousal benefit ends and the survivor keeps the higher benefit.
- Up to two pensions and two other income streams: start/end ages, COLA, and
  survivor percentage.
- Single-premium immediate annuity (SPIA): purchase price, funding account,
  payout and start age.
- Earned income (wages, self-employment) with start/end ages.

## 6. Spending

- Base living expenses (excluding income taxes) with an inflation rate and
  optional step changes at chosen ages.
- Temporary expenses with start/end years and no inflation (for example a
  mortgage).
- One-time events: cash in or out (home sale, inheritance, large purchase) and
  inherited IRAs, each at a chosen age.
- Medicare Part B/D premiums and IRMAA surcharges, using MAGI from two years
  earlier. After a death, the IRMAA tier is held for two years.
- ACA premium tax credit for pre-Medicare years (optional).
- Qualified charitable distributions (QCDs) from a chosen IRA.

## 7. Withdrawals, contributions and conversions

- Scheduled IRA and Roth contributions and withdrawals by age range, with an
  annual growth rate.
- RMDs from the SECURE 2.0 start age, using the IRS Uniform Lifetime Table, or
  the Joint Life table when the spouse is more than ten years younger.
- Roth conversions entered year by year, or generated from a starting amount,
  annual change and age range.
- Optional **fill-to-target** conversions: convert up to the top of a chosen
  federal bracket. This is new in RPMng and runs after the RPM-parity milestone.
- Automatic withdrawal order when the taxable account would go below a
  minimum: taxable, then traditional IRA, then Roth (configurable).

## 8. Taxes

Federal, per year:

1. Ordinary income = wages + pensions + taxable interest + IRA distributions
   (including RMDs and conversions, minus QCDs) + other income.
2. Taxable Social Security under the provisional-income rules (IRS Pub. 915).
3. AGI, then standard or itemized deduction, including age 65+ additions and
   any temporary deductions in law. These come from reference data, not user
   input. Example: the 65+ deduction under the One Big Beautiful Bill Act (OBBBA)
   is $6,000 per person aged 65+ for 2025-2028, then $0, with no income
   phase-out.
4. Ordinary brackets; qualified dividends and LTCG stacked on top at 0/15/20%.
5. Net investment income tax (3.8%) above the statutory thresholds.
6. Brackets and deductions indexed by a user-set rate after the last published
   year. A user can schedule a law change (for example a sunset) in a given year.

State: either a flat percentage of AGI or taxable income, or up to N brackets
with their own deduction and exemption. Per-state switches for taxing Social
Security, pensions, LTCG, IRA withdrawals and federally tax-exempt interest.
The user can enter a move to another state in a given year.

**Circularity.** Taxes are paid from the taxable account, which changes earnings
and withdrawals, which change taxes. Resolve each year with a fixed-point loop
(tolerance $1, max 50 iterations) and report non-convergence. Never depend on
spreadsheet-style iterative calculation.

Not modeled in v1: AMT, deduction phase-outs, credits, early-withdrawal
penalties, Roth 5-year rules, non-deductible IRA basis.

## 9. Scenarios and outputs

A **scenario** is a complete input set. The core comparison is
*baseline* (no conversions, default claiming ages) vs *plan*. Users can save,
name, clone and diff scenarios.

Per year, per scenario:

- Start/end balance and earnings per account; contributions, withdrawals, RMDs,
  conversions, QCDs.
- Income by source; AGI, MAGI, taxable income, marginal and average rates;
  federal (ordinary, LTCG, NIIT) and state tax; IRMAA tier.
- Expenses, net cash flow, and warnings (negative balance, non-convergence,
  missed RMD).

Summary: ending portfolio (nominal and present value), lifetime taxes,
lifetime after-tax income, lifetime RMDs, and the heirs' tax benefit, each
shown as plan minus baseline.

**Heirs' tax benefit.** One year of heirs' tax, for the year after the plan
ends, computed for baseline and plan; the benefit is baseline tax minus plan
tax. Inputs: a flat heirs' tax rate (default 20%) and an RMD divisor (default
14.8). For each account's final balance:

- Taxable: balance x taxable return x (1 - LTCG share) x rate.
- Traditional IRAs (both people): balance / divisor x rate.
- Roth: no tax.
- Roth conversion account: no tax in the plan; balance x its return x rate in
  the baseline (quirk Q3).

Returns here are separate "heirs' return" inputs, one per account.

## 10. Reference data

Tax brackets, deductions, IRMAA tiers, RMD tables, SS bend points, and NIIT
thresholds live in versioned data files (`data/<year>.toml`), one per tax year.
Each value cites its source URL. Updating to a new year is a data change, not a
code change.

## 11. Architecture

- `engine/`: pure Python library. Input: a scenario (validated with dataclasses
  or Pydantic). Output: a per-year table. No I/O except reading the reference
  data in `data/<year>.toml`; no web code.
- `app/`: local web UI (FastAPI or similar plus a small front end): forms for
  scenario inputs, results tables, charts, scenario compare. Runs on localhost.
- Scenarios are stored as JSON files in a user folder.
- Tests: hand-checked unit tests per rule (for example a known Pub. 915
  worksheet), plus golden tests on synthetic households.

## 12. Milestones

1. One-year engine: single person, taxable + IRA, federal tax and RMD. Golden
   test against a hand-worked example.
2. Couples, Roth accounts, Social Security, state tax, multi-year projection,
   circularity loop.
3. Conversions, IRMAA, QCDs, inherited IRAs, events, SPIA, allocation.
4. Scenario compare and summary metrics.
5. Web UI.
6. Parity check with existing models on synthetic households (private oracle).
7. Beyond parity: fill-to-bracket conversions, conversion sweeps.

## 13. Open questions

- Scope of state tax: generic brackets only, or bundled rules for selected
  states?
- Withdrawal-order defaults and whether the cash buffer is a separate account.
- Front-end technology for the web UI.
- Whether to replace the one-year heirs' estimate with a full 10-year-rule
  projection after parity.

## 14. Reproduced RPM v27 quirks

RPMng reproduces these for parity (milestone 6). Each must sit behind a
`parity` switch in the engine and get a test, so it can be fixed later.

- **Q1. Married 65+ deductions continue after a death.** A couple stays on the
  married deduction schedule for the whole plan; only the exemption count drops
  to 1 when filing status switches to single. So after a death:
  - the deceased spouse's 65+ additional standard deduction and OBBBA 65+
    deduction are still counted every year;
  - the survivor's 65+ addition uses the married per-person amount, not the
    single amount.
- **Q2.** Withdrawn: checked and not a quirk; the married 65+ addition is indexed
  like the single one.
- **Q3. Heirs' tax on the baseline's Roth conversion account.** The baseline
  taxes earnings on the Roth conversion account, though Roth balances are
  untaxed elsewhere. Has no effect when the baseline has no conversions.
- **Q4. Tax rounded to $100 per bracket.** Tax in each ordinary and LTCG bracket
  is rounded to the nearest $100 before summing (RPM's tax brackets rounding
  factor).
- **Q5. Investment income rounded to $100.** Qualified dividends/LTCG are
  rounded to the nearest $100 (for example 32,640 becomes 32,600), which moves
  the ordinary/LTCG split.

### Known RPM v27 data differences

Not reproduced: RPMng uses the IRS figures in `data/`. The parity check
allows for these.

- **D1.** RPM v27's single-filer brackets for its first year (2027) are the 2026
  IRS brackets (10% to $12,400, 12% to $50,400, ...). Its standard deduction,
  65+ addition and LTCG thresholds are 2027 figures. Its tax factors year cell
  still reads 2026.
