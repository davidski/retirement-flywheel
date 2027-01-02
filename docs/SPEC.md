# Retirement Flywheel specification

## 1. Purpose

Retirement Flywheel projects a US household's finances year by year from the
current year to a chosen horizon (up to 40 years). It answers "what happens if"
questions about retirement decisions, chiefly:

- How large should Roth conversions be each year?
- When should each spouse claim Social Security?
- What do required minimum distributions (RMDs), federal and state taxes, and
  Medicare surcharges (IRMAA) cost over the plan?
- How do balances, after-tax income, and heirs' tax exposure compare between two
  scenarios?

It is deterministic: the user supplies return and inflation assumptions; there
is no Monte Carlo and no automatic optimizer in v1.

## 2. Relationship to RPM

Retirement Flywheel is derived from RPM (Retiree Portfolio Model) v27, with the
author's permission. RPM is the reference for behavior: where this spec is
silent, Retirement Flywheel does what RPM v27 does. Rules are restated here in
plain language and implemented as code from public sources (IRS, SSA, CMS, state
revenue departments).

Contributors must not commit spreadsheets (`*.xls*` is ignored) or any real
household's data. Only synthetic example households and pass/fail results may
enter this repository.

**Quirk policy.** Where RPM v27 differs from law or first principles (a
"quirk"), Retirement Flywheel's default follows law and first principles. Quirks
come in two kinds:

- A modeling choice (RPM avoids a circular calculation or uses a convention; the
  figure is a defensible estimate, not a wrong one) is reproduced if it changes
  results within the parity scope below. It then sits behind the engine's
  `parity` switch (off by default), with a test. Section 13a lists these.
- A divergence (a confirmed calculation or law error, or a case where
  Retirement Flywheel differs by design) is not reproduced, even within the
  parity scope, regardless of any requested parity. Section 13b records RPM's
  behavior and Retirement Flywheel's. The golden comparison with RPM
  (`tests/test_golden_m6.py`) puts the divergences its cases reach back in with
  test-only code (`tests/rpm_errors.py`), so every field still compares year by
  year against RPM's figures and a figure that moves for another reason fails.

Differences in RPM's built-in data are in section 13c; the parity check loads
RPM's figures instead. The research behind all of them is in
[docs/research/](research/README.md).

**Parity scope.** The features that decide which modeling choices get the
`parity` switch, and which divergences the golden comparison with RPM puts back:

- Uses: a single filer or a married couple, with or without a death; Roth
  conversions entered year by year or calculated; two inherited IRAs (one
  10-year rule, one stretch);
  automatic withdrawals; IRA contributions; asset-class returns with Roth-first
  rebalancing and an allocation change age, with a tax-exempt bond class; a
  Social Security benefit cut; one pension and one other-income stream;
  flat-percent or bracket state tax; standard deductions.
- Does not use: a SPIA, cash events, a conversion-account opening balance
  or withdrawals, a scheduled tax-law change. The import (11.2) reads the alternative
  Social Security set, but the golden comparison does not exercise it. Case Q
  of the golden comparison adds QCDs (from an IRA and an inherited IRA), each
  no larger than its IRA's RMD, so RPM's shortcut (V24) gives the same figures.

## 3. Household and timeline

- One or two people (married filing jointly or single). Each has a birth year,
  an optional birth month (it places a Social Security claim, 5.1, and dates 59½ for the
  early-withdrawal penalty, 8.4; blank = January), an optional death age, and the plan year in which a survivor switches to
  single filing. Person 1 is the primary person. Ages in schedules follow
  whose the schedule is: an account's withdrawals and contributions use its
  owner's age; the conversion schedule and the fill use the source IRA owner's
  age; an event uses its person's age. Expense step changes and the allocation
  change age (4.2) use person 1's age. (RPM uses person 1's age everywhere; the
  import flags a spouse-owned account's schedule.)
- The plan runs from a start year for N years. Age for a year is the age reached in
  that year.
- Amounts are annual; nothing is prorated except the first year of a Social
  Security benefit (section 5.1). A person's death age is the last full year of
  their income. For a single person, a death age shortens the horizon to that
  year.
- Filing status switches to single the year after the first death, unless the
  user overrides the switch year. An override must fall after the first death
  year. With a death age for everyone, the plan ends with the last death.
- On death, the survivor takes ownership of the deceased's traditional IRAs,
  and RMDs are recalculated on the survivor's age and RMD start age. The
  deceased's scheduled withdrawals and calculated conversions keep their own
  age timeline. Contributions to the deceased's accounts stop.
- All amounts are nominal dollars. A present-value view uses a user-set real
  discount rate (section 9.2).

### 3.1 Year loop

Each year, for each scenario, in this order:

1. Start balances: year 1 from inputs; later years equal the prior year's end
   balances. Both are rounded (3.2).
2. Rates for the year (4.2).
3. Scheduled flows. Within each traditional IRA: contributions; the RMD on the
   start balance; a SPIA purchase; scheduled withdrawal 1; the Roth conversion;
   scheduled withdrawal 2. Then inherited-IRA RMDs and withdrawals, Roth and
   conversion-account withdrawals, QCDs, and events.
4. Income: Social Security, pensions, other and earned income, SPIA payments.
5. Expenses: living expenses (with IRMAA from two years earlier), temporary
   expenses, one-off adjustments.
6. Earnings on every account (4.1).
7. Automatic withdrawals, if on (7.7), sized as in 8.3. They are flows in the
   step 6 earnings average (4.1), so steps 6 to 8 are solved together; the
   listed order is only the order of presentation.
8. Federal and state tax on the year's income, and the early-withdrawal penalty (8.4).
9. Tax is paid from the taxable account in the same year, and so is the net ACA
   premium when it counts as an expense (6.2). End balances.
10. The year's Medicare modified adjusted gross income (MAGI) is stored for the
    IRMAA test two years later.

All income, withdrawals, RMDs net of QCDs, and event cash in land in the taxable
account. Contributions, expenses (including Medicare base premiums when on a
separate line), event cash out, taxes, the net ACA premium when it counts as an
expense, and taxable-funded SPIA purchases leave it. A QCD is paid from its IRA
straight to the charity: the IRA pays the larger of its RMD and the QCD, and
only the RMD net of the QCD reaches the taxable account (7.5).
Balances may go negative: the model warns (9.4) and continues. After the last
plan year everything is zero; nothing is liquidated or sold at the end.

### 3.2 Rounding

`Round_To` is a scenario input: default $100; $0.01 means exact cents. It
applies in every mode, not only for display. Each amount below is rounded to
the nearest multiple of `Round_To`, halves away from zero, where it is
computed. Later steps use the rounded value, so rounding is cumulative: a
series that grows by a rate grows from last year's rounded amount.

Rounded to `Round_To`:

- start balances (year 1 inputs and each carried balance);
- earnings of each account (the stock and non-stock pieces inside
  rebalancing, 4.3, are not rounded); the taxable account's tax-exempt,
  undistributed and qualified/long-term capital gains (LTCG) amounts (4.4);
- each year's Social Security benefit per stream, pension, other income and
  SPIA payment;
- contributions, scheduled and automatic withdrawals, RMDs, conversions, QCDs;
- living expenses (after inflation, step change, and IRMAA, before temporary
  expenses); the IRMAA surcharge; Medicare MAGI; the SPIA exclusion; each
  person's ACA benchmark premium and the expected contribution (6.2);
- in the Social Security worksheet: half of benefits, and the final taxable
  amounts;
- the total deduction; the tax in each ordinary bracket; LTCG tax at 15% (not
  at 20%); net investment income tax (NIIT); each state bracket's tax, or the percent-method state tax;
- present values and each step of the heirs' tax (section 9).

Rounding of indexed figures (section 8.1), each year from the prior year's
rounded figure unless noted:

- federal bracket tops and LTCG thresholds: nearest min(`Round_To`, $100);
- standard deduction, state standard deduction, and state exemption: nearest $50;
- 65+ additional deduction: the last data year's amount compounded, then
  nearest $50 (not built on the prior year's rounded figure);
- itemized deduction: nearest $50, then the total deduction to `Round_To`;
- state bracket tops: nearest min(`Round_To`, $100);
- IRMAA thresholds: nearest $0.10; monthly surcharges: nearest $1.

Not rounded: figures for a year that has a data file; lifetime totals (plain
sums of rounded years).

Rounding sets the plan's precision. Because every income amount is rounded
where it is computed, the plan's MAGI can differ from what you will actually
report by about half of `Round_To` for each amount that goes into it. When a
plan aims just under a cliff (the ACA credit's 400% line, 6.2, or an IRMAA
tier, 6.1), leave a margin of a few multiples of `Round_To`, or set `Round_To`
to $0.01 (the web app's smallest choice is $1).

## 4. Accounts

| Account                        | Owner               | Notes                                                                                                                |
| ------------------------------ | ------------------- | -------------------------------------------------------------------------------------------------------------------- |
| Taxable                        | joint               | Earnings split into taxable interest/dividends, qualified dividends/LTCG, tax-exempt, and undistributed growth (4.4) |
| Traditional IRA (IRA 1, IRA 2) | either person       | 401(k)s and IRAs pooled; all contributions assumed deductible. As in RPM, either slot may belong to either person    |
| Roth IRA (Roth 1, Roth 2)      | either person       |                                                                                                                      |
| Roth conversion account        | person who converts | Optional: conversions go into it or into a Roth of the same owner; own return; may have an opening balance           |
| Inherited IRA (up to two)      | person              | 10-year rule or life-expectancy stretch (7.4)                                                                        |

### 4.1 Earnings convention

An account earns its rate on the average of its start-of-year balance and its
end-of-year balance before earnings and taxes:
`earnings = rate × (start + end_before_earnings_and_taxes) / 2`. So cash
flowing in or out during the year (an RMD deposited into the taxable account,
expenses paid from it) earns for half a year. Taxes are excluded from the
average, so earnings do not depend on the year's tax.

Flows in the average, per account:

- Taxable: every cash flow in 3.1 except tax and the net ACA premium, both
  paid at step 9: income, withdrawals and RMDs net of QCDs from all accounts
  (scheduled and automatic), event cash in and out, contributions paid, living
  and other expenses, a taxable-funded SPIA purchase.
- Traditional IRA: contributions, scheduled and automatic withdrawals, RMD,
  conversions out, SPIA purchase.
- Inherited IRA: RMD, scheduled and automatic withdrawals.
- Roth: contributions, scheduled and automatic withdrawals, SPIA purchase.
- Conversion account: conversions in, scheduled and automatic withdrawals out.

An account whose end balance before earnings is zero or less earns nothing,
except one that automatic withdrawals draw past its balance before earnings
(7.7): it keeps earning on the average above.
A loss (negative earnings) never exceeds the end balance before earnings: a
negative return takes an account to zero at most, never below.
In the rebalancing modes (4.3) earnings come from the rebalancing calculation.

### 4.2 Returns and allocation

- Method `a` (account): one nominal return per account.
- Method `c` (asset class): four classes (stocks, bonds, tax-exempt bonds,
  money market) with one return each, used exactly. Each account has a class
  mix; its rate is the mix-weighted return. Money market is the remainder of
  the mix. Tax-exempt bonds are allowed only in the taxable account.
- Each inherited IRA has its own return or mix. (RPM ties inherited IRA 1 and 2
  to traditional IRA 1 and 2; enter the same values for parity.)
- Glide path: one allocation change at a chosen person-1 age, method `c` only.
  From that year each account uses its second mix and the portfolio its second
  stock target. Class returns do not change.
- "IRA 1", "Roth 1" and so on are the first, second, ... account of that kind
  in the scenario's account list. A mix is needed for the taxable account and
  every other account; in method `a` there are none.

### 4.3 Rebalancing

Modes:

- `o` (original): each account keeps its own mix; the portfolio drifts.
- `t-r` (taxable first) and `r-t` (Roth first): each year, place stocks to
  meet a portfolio stock target. Both need method `c`.

Each year in `t-r` and `r-t`, before earnings:

1. The year's portfolio is every account's start balance plus every account's
   flows before earnings and tax (4.1). The stock target is that amount × the
   portfolio's target stock share.
2. Each account's desired stock = its start balance × its own stock share.
3. Accounts receive stock in a fixed order, each up to its desired stock and
   capped by the target not yet placed (never below 0). Counting each
   account's flows (step 5), stock across all accounts ends equal to the
   target. IRA 1 comes last and takes the rest of the target, up to its
   balance. When desired stock exceeds the target, accounts late in the order
   lose stock first.
   - `r-t`: Roth 1, Roth 2, conversion account, taxable, IRA 2, inherited
     IRA 1, inherited IRA 2, IRA 1.
   - `t-r`: taxable, Roth 1, Roth 2, conversion account, IRA 2, inherited
     IRA 1, inherited IRA 2, IRA 1.
4. When total desired stock is below the target, the shortfall goes to
   accounts with room (balance minus desired stock), in this order:
   - `r-t`: Roth 1, Roth 2, conversion account, taxable, IRA 1, IRA 2,
     inherited IRA 1, inherited IRA 2.
   - `t-r`: taxable, Roth 1, Roth 2, conversion account, IRA 1, IRA 2,
     inherited IRA 1, inherited IRA 2.
5. Each account's flows split into stock and non-stock by its own stock share.
   A stock outflow cannot exceed the stock held. Step 3 runs account by
   account: at its turn an account's own flow stock is taken off the target
   left, so accounts late in the order absorb the flows of earlier ones. A
   stock inflow is not capped, so a large one can leave stock above the target.
6. Non-stock dollars keep the account's non-stock mix (bonds, tax-exempt
   bonds, money market); an account with a 100% stock mix has none to keep, so
   its non-stock dollars are bonds. Each part earns its class return on the 4.1
   average. The account's earnings are the sum, rounded (3.2). An account's
   automatic withdrawal (7.7) is a flow here, and its drain cap uses the
   account's mix-weighted rate; a drained account still ends at 0.

Parity quirks here: P6 and P8. The AA Summary page (start-of-year mix, ignoring
flows) is not reproduced.

### 4.4 Taxable-account earnings split

1. Tax-exempt earnings: the earnings of the taxable account's tax-exempt
   bonds. In mode `o`, that is the tax-exempt share of its start balance and
   flows (by the mix in force that year), at the tax-exempt class return, on
   the 4.1 average. In `t-r` and `r-t`, it comes from step 6 of 4.3. Under
   method `a`, an input "tax-exempt share of taxable earnings" (default 0)
   replaces this (parity: P8).
2. An undistributed share (input) of the non-tax-exempt earnings is never
   taxed as earnings. It adds no cost basis, so it is taxed when sold (4.5).
3. A qualified-dividend/LTCG share (input) of the non-tax-exempt earnings is
   taxed at LTCG rates; it cannot exceed what the undistributed part leaves.
4. What remains is ordinary interest and dividends.

Both shares are fixed for the whole plan, whatever the allocation.

User-entered capital gains for a year (for example on an asset sale) are taxed
as LTCG and are not cash (the sale amount is the cash).

### 4.5 Taxable-account cost basis

One input: the taxable account's opening cost basis. Blank means the opening
taxable balance, so gain from the plan's start is still taxed: the
undistributed share of earnings (4.4), which adds no basis, is gain embedded in
the account and taxed when sold. Basis is one average-cost figure for the whole
account.

With tracking on, each year, in order:

1. Holdings: H = the start basis. V = the start balance plus the year's
   undistributed earnings (4.4), or minus its loss: the earnings that were not
   paid out. The undistributed share is in V but adds no basis.
2. Cash first. Cash inflows are income, withdrawals and RMDs from other
   accounts (scheduled and automatic; an RMD counts net of any QCD paid from
   it), event cash, SPIA payments, and the taxed earnings, which are paid out:
   ordinary interest and dividends, the qualified/LTCG share, and tax-exempt
   earnings (4.4). Outflows are the taxable account's in 3.1. Cash pays outflows before anything is sold: cash
   used = min(inflows, outflows), surplus = inflows − cash used. The surplus
   stays in the account with its own amount as basis.
3. Net sale = min(max(0, outflows − inflows), V): only what cash does not cover
   is sold from the holdings.
4. Realized gain = net sale × (1 − H / V), 0 if V ≤ 0, never below 0, rounded
   (3.2). Year-end basis = H + surplus − net sale × H / V, not below 0. Basis
   is not capped at the balance: when H exceeds V a sale realizes no gain, and
   the unrealized loss stays in basis, falling pro rata with the sale.
5. The realized gain is taxed as LTCG, like the qualified/LTCG share: it counts
   in AGI, NIIT, Medicare MAGI, ACA MAGI and the Social Security worksheet.

The gain depends on the year's tax and automatic withdrawal, so it is solved
with them (8.3). Simplifications:

- No realized losses: the gain is never below 0, and an unrealized loss is
  kept in basis (step 4). Capital loss offsets and carryforwards are not
  modeled.
- Rebalancing (4.3) inside the taxable account realizes nothing: it is assumed
  done with new cash.
- No step-up at the first death; the step-up at the last death is 9.3's.

Parity: basis is ignored (P18).

## 5. Income

### 5.1 Social Security

Per person:

- Inputs: PIA (benefit at standard monthly benefit age, formerly full retirement
  age, in first-plan-year dollars), full retirement age (FRA)
  (default from birth year), claiming age in years and months (62y 0m to
  70y 0m), COLA, and whether benefits have already started (then the entered
  amount is the current benefit, unadjusted). The owner's birth month (3) places
  the claim in the calendar.
- First benefit month: the month the owner reaches the claiming age. With birth
  month *b* (1-12, blank = January) and claiming age *Y* years *M* months, it is
  month *b* + *M* of year birth year + *Y*, carried into the next year past 12.
  Whole years and months only: SSA's rule that a person attains an age the day
  before the birthday (so someone born on the 1st or 2nd may start a month
  earlier) is not modeled.
- Starting benefit = PIA × (1 + COLA)^(first benefit year − first plan year) ×
  claiming factor, the factor at the claiming age in months. Factors (early
  reduction, delayed credits) come from reference data.
- Each later year: last year's rounded benefit × (1 + COLA).
- The first benefit year pays (13 − first benefit month)/12 of the annual
  amount. The next year grows from the full amount.
- Optional additional benefit (for benefits outside the model): amount in
  today's dollars, start and end age; grown by COLA to the start age, no
  claiming factor, no first-year proration, none after its owner's death.
- Already-started benefits (the entered amount is the current benefit) are paid
  in full from year 1. A first benefit year before the first plan year needs the
  started form. Birth years before 1943 are not supported.
- Optional across-the-board cut from a given year: every benefit paid that
  year or later, the additional benefit included, is reduced by the percentage
  once, in the later of its start year and the cut year, permanently.
- Optional year from which federal tax on benefits ends (8, step 2).
- Spousal benefits (optional): own reduced benefit plus the excess of half the
  partner's PIA over own PIA, no delayed credits, from the later of the two
  claims (the first benefit month of that claim sets the first-year share). The
  excess is reduced by the months before the spouse's FRA at the age, in years and
  months, the spousal benefit begins
  (20 CFR 404.410(b)), not the age of the spouse's own claim.
  Needs the entered PIA of both people.
- Survivor: on a death, the survivor keeps the larger of their own benefit (0
  without a benefit of their own) and the deceased's benefit as it would have
  run (COLA and cut included), with no widow(er) reduction, from the year after
  the death. A benefit earns no delayed credits after its owner's death: a
  deceased who had not claimed is treated as claiming at the death age, never
  below FRA. The smaller benefit stops after the death year. The spousal top-up
  stops at a death.

### 5.2 Pensions, other income and earned income

- Up to two pensions, two other-income streams, and earned income (wages,
  self-employment; one stream per person). Each: owner (default person 1),
  annual amount, yearly change (may be negative), start and end ages of the
  owner, survivor percentage (default 100%; 0% for earned income): after the
  owner's death the stream pays that share of what it would have paid.
- The start year pays the entered amount (no growth before the start). Each
  later year: last year's rounded amount × (1 + change). The end age is the
  last year paid; blank means to the horizon. A stream that reaches 0 stays 0.
- Federal: ordinary income. State: an inclusion fraction per stream (8.2).
- Earned income is taxed like other income: no payroll tax, no earnings test.

### 5.3 Single-premium immediate annuity (SPIA)

- Inputs: annuitant (person 1 or 2; the ages below are the annuitant's),
  price, funding account (taxable, or the annuitant's IRA or Roth), purchase
  age, start age, end age (blank = horizon), annual income, COLA, exclusion
  ratio (taxable-funded only), survivor percentage (default 0).
- Single life on the annuitant: payments stop after the annuitant's death
  year, unless a survivor percentage is entered (a joint annuity): the
  household then gets that share of each payment as it would have run.
- Purchase in the year of the purchase age, if the price is no more than the
  funding account's start-of-year balance; otherwise no purchase, no income,
  and a warning. A purchase age before the plan means the SPIA is already
  owned: income only.
- Payments: the entered income in the first plan year at or after the start
  age (the start age may not precede the purchase age), then × (1 + COLA). Stop
  after the end age.
- Tax: IRA-funded payments are fully taxable; Roth-funded are untaxed;
  taxable-funded payments exclude a fixed dollar amount (ratio × first
  payment) until the price is recovered (an annuity owned before the plan
  counts nothing as recovered, so enter the unrecovered price). The taxable part
  of a taxable-funded payment is net investment income; IRA payments are not.
  An IRA purchase is not a distribution.
- All payments go to the taxable account.
- Parity: the exclusion is ratio × each year's payment with no cap (P20).

### 5.4 Events

- Any number of events. Each has a person, an age, and one or more of: cash in
  (inheritance, sale proceeds), cash out (large purchase), an LTCG amount
  (taxed, not cash). An inheritance of an IRA is not an event: it is an
  inherited IRA (7.4) whose year inherited sets when it arrives.
- An event fires in the year the person reaches its age, while they are alive;
  the year's summed cash in, cash out, and LTCG are each rounded to `Round_To`.
- Cash is nominal: no inflation, no tax, no basis. It enters the taxable
  account and earns for half a year (4.1).
- Include switch (RPM's include y/n per event): `Event.include`, true unless
  set. A switched-off event keeps its inputs but does not fire: no cash, no
  gain, no events column. The result equals the scenario without the event. A
  scenario file omits `include` when true.

## 6. Spending

- Base living expenses (excluding income taxes) for year 1, not inflated in
  year 1. Each later year: last year's living expense without last year's
  IRMAA, temporary expenses, and one-off adjustment, × (1 + inflation), ×
  (1 + step) in a step year, plus this year's IRMAA, rounded; then temporary
  expenses are added.
- Step changes: at chosen person-1 ages, each a one-time permanent percentage.
- Temporary expenses with start/end years and no inflation or step (for
  example a mortgage).
- One-off expense adjustment for a year: that year only, both scenarios.
- One-time events: section 5.4.
- Medicare Part B/D base premiums: assumed inside living expenses (RPM);
  optional separate line with the same inflation: enrolled people × 12 × (the
  standard Part B premium from reference data, indexed after the last data year
  to $0.10, plus, when the scenario has Part D, an input monthly Part D premium
  in plan-year-1 dollars).
- Option: exclude income taxes (all federal and state tax set to 0).
- Option: the net ACA premium after the premium tax credit (6.2).

### 6.1 IRMAA

- Enrollment: a person counts for the whole year in which they reach 65 and
  each later year through their death year.
- Medicare MAGI = AGI + tax-exempt interest + excluded foreign income (an
  input row). Non-taxable Social Security is not added.
- The year's surcharge uses Medicare MAGI from two years earlier. Plan years 1
  and 2 use two entered prior-year MAGIs (default 0, no surcharge), in calendar
  order: the older year's applies to plan year 1.
- Thresholds are single or joint by the filing status of the lookback year's
  return (plan years 1 and 2: plan year 1's status, as the entered
  MAGIs come from returns before the plan). A tier applies
  when MAGI is above its threshold (equal stays below; the top tier applies at
  or above its threshold, as CMS prints it). Tier increments add
  up, then × enrolled people × 12. The Part D increment is included when the
  scenario has Part D.
- Every enrolled person pays. After a death the survivor's
  tiers follow each lookback return's status (section 3's single year). With
  the default single year, the year after the death, the next two years use
  joint thresholds on the prior year's and the death year's MAGI; later years
  use single thresholds.
- Tiers come from reference data as CMS prints them (each tier's total monthly
  surcharge); the code takes the increments. After the last data year
  thresholds and increments grow at the living-expense inflation rate. The
  top tier's $500,000 / $750,000 is fixed through 2027 and indexed from 2028
  (42 U.S.C. 1395r(i)(5)(C)); the data years cover the fixed years, so it is
  indexed with the others.
- Option (default on): add the surcharge to living expenses. Off, it is
  reported only.

### 6.2 ACA

- A person is flagged in a year if they are 64 or under and the year's ACA
  MAGI (Medicare MAGI + non-taxable Social Security) is above 100% and below
  400% of the poverty guideline for the household size. Living people only;
  household size follows the year's filing status.
- Guideline from reference data: the one in force for that year's marketplace
  coverage (the prior year's HHS figure); indexed after the last data year by
  the federal indexing rate, to the nearest $10.
- The flags are RPM's. They report eligible years only. They are computed every
  year, whether or not the IRMAA surcharge model is on (RPM computes them only with
  its Medicare inputs): the excluded foreign income that Medicare MAGI adds is
  a Medicare input row, so it is 0 without Medicare inputs.

**Premium tax credit estimate** (beyond RPM; off unless the scenario carries an
ACA block, `Scenario.aca`, so it changes no existing result). It needs no
Medicare inputs: ACA MAGI is Medicare MAGI (6.1) plus non-taxable Social
Security whether or not the IRMAA surcharge model is on. The excluded foreign income
that Medicare MAGI adds is a Medicare input row, so it is 0 without them. The
flags above do not depend on it, or on this block. Scenario
files saved with the block inside the Medicare inputs (`medicare.aca`) load with
it moved to `aca`. Inputs:

- A benchmark premium per person: the annual premium of that person's
  second-lowest-cost silver plan in plan year 1, a yearly escalation rate, and
  optional entered amounts for single (year, person) pairs. An entered amount
  replaces that year's figure, and later years grow from it; each figure is
  rounded (3.2). 0 for a person means no marketplace coverage (employer plan,
  already on Medicare).
- Option (default off): the net premium is a living expense.

Per year, the covered people are those aged 64 or under and alive. Medicare
age is a whole-year approximation: the year a person reaches 65 has no
credit, as the flag (and IRMAA, 6.1) treat it, so someone turning 65 mid-year
loses the part-year credit. The year's benchmark is the covered people's sum.

- Poverty line, household size, and ACA MAGI are the flag's (above). The
  income ratio is ACA MAGI ÷ the guideline.
- Eligible: the ratio is at least 100% and at most 400% (IRC 36B(c)(1)(A); the
  flag's strict inequalities differ at the exact edge only). Above 400% the
  credit is 0, all at once (the cliff); so is a benchmark of 0.
- Applicable percentage: from the Section 36B(b)(3)(A)(i) table in the year's
  reference data. Each tier has an initial and a final percentage; within a
  tier the percentage rises in a straight line from initial at the tier's
  lower bound to final at the next tier's lower bound. As on Form 8962, the
  percentage is read at the income ratio with its fraction dropped (191.69%
  reads at 191%) and rounded to four decimals as a fraction (6.1662% becomes
  6.17%). Eligibility is still judged on the exact ratio.
- Expected contribution = applicable percentage × ACA MAGI, rounded (3.2).
  Credit = benchmark − contribution, not below 0. Net premium = benchmark −
  credit: the household buys the benchmark plan, and takes the whole credit as
  it falls due (no advance payments, no repayment cap). For another plan, scale
  the benchmark input; the credit then shifts with it.
- The year uses the table and guideline of the year's data file. After the
  last data year the table is held at the last year's figures, not indexed
  (8.1): the table moves with premium growth against income growth, which this
  model has no input for. A change of law is a data change (10).
- With the option on, the net premium is paid from the taxable account like
  tax: it is not in the year's earnings average (4.1), and counts in the
  shortfall that sizes automatic withdrawals (7.7, 8.3). Off, it is reported
  only. Both the credit and the net premium are reported either way.
- Reported: per year, the benchmark, credit, and net premium; in the summary,
  lifetime credit and lifetime net premium.

## 7. Withdrawals, contributions and conversions

### 7.1 Contributions

- Per traditional IRA and per Roth: amount, yearly change, start age, end age
  (blank = horizon). Starts in the first plan year at or after the start age
  (a start age already passed starts in year 1), with the entered amount; then
  grows from last year's rounded amount. Not allowed into the conversion account.
- Paid from the taxable account. Traditional contributions are deducted from
  AGI. No IRS limits or eligibility tests. A person's contributions stop after
  their death year.

### 7.2 Scheduled withdrawals

- Up to two schedules per traditional IRA and per Roth, one per inherited IRA.
  Each: amount, yearly change, start and end age (blank = horizon).
- A schedule starts in the first plan year in which its owner's age is at or
  after the start age, paying the entered amount (also when that age is before
  the plan starts).
- The amount grows each year from the prior scheduled amount, whether or not a
  cap applied.
- They are in addition to RMDs and capped at what is available (3.1 order):
  schedule 1 after the RMD, the conversion after schedule 1, schedule 2 after
  the conversion. No schedule can draw that year's earnings.
- IRA withdrawals are ordinary income; Roth and conversion-account withdrawals
  are untaxed. All go to the taxable account.
- A traditional IRA withdrawal by an owner under 59½ also bears the 10%
  early-withdrawal penalty (8.4); a Roth or conversion-account withdrawal by one
  warns (8.4).

### 7.3 RMDs

- From the SECURE 2.0 start age for the owner's birth year (overridable).
- RMD = start-of-year balance ÷ Uniform Lifetime factor at the owner's age, or
  the Joint Life factor when the spouse is the sole beneficiary and more than
  ten years younger. Ages past a table's end use its last factor. The spouse
  case is an input on the IRA (the spouse's birth year, meaning the spouse is
  its sole beneficiary), tested every year. In a couple it must be the
  partner's birth year, and Joint Life applies only while both are alive (the
  death year included); afterwards the Uniform factor applies.
- Paid in the same year (no April 1 deferral) to the taxable account. Same-year
  contributions, conversions, and withdrawals do not change it. Scheduled
  withdrawals do not count toward it; a QCD does (7.5).
- After the owner's death: section 3.

### 7.4 Inherited IRAs

- Up to two. Each: owner, balance, year inherited, rule (stretch or 10-year),
  first RMD age (stretch), 10-year schedule.
- Inherited before the plan (year inherited before the first plan year): it is
  a start balance. Inherited in the first plan year or later (an event): it is
  added at the end of that year, with no RMD or earnings that year; scheduled
  withdrawals and automatic withdrawals may draw it that year. The balance
  entered is the balance at that point. In `t-r` and `r-t` it is outside the
  rebalancing portfolio that year and earns nothing, in every mode. RPM holds
  a stretch IRA inherited at the current age in its start balance, with the
  first RMD age entered, so the import (11.2) maps that to the year before the
  plan. A 10-year IRA inherited at the current age is not mapped: it arrives
  at the end of plan year 1 with no entry that year (V48).
- Stretch: RMD = start balance ÷ factor. The factor is the Single Life
  expectancy at the first RMD age (the owner's age in the year after the
  inheritance), less 1 for each later year. Below 1, the whole balance is paid.
- 10-year: a schedule of ten percentages of the start balance (default 1/10,
  1/9, ..., 1/1), each applied to that year's start balance. Entry k applies in
  the k-th year after the year inherited, so entry 10 empties the account by the
  deadline, the end of the tenth year after the year inherited.
  After entry 10 there is no RMD. A balance left at the deadline gets a
  missed-RMD warning (9.4), once.
- Each inherited IRA has at most one scheduled withdrawal (7.2). Reports show
  inherited RMDs apart from the owners' RMDs (9.2).
- Include switch (RPM's include y/n): `Account.include`, true unless set. A
  switched-off account keeps its inputs but takes no part in the plan or the
  baseline: no balance, RMD, earnings, withdrawals, place in the withdrawal
  order, heirs' tax, or total. The result equals the scenario without the
  account. The engine refuses a scenario that names one as a QCD source (7.5),
  a conversion source or target (7.6), the funding of the SPIA (5.3), or the
  account of a baseline withdrawal adjustment (9.1). A scenario file omits `include` when true, so
  files from before the switch load as included and are written unchanged.
- Ordinary income. No rollover, no conversion, no contributions. May fund a
  QCD. The beneficiary's death changes nothing: the account keeps its
  schedule and the beneficiary's age timeline (section 3's survivor rule is
  for the owners' own IRAs).
- Not modeled: annual beneficiary RMDs inside the 10-year window (enter them in
  the schedule); other eligible-designated-beneficiary rules.

### 7.5 QCDs

- Streams: source IRA (any traditional or inherited IRA), first age of the IRA
  owner, flat yearly amount, number of years.
- A QCD is paid from the source IRA to charity, counts toward that IRA's RMD,
  and is excluded from AGI and from state AGI. If it exceeds the IRA's RMD, the
  excess is an extra distribution. Annual limit and the age 70½ test from
  reference data.
- Mechanics: the IRA pays the larger of its RMD and the QCD; the RMD's cash and
  taxable income are RMD minus QCD (not below 0). The QCD is taken with the RMD,
  before scheduled withdrawals and conversions, and "extra distribution" means
  the IRA falls by the QCD (not taxed, no cash to the taxable account). Streams
  apply in order. An amount before age 70½ (age reached in the year, so 71),
  over the owner's annual limit, or over the IRA's start balance is cut: the
  cut part is not paid, with a warning (9.4). The limit applies to each owner's
  streams together.
- Owner: a QCD from an IRA the survivor took over (section 3) uses the
  survivor's age, limit, and offset; an inherited IRA's QCD stays its
  beneficiary's.
- Offset (IRC 408(d)(8)(A), last sentence): the excluded amount is reduced by
  the owner's deductible traditional IRA contributions for years in which the
  owner is 70½ or older (the year's own included), less the reductions already
  made in earlier years. The reduced part is taxable like an IRA distribution
  (federal and state) and still goes to charity. Input: each person's offset
  carried in from before the plan (default 0).
- Include switch (RPM's QCDs on or off, per stream here): `Qcd.include`, true
  unless set. A switched-off stream keeps its inputs but pays nothing: no QCD,
  no cap or age warning, no use of the owner's limit. The result equals the
  scenario without the stream. It still names a traditional or inherited IRA that
  is switched on. A scenario file omits `include` when true.
- Same in both scenarios.

### 7.6 Roth conversions

- From a chosen person's traditional IRA (default person 1) to the conversion
  account. Entered year by year, or calculated from a starting amount, annual
  change, and age range (blank end age = to the horizon).
- Capped at what is available: start balance + contributions − RMD − SPIA
  purchase − scheduled withdrawal 1. A capped entry gets a warning. A
  calculated series starts like a schedule (7.2) and grows from the uncapped
  prior amount. The conversion account belongs to the converting person; its
  opening balance counts.
- Counted in AGI, provisional income, Medicare MAGI, and state IRA income.
- Plan only: the baseline has none.
- Entered conversions round to `Round_To` (3.2).
- Conversion-account withdrawals: entered by year, or calculated (amount,
  change, start and end age; if the balance is short, the balance is taken).
  A draw is capped at the account's start balance plus the year's conversion:
  the year's own earnings are not available until the next year. Earnings from
  earlier years are in the start balance and can be drawn (8.4.1 orders them
  last). Tax on conversions
  is paid from the taxable account (3.1).
- Optional **fill-to-target** conversions: 7.6.1. New in Retirement Flywheel;
  a scenario without one is unchanged.

#### 7.6.1 Fill-to-target conversions

Each year in an age range, convert the most that keeps one chosen measure at or
under its target. Plan only: the baseline has none (9.1). Not part of RPM
parity; the `parity` switch changes nothing here, and a scenario without a fill
gives exactly the same results as before.

- **Setting** (`Conversions.fills`, up to three, 7.6.2): a target kind and a level (below), and the
  source IRA owner's first and last age (as a calculated series, 7.6; blank end
  age = to the horizon, start default = the first plan year). The rest of this
  section describes one target.
- **With entered or calculated conversions**: they are a floor. The year's
  conversion is the larger of the entered or calculated amount and the fill
  amount; a fill never lowers one. A calculated series keeps growing from its own
  uncapped amounts, not from what the fill converted.
- **Amount**: the largest conversion on the grid below, a multiple of
  `Round_To` (so rounded down), for which the target holds in the year's
  settled figures. It is at most what 7.6 lets the IRA convert (the cap) and
  never negative.
- **Targets**, each judged on the conversion year's own figures, filing status
  and tables (all indexed as in 8.1 and 6.1):
  1. `bracket`: the level is an ordinary rate (0.22). Ordinary taxable income
     (8 step 4) is at or under the top of the bracket with that rate: the lower
     bound of the next bracket. The top rate has no top and is refused, and so is
     a rate that lacks a top, in either filing status, in any plan year: a law change
     (8 step 6) that replaces the rates refuses a target rate it removes.
  2. `irmaa`: the level is a tier from 0 (no surcharge) to 4. Medicare MAGI (6.1)
     stays in that tier or below: at or under the tier's threshold, and under
     the top tier's own start (6.1). The surcharge itself is charged two years
     later against that year's tables and filing status, so a change of status
     or of indexing in between can move the tier actually charged.
  3. `aca`: the level is a multiple of the poverty guideline (4 = 400%). ACA MAGI
     (6.2, including non-taxable Social Security) is at or under the level times
     the year's guideline for the household size. The age rule of 6.2 is not
     tested: set the age range instead. The MAGI and the guideline are the ones
     the flags and the premium tax credit use (6.2), so at exactly 400% the
     credit still applies and one more step loses it. With the credit's net
     premium as a living expense, it is part of the trial (8.3).
  4. `agi`: the level is an AGI in plan year 1 dollars. AGI (8 step 3) is at or
     under it. A yearly change (default 0, so not indexed: a fixed nominal
     figure) grows it, each year's figure rounded to `Round_To` directly from
     the year-1 amount.
  `irmaa` needs the scenario's Medicare inputs (6.1); `aca` needs none (6.2).
- **Solving**: a conversion changes taxable Social Security (8 step 2), state
  tax, the tax paid, and with automatic withdrawals the withdrawals, the
  taxable account's earnings and so the interest income (8.3: conversion, tax,
  withdrawal, earnings, income, conversion). So the year is evaluated in whole
  trials, each with its own 8.3 solve inside, never from a formula:
  1. with no fill (entered or calculated amount only). If the target fails
     here, convert nothing more and warn (9.4);
  2. with the conversion that would meet the target if each dollar converted
     added one dollar to the measure. Taxable Social Security, the senior
     deduction phase-out and tax-bracket kinks make the measure rise faster, so
     this usually overshoots; if the IRA cannot convert that much the cap is the
     answer when the target holds there (warning, 9.4, unless the IRA has
     nothing left to convert);
  3. then secant steps on the measure, each hit followed by one more multiple of
     the grid (a straight stretch ends there), and plain bisection after six
     steps; typically 5 to 10 trials, never more than about 40.
  The grid is `Round_To`, but at least $1 when automatic withdrawals are on:
  their solve stops within $1 (8.3), so the measure jitters by about that much
  and a finer grid would only chase the noise. Tolerance: none beyond the grid.
  The answer meets the target and the next multiple does not. A trial leaves no
  trace: warnings and the year-to-year schedule state (7.1, 7.2, 7.5) are put
  back before each one.
- **Limits**: the search assumes the measure does not fall as the conversion
  rises. It can, rarely: with automatic withdrawals draining the source IRA
  first, a bigger conversion leaves less to draw and moves withdrawals to a
  tax-free account. The result still meets the target and the next multiple
  fails, but a larger one might also meet it.
- Not modeled: per-year targets, and a fill from more than one source IRA.

#### 7.6.2 Several targets

Use: an ACA limit in the years before Medicare, then an IRMAA tier; or a
bracket top that caps every year while another target binds in some of them.

- **Setting**: up to three targets (`Conversions.fills`), each a 7.6.1 fill with
  its own kind, level, age range and, for `agi`, yearly change. Kinds may repeat
  (12% to 64, then 22% from 65). Empty slots are left out; with none, the plan
  has no fill. A plan with one target is exactly the 7.6.1 fill.
- **Active targets**: a target is active in a year when the source IRA owner's
  age is in its range. Ranges may overlap; where they do, the target that allows
  the smallest conversion that year sets the amount. This is intended: IRMAA looks back
  two years (6.1), so the income at 63 sets the surcharge at 65 and an IRMAA
  target from 63 can run alongside an ACA limit to 64.
- **Amount**: the largest conversion on the 7.6.1 grid for which every active
  target holds. Under the 7.6.1 assumption that each measure does not fall as the
  conversion rises, that is the smallest of the amounts each active target
  allows alone. A year with no active target has no fill. The floor (entered or
  calculated amounts) and the cap are unchanged.
- **Solving**: solve each active target on its own as in 7.6.1, in slot order,
  each from the year's opening state (a trial leaves no trace). The year's
  amount is the smallest answer; one more trial at it closes the year, unless
  the last search already ended there. No search is bounded by another, so the
  answer of each target is its 7.6.1 answer even where a measure does not rise
  with the conversion (7.6.1 Limits). The year's trials stay within about 40 per
  active target, plus one.
- **Warnings** (9.4): "already exceeded with no fill" is given for each target
  that fails. "Stops at what the IRA can convert" applies when the cap is below
  every active target's answer. With more than one target in the plan, both name
  each target by slot and level ("target 2 (AGI $90,000)") and the tab's notes do the
  same; with one target the wording is as in 7.6.1. The sweep's warning count
  (9.5) is years with any fill warning, so a year counts once.
  With several targets, the tab's "already exceeded" line for a run of years also names
  the other targets active in any of those years, which the year's floor makes unused:
  "; targets 2 and 3 are not used in those years". A target active in only some of them
  is named with those years, "target 2 (2034-2036) is not used"; with none active the
  clause is left out. A target that is itself already exceeded in a year is not named
  for that year (each line would call the other's target unused); years are given as
  runs, "target 2 (2038, 2040)".
- **Storage**: a scenario file holds `conversions.fills`, a list of up to three
  targets; a file saved before this (`conversions.fill`, one target or `null`)
  loads as a list of one, unchanged. The editor's keys for slot 1 are
  `fill` (on or off), `fill_kind`, `fill_bracket`, `fill_irmaa`, `fill_aca`,
  `fill_agi`, `fill_change`, `fill_from`, `fill_to`; slots 2 and 3 repeat them as
  `fill2_*` and `fill3_*`, as scheduled withdrawals number their slots (7.2).
  Slot 2 and 3's `_kind` includes `none` (the default), which leaves the slot
  out; slot 1's Fill to of None sets `fill` off and keeps its kind. A slot counts
  only when the slot before it does: a target kept behind a None is not read.
- **Tab** (Roth conversions, step 2): one block per slot, headed Target N: Fill to (the kind), its level,
  From age and To age. Slots 2 and 3 show once the slot before has a target,
  behind an "Add another target" button, which turns the next slot into a
  target (a 22% bracket to start with) and reloads the tab, as Setup's Add row
  does.
  Each block has a × beside its Fill to select, as Setup's rows do (slots 2 and 3
  always; slot 1 while a second target shows). Removing target N moves the later targets up, so no gap is left;
  the last slot becomes None, and removing the only target is the same as a
  Fill to of None. The move is made by the server from the posted form, so the
  draft, Save and Discard changes treat it as any other edit.
- **ACA without inputs**: with the ACA income limit chosen and no ACA block in the
  plan, the target's block says "Without ACA inputs this only caps income.
  Premium credits aren't modeled. Add them in Setup under Health insurance."
  (Setup links to the ACA switch, `#f-aca`). The option stays listed. The line
  shows and hides with the Fill to select, as the other kind-dependent fields do.
- **Set by** (Roth conversions grid): with at least one target in the plan, a
  column beside the converted amount says what set each year's conversion, and
  the row's screen-reader text repeats it. "Minimum": the step 1 amount was
  more than the targets allow, so it stands as the floor. The binding target's
  label ("ACA 400%", "IRMAA tier 0", "22% bracket", "AGI $90,000"): a target set
  the amount (the first such target when two allow the same). "All of IRA 1": the
  IRA's cap stopped the conversion below every active target. Blank: nothing
  converted, or no target is active that year. The engine carries it on each year
  (`YearRow.fill_by`) and changes no figure.
  A row whose Set by differs from the row before's (read from the rows, so a change
  to or from blank counts; never the first row) has a heavy top rule.
- **Layout** (Roth conversions tab): the settings (the accounts, Show withdrawals, step 1
  and step 2, with Compare) and the year table are inside the one form. When the form
  is wide enough for both at full width (a container query in three tiers, each sized
  from the table measured in a browser with its bar at the 12rem minimum: 87rem while
  withdrawals are hidden and step 1 is not Amounts you enter, 95rem with withdrawals
  showing, 105rem with amount inputs), the settings are a 26rem column beside
  the table. Below that, including on a phone, they collapse into
  a details, "Edit conversion settings", with a one-line summary (the accounts, step 1
  and each target; kept current by an out-of-band swap as the target summaries are),
  above a full-width table. The details opens when a field of the settings (not a cell
  of the grid) has an error. The accounts row (Convert from, Into and, for a Conversion Roth, its balance and return)
  uses the step fields' label and control columns. Show withdrawals sits under it, above
  step 1, outside the grid. A comparison of other targets shows above the year table (at
  the top of the table's column when side by side, between the settings and the table
  otherwise), still inside the form, and scrolls into view while it loads and when it
  arrives (without smooth scrolling under reduced motion); Hide returns focus to its
  Compare button. The test's results stay full width below.
  Step 2's note ("Unsure which target to use?") points to each target's Compare button and
  links to Test one target by itself, which the link opens and scrolls to, also when the
  address is already that link's.
  Nothing is pinned or sticky. A step 1 mode switch (it reloads the page) returns to
  the settings, and ticking Show withdrawals opens them, so a change that narrows the
  layout never hides the settings that were in use. The bracket bar and its header
  labels fill their column.
- **Year table**: the bar column's header holds the key (Other and Conversion swatches,
  the ACA swatch when marks show) as one group on a line under the title, above the rate of
  each mark over its place; a visible
  caption says what the marks and bars are, that figures are in each year's own
  dollars, and, as they apply, what the heavy rule and the ACA marks mean (this is the
  text key for screen readers). The two year-end balances are one column, "At year
  end": the source above the target, each labelled.
- **Test one target by itself** (9.5, 9.5.1): each run still sweeps one target. Its table has a bar column
  for the measure picked by "Show in the chart" (no separate chart): a bar from a shared zero rule
  per row, in the plan's colour where the figure is better than the baseline and the
  unfavourable colour where it is worse, the best row's bar outlined. The line above
  the table words the ages tested as the target summaries do, so a From age of 0 reads as no
  lower bound ("covered up to age 70", "covered the whole plan"), never "ages 0".
  The From age placeholder and the "blank uses" hint show the converting person's first age
  where the plan's own From age is blank (0).
  A row has **Add** only when the draft has no conversions (step 1
  None, no targets): it puts the tested target in slot 1 over the tested ages,
  so the plan is exactly the run that was measured and keeps following the
  target when other inputs change. Otherwise no row has a button, and a line
  under the table says to add a target or open Compare other targets for one.
  Copying a plan's converted amounts into amounts you
  enter is a possible separate action, not part of this. With several targets the
  plan is no single target: no row is marked "current plan", the default ages
  span all the targets (earliest start to latest end), and an AGI row carries the first AGI target's amount and
  yearly change (such a plan has no row to add).
- **Compare** and the baseline: unchanged (the baseline has no fill).
- **Not covered**: a target on a measure other than the four kinds, a
  per-target source IRA, and more than three slots.

### 7.7 Automatic withdrawals

- Off by default. When on, if the taxable account would end the year below a
  minimum (input; default 0), withdraw the shortfall.
- Default order: person 1 IRA, person 2 IRA, inherited IRA 1, inherited IRA 2,
  person 1 Roth, person 2 Roth, conversion account (configurable), whatever
  the order the accounts are entered in. Each account
  is drawn to zero, including that year's earnings, before the next: the most
  an account gives up is T with `avail - T + earnings(T) = 0`, where `avail` is
  its balance after other flows, and earnings use the 4.1 average with T as a
  flow (`T = (avail + rate × (start + avail) / 2) / (1 + rate / 2)`), rounded
  (3.2). A drained account ends at 0.
- The order may list only some accounts; an unlisted account is never drawn
  automatically (RPM never draws Roth 2). No account may be listed twice. The
  model warns once if an unlisted account has a balance while taxable ends
  below its minimum.
- The shortfall counts every taxable-account flow of the year. Sizing: 8.3. Cap
  under `parity`: P16a.
- Taxed like scheduled withdrawals, including the early-withdrawal penalty and
  warning (8.4). The penalty is part of the tax the sizing covers (8.3), so a
  draw from an IRA owned by someone under 59½ is larger than the same shortfall
  at an age without the penalty.

## 8. Taxes

Federal, per year:

1. Ordinary income = wages + pensions + other income + taxable SPIA income +
   taxable interest and dividends (4.4) + IRA distributions (withdrawals,
   automatic withdrawals, RMDs, inherited-IRA distributions and conversions,
   minus QCDs) − deductible contributions + an AGI adjustment input.
2. Taxable Social Security (IRS Pub. 915): provisional income = half of
   benefits + all other income in step 1 + qualified dividends/LTCG +
   tax-exempt interest. Base amount $25,000 single / $32,000 joint; additional
   amount $9,000 / $12,000; not indexed. The 50% tier is half the lesser of
   (provisional − base) and the additional amount; 85% applies above; the
   result is capped at 85% of benefits. Joint figures apply until the
   single-filing year. From the "tax on benefits ends" year, taxable benefits
   are 0, federal and state.
3. AGI, then the larger of standard and itemized deduction. Standard includes
   age 65+ additions (each living filer's own age, so a survivor is judged on
   their own) and any temporary deductions in law. These come from reference
   data, not user input. Example: the 65+ deduction under the One Big Beautiful
   Bill Act (OBBBA) is $6,000 per person aged 65+ for 2025-2028, then $0. Each
   person's amount is reduced, not below 0, by 6% of MAGI (AGI plus excluded
   foreign income) over $75,000 single / $150,000 joint (IRC sec.
   151(d)(5)(C)(iii)). It applies with either deduction. Itemized:
   first-year amount (used as entered), yearly change (later years from the
   prior year's figure, to $50), end year (the last year it applies; blank =
   horizon). The larger of itemized and standard (with its 65+ additions)
   applies; the senior deduction is added to either. MAGI's excluded foreign
   income is the Medicare input of that name (6.1); without it, MAGI = AGI.
4. Ordinary taxable income = taxable income − qualified dividends/LTCG, floored
   at 0. Ordinary brackets on that; qualified dividends and LTCG stacked on top
   at 0/15/20%, using total taxable income (so unused deductions shelter
   LTCG).
5. Net investment income tax: 3.8% of the lesser of net investment income (NII) and
   MAGI (AGI plus excluded foreign income, as in step 3; IRC 1411(d)) over the
   threshold ($200,000 single / $250,000 joint, not indexed). NII
   = taxable interest and dividends + qualified/LTCG + taxable SPIA income +
   entered LTCG + the gain realized on taxable-account sales (4.5), each counted once, less the state tax allocated to NII when
   itemizing: min(state tax, state and local tax (SALT) cap) × NII ÷ AGI (the ratio at most 1), not
   below 0. The SALT cap (IRC 164(b)(7), data) is the year's cap less 30% of
   MAGI over its threshold, not below $10,000; cap and threshold grow 1% a year
   through 2029 by law, then the cap is $10,000.
6. Indexing after the last published year: 8.1. A user can schedule one
   federal law change (for example a sunset) from a given year, which must be
   a plan year. It replaces these reference figures, and only these, for that
   and every later year, in the plan and the baseline alike: the seven ordinary
   rates (one set, both filing statuses); the six ordinary bracket tops of
   each filing status (single and joint), which with the rates make the
   brackets of step 4; and the standard deduction of each filing status
   (before the 65+ additions). Rates and a status's tops are given whole or not
   at all; each of the two deductions is optional on its own; a figure left
   blank keeps its reference value, or its 8.1 indexing past the last data year.
   Rates are at least 0 and under 100%; tops are above 0 and strictly rising.
   The figures are in the change year's dollars, used as entered in that year.
   Each later year indexes the replaced bracket tops (to Round_To, at most $100)
   and standard deductions (to $50) from the prior year's rounded figures by
   the federal rate (8.1), whether or not the year has a data file. Everything
   else stays as it is: the 65+ additions, the LTCG thresholds, the senior
   deduction, NIIT, the SALT cap, and Social Security's thresholds. RPM's version
   replaces only the ordinary rates (V46).
7. Exclude income taxes (off by default): every income tax is 0 in every year
   and in both scenarios: federal ordinary tax, the tax on qualified dividends
   and LTCG, NIIT, and state tax. Taxable income, AGI, and the other tax-return
   lines are still computed and shown, so IRMAA, taxable Social Security and
   the bracket view still work; IRMAA is a premium, not an income tax, and
   stays. The heirs' tax estimate (9.3) is not affected. With taxes excluded
   the comparison shows only differences in growth, RMDs, and withdrawals.
   The summary strip shows when this is on. RPM's version leaves LTCG tax and
   NIIT in (V44).

### 8.1 Indexing after the last data year

- One user-set federal rate. Indexed: standard deduction (joint: twice the
  indexed single amount, IRC 63(c)(2)(A)), 65+ additions,
  ordinary bracket tops, LTCG thresholds, the ACA poverty guideline, the QCD
  limit (the last data year's limit compounded, to the nearest $1,000).
- Not indexed: Social Security thresholds, NIIT thresholds and rate, the OBBBA
  amount, RMD and life-expectancy tables, the ACA applicable-percentage table
  (held at the last data year's, 6.2).
- IRMAA tiers use the living-expense inflation rate (6.1). State figures use
  their own rate (8.2).
- A rate of 0 freezes every indexed federal figure. Rounding: 3.2.
- A scheduled law change (8, step 6) starts its own chain: the bracket tops and
  standard deductions it replaces index from the entered figures, not from the
  data files, in every year after its own.

### 8.2 State

- Up to two states; the user can enter a move to the second state in a given
  year (the second state applies from that year on). Each state uses either a
  flat percentage (of state AGI or of state taxable income) or up to N brackets
  per filing status. Retirement Flywheel bundles no state rules: every figure is
  an input.
- State AGI = federal AGI with a per-state inclusion fraction for: taxable
  Social Security (0 or 100% of the federal taxable amount), each pension and
  other-income stream, IRA distributions and conversions net of QCDs, LTCG, and
  the taxable account's tax-exempt interest. Plus a state AGI adjustment input.
  A fraction of 1 leaves the federal amount in (the default); the tax-exempt
  interest fraction adds that interest, which is outside federal AGI (default
  0). The adjustment is entered per year. A stream included in part (a fraction
  strictly between 0 and 1) is rounded to `Round_To` before it joins state AGI,
  each stream on its own, so state AGI can differ from the exact figure by up to
  half a rounding unit per stream.
- Deduction: state standard deduction per person, or the federal itemized amount
  (the year's entered itemized figure, 0 after its end year, even when the
  federal return takes the standard deduction). Exemption per person. Count: 2
  while married, 1 after. State taxable income = state AGI − deduction −
  exemptions, floored at 0.
- A state escalation rate indexes deduction, exemption, and bracket tops from
  plan year 2. Each state escalates from plan year 1 whether or not it is the
  current state, each year from the prior year's rounded figure (3.2).
  Deduction and exemption escalate as one household total, not per person: the
  year-1 total is the per-person figure times the year's count, and each later
  year is the prior total times the escalation, nearest $50. When filing turns
  single, the total is rescaled by the change in count (1/2) before rounding.
  Single filers: unchanged. [tax R23]
- State tax uses the same year's federal figures; no separate loop. It is
  paid from the taxable account like federal tax and is part of the tax that
  sizes automatic withdrawals (7.7, 8.3).

#### 8.2.1 Progressive state tax in the editor

The engine already computes everything in 8.2. This section specifies the editor
that exposes it, so that a household in a graduated-rate state (for example
California, New York, or Oregon) can model it.

Decided: no bundled state rules (section 12). The user enters every figure
from their state's instructions. The editor helps by putting the inputs in
the order those instructions use, and by saying which year the figures
should come from (the plan's start year).

**Inputs.** The Taxes section gets a **State income tax** subsection, one
column per state headed **Your state** and **After the move**:

- **Method:** None, Flat rate, or Brackets. Existing scenarios open as Flat
  rate (state rate > 0) or None (0); their results do not change.
- **Flat rate:** the rate and its base, state AGI (today's only option, the
  default) or state taxable income.
- **Brackets:** a table of 12 rows to start with (**Add row** gives more, up to
  40), each a lower bound and a rate, with the first bound fixed at 0. Single
  and married filing jointly have separate tables. A **Same as single**
  checkbox, on by default, hides the joint table (V19 behavior: `brackets_mfj`
  is None).
- **Deduction:** the state standard deduction per person, or the federal
  itemized amount. **Exemption:** an amount per person.
- **Bracket growth %:** a yearly rate that indexes the deduction, exemption, and
  bracket bounds from plan year 2 (8.2). Blank means the plan's inflation;
  0 freezes them.
- **Income the state taxes:** one share per stream in `STREAMS`: Social Security
  (Taxed or Not taxed), IRA distributions and conversions, long-term capital
  gains, each pension and other-income stream, and the taxable account's
  tax-exempt interest. Each share is 0 to 100%. The default is 100%, except
  tax-exempt interest, which defaults to 0. Collapsed by default, with a
  one-line summary of anything that differs from the default.
- **Move:** an optional second state, with the same inputs and a move year
  (`state_move_year`). The second state applies from that year on. A blank
  move year means no move, and the second state's inputs are then hidden and
  not read. The first state needs a method (not None) to move from. The states
  are stored as "State" and "State 2"; the names are not editable.

**Validation.** The editor uses the engine's own `StateRules` checks:
bracket bounds must rise, bracket rates must be from 0 to 99.99%, and so on.
The editor limits a flat rate to 0 to 20%. It shows
each error beside the field it concerns, never as a whole-form error. A
bracket row with a blank bound and a blank rate is ignored. A row with one
of the two filled in is an error.

**Outputs.** The "Assumptions and sources" panel on Results names the method.
For brackets it shows the top rate and the year-1 bound at which the top rate
starts. The Year detail tab already shows state tax per year. For a plan with
a move, the detail also names the state for each year.

**Import.** An RPM workbook's state brackets, deduction, exemption, escalation,
and income shares map to these inputs, and its second state too (11.2).

**Tests.** A golden household in `docs/examples/golden-state.md` already
exercises the bracketed engine. The tests that come with the editor:

- a form round trip (values to scenario to values) for each method;
- an existing flat-rate file opens unchanged and gives the same results;
- a bracket table with bounds out of order shows an error on that row;
- a move year before the start year shows an error on the move year.

**Out of scope.** Local or city income tax, state AMT, credits, state
treatment of IRMAA or ACA, and any built-in table of states.

### 8.3 Circularity

Earnings exclude same-year taxes (4.1), so tax never feeds back into earnings.
The only loop is automatic withdrawals (7.7): they are sized to cover the year's
shortfall, which includes the year's tax and the taxable account's earnings,
both of which depend on the withdrawals. The solve covers earnings as well as
tax, and the net ACA premium (6.2, a function of AGI) when it counts as an
expense: each trial withdrawal is evaluated for earnings, tax, premium and
shortfall together.

- Default: solve each year exactly by fixed-point iteration on the withdrawal
  amount (tolerance $1, max 50 iterations). With `Round_To` above $1, stop when
  two successive withdrawals round to the same amount (with rounded trial
  amounts, that is the same test as the tolerance). Rounding can make the trial
  amounts alternate between two values; stop then too, at the larger one, so the
  taxable account keeps its minimum. Report any other non-convergence.
  Never depend on spreadsheet-style iterative calculation.
- A fill-to-target conversion (7.6.1, 7.6.2) is an outer search around the year (one search per active limit): each
  trial conversion runs the whole year, this solve included, so the target holds
  after the loop settles.
- The realized gain on taxable-account sales (4.5) is part of each trial: a
  larger withdrawal changes the net sale, the gain and the tax together.
- `parity`: size the shortfall with the prior year's total tax, 0 in year 1
  (P1). The taxable account may then end below its minimum. The net ACA premium
  is not an RPM figure: it is always the year's own, at the automatic withdrawal
  being tried (in P13's single pass, at none).

Not modeled in v1: AMT, deduction phase-outs other than the OBBBA 65+
deduction's, credits, Roth rules beyond the conversion account's five-year
clock and ordering (8.4.1; 8.4 warns), non-deductible
IRA basis, contribution limits, payroll tax, the Social Security earnings test,
capital losses and carryforwards. Cost basis is one average for the taxable
account (4.5), not per lot.

### 8.4 Early-withdrawal penalty

An additional 10% federal tax on traditional IRA withdrawals before age 59½
(IRC 72(t)(1), (2)(A)(i)). RPM does not model it. The rate and the age are in the
reference data (10), not indexed.

- **Base.** The year's scheduled withdrawals (7.2) and automatic withdrawals
  (7.7) from traditional IRAs, in the tax-return year they are paid. Not in the
  base, so never penalized: RMDs, Roth conversions, QCDs, withdrawals from
  inherited IRAs (7.4), and everything from a Roth. Draws from the conversion
  account are penalized only as 8.4.1 says. RMDs cannot fall under 59½ anyway (the RMD start age is 72 or more, 7.3).
- **Age.** The law (IRC 72(t)(2)(A)(i)) turns on the day the owner reaches
  59½. The engine keeps a birth year and a birth month (3; blank = January) and
  assumes birth on the 1st of that month *m*, so 59½ is reached on the 1st of
  month *m* + 6. The penalty falls on the part of the year's base before that
  date, taking the draws as spread evenly over the year (pro rata by months).
  With *a* the owner's age in the plan year, the fraction of the base penalized is:
  1 for *a* under 59; at 59, (*m* + 5)/12 for *m* of 1 to 6 and 1 for *m* of
  7 to 12; at 60, 0 for *m* of 1 to 7 and (*m* − 7)/12 for *m* of 8 to 12; 0 from
  61 on. The owner is the person whose age drives the account's RMD (3, 7.3):
  the account's owner, or the survivor after the owner's death, who takes the IRA
  over (3); the fraction uses that person's birth month. For example, a
  $20,000 draw at 59 by an owner born in March (*m* = 3): 59½ is September 1, the
  first 8 months are before it, and the penalty is 10% × 20,000 × 8/12 = $1,333.33.
  An owner born in December reaches 59½ on June 1 of the year their age is
  60, so that year's penalty is 10% × 20,000 × 5/12 = $833.33. No exception in
  IRC 72(t)(2) is modeled (death, disability, first home, medical costs,
  education, substantially equal payments, and so on).
- **Amount.** 10% of the base, rounded (3.2). It is a separate line of the
  return, after NIIT, and not part of the ordinary or capital-gains tax. It is
  inside the year's total tax, the federal tax of 9.2, and the lifetime and
  present-value tax figures; it is not deducted from AGI and adds no taxable
  income. The year rows carry it as `penalty` (also `tax.penalty`); the Taxes
  tab, the CSV, and the Year detail tax lines show it only in a plan in which
  some year has one, so a plan without it reads as before.
- **Circularity.** The penalty is computed in each trial of an automatic
  withdrawal, from that trial's draw and its pro-rata fraction, so the sizing
  (8.3) covers it.
- **Excluded taxes.** With income taxes excluded (8, item 7) the penalty is 0
  too.
- **Parity.** P19: under `parity` there is no penalty, as in RPM.
- **Roth warning.** A year in which any part of it is before the owner's 59½
  date (same rule and same owner, so the survivor after a death) and the owner
  withdraws from a Roth, by a schedule or an automatic draw, or draws earnings
  from the conversion account (8.4.1), gets one warning (9.4) naming the
  accounts and the whole amount drawn. Roth earnings taken early can bear tax
  and the 10% penalty; that is not modeled, so the warning is the only sign. It
  is emitted under parity too.

#### 8.4.1 Conversion five-year rule

A converted amount withdrawn within five years of its conversion, before the
owner's 59½, bears the 10% penalty of 8.4 (IRC 408A(d)(3)(F)). Withdrawals come
out in a fixed order (Treas. Reg. 1.408A-6, Q&A 8): contributions, then
conversions oldest first, then earnings. Only the conversion account is
tracked; this is the early-retiree conversion ladder.

- **Layers.** The conversion account holds, in order:
  1. its opening balance, one layer assumed clear of every clock (the engine
     does not know when it was converted);
  2. one layer per plan year with a conversion (7.6, 7.6.1), its amount that
     year's conversion, dated that year;
  3. earnings: the balance less the other layers, never below 0.
  A layer is the whole conversion: no IRA basis is modeled (8), so all of it
  was taxed when converted. A loss reduces earnings first; a layer is never
  reduced by a loss, even one that leaves the balance below the layers. This is
  how the rule works: the ordering counts amounts converted, not their current
  value (Treas. Reg. 1.408A-6, Q&A 8), so a converted amount keeps its clock
  until it is withdrawn.
- **Draws.** Every draw from the conversion account (an entered or calculated
  withdrawal, 7.6, or an automatic draw, 7.7) uses up the layers in the order
  above, the oldest first. Draws in a year are taken together, after the
  year's conversion is added (7.6 lets the year's conversion be drawn).
- **Clock.** A layer dated year *y* is early in years *y* to *y* + 4 (the clock
  starts on 1 January of the conversion year, so it is clear from *y* + 5).
- **Penalty.** The part of the year's draw that comes from early layers joins
  the 8.4 base, with the same 59½ fraction, owner (the converting person, or
  the survivor after a death) and rounding. A draw from the opening layer,
  from a clear layer, or from earnings is not penalized. A draw from earnings
  before 59½ gets the Roth warning (8.4).
- **Other Roths.** A Roth account's balance is assumed to be all contributions
  or clear conversions: no tax or penalty, and the Roth warning before 59½.
- **Circularity.** Automatic draws are sized in trials (8.3), and each trial
  uses its own layers, so the sizing covers the penalty. A trial leaves the
  layers as they were.
- **Baseline.** It has no conversions (9.1), so only the opening layer.
- **Parity.** P19: no penalty under `parity`.
- Not modeled: the Roth contribution and conversion history before the plan,
  the five-year clock for earnings (qualified distributions), tax on earnings,
  ordering across a person's other Roths, and the exceptions of IRC 72(t)(2).

## 9. Scenarios and outputs

A **scenario** is a complete input set. The core comparison is
*baseline* (no conversions, primary Social Security benefits) vs *plan*. Users can save,
name, clone, and diff scenarios.
Saved scenarios are JSON files in `$XDG_DATA_HOME/flywheel/scenarios`
(default `~/.local/share/flywheel/scenarios`; on Windows
`%LOCALAPPDATA%\flywheel\scenarios`), or in `$FLYWHEEL_SCENARIOS`; pages
show the folder with `~` for the home directory.
Each file carries `format` (`flywheel-scenario`), `version`, and the
`app_version` that saved it. Version 1 stays open until app v1.0: a layout change
before then is read in place from older version-1 files. After v1.0 a change
the previous loader cannot read bumps `version`, with an upgrade step from each
earlier version. A file newer than the app is refused with the version that saved
it, never partly read.

Files saved before the claiming age took months store whole-year claiming ages
and first-year months *m* per benefit set. They are read in place (version 1):
the owner's birth month becomes 13 − *m* from the primary set (the alternate
set when only it holds a benefit for that person), and every claiming age keeps
its whole years. An alternate set whose *m* differs keeps its claiming age, so
its first benefit year pays the share the birth month gives rather than *m*/12;
later years are unchanged.

### 9.1 Baseline

The baseline is the plan with:

- no Roth conversions, entered, calculated, or fill-to-target (its conversion
  account keeps its opening balance and its withdrawals);
- the primary Social Security benefits, whatever the plan's Social Security case
  (11.1). To baseline a different claiming age, enter that age in the primary set,
  the plan's in the alternate set, and choose the alternate case;
- optional base-only IRA withdrawal adjustments: an amount added to each
  scheduled traditional-IRA withdrawal, with the plan schedule's ages and
  growth (default 0), per withdrawal of a named IRA and never below 0. Meant to
  drop withdrawals the plan needs only to pay conversion tax. Inherited IRAs
  are not adjusted.

The adjustments belong to the plan scenario. Two arbitrary scenarios can also be
compared (the first minus the second). They may start in different years or run
different lengths (a death age also shortens a horizon). Both projections are
trimmed to the years they share, from the later first year to the earlier last
year, and the summary, the year-by-year table, and the charts cover only those.
Present value anchors at the first shared year (year 1 of 9.2), and the ending
balance and the heirs' tax come from the last shared year. The comparison says
when this window is narrower than either scenario's own projection. Scenarios
that share no year are refused.

Everything else is shared, including one-off and AGI adjustments and scheduled
law changes. Each case computes its own balances, RMDs, taxes, IRMAA history
and automatic withdrawals.

### 9.2 Per-year and summary outputs

Per year, per scenario:

- Start/end balance and earnings per account; contributions, withdrawals, RMDs,
  conversions, QCDs.
- Portfolio change by kind and net cash flow, for the plan only: the Cash flow
  tab (11.1). Its Portfolio row is the net cash flow across the household's
  edge; transfers between accounts are not changes.
- Income by source; AGI, Medicare MAGI, taxable income; federal (ordinary, LTCG,
  NIIT, early-withdrawal penalty) and state tax; IRMAA surcharge and tier; ACA flags (6.2, computed every year; shown as
  "ACA eligible" columns in Year by year); ACA
  benchmark premium, premium tax credit and net premium (6.2).
- Average federal rate = federal tax ÷ taxable income (0 if none). Marginal
  rate = rate of the highest ordinary bracket with income.
- After-tax income = earnings of all accounts + Social Security + SPIA
  payments + pensions, other and earned income − federal and state tax. It is
  not spendable income: it counts IRA and Roth growth and leaves out
  withdrawals.
- Withdrawal rate = (living expenses + taxes − guaranteed income − distributed
  taxable earnings) ÷ start balance.
- Expenses and warnings (9.4).

Summary: ending portfolio (nominal and present value), lifetime taxes (federal
including NIIT and the early-withdrawal penalty, state, total; present value of the total), lifetime IRMAA
surcharges (reported next to taxes, not in them), each person's ACA-eligible
years (the flags' count, plan and baseline; shown when anyone is 64 or under in a plan
year), lifetime ACA premium tax
credit and net premium (only with the ACA inputs, 6.2), lifetime after-tax income
(nominal and present value), lifetime RMDs from the owners' IRAs (inherited
IRAs separate), the heirs' tax benefit (9.3), and the number of years the plan's
portfolio ends above and below the baseline's. Each is shown for both cases and
as plan minus baseline. Lifetime figures are plain sums of the yearly figures.

**Unfavourable differences.** Wherever a plan-minus-baseline difference is
shown (summary strip, Compare, Year by year, the conversion comparisons), it is coloured as
bad when it is worse for the household: lower for the portfolio, after-tax
income, and the ACA credit; higher for taxes, IRMAA, heirs' tax, and the ACA net
premium. RMDs and ACA-eligible years are neutral and never coloured. The sign
stays on the number, so colour is never the only signal.

**Present value.** A year-t amount (t = 1 for the first plan year, end-of-year
timing) is divided by ((1 + inflation) × (1 + real discount rate))^t, using the
living-expense inflation rate. The ending portfolio uses t = N. Results are
rounded to `Round_To` (parity: P3). A present value of a series is the sum of
the unrounded discounted years, rounded once. The real discount rate is an
output setting (default 3%), shared by both cases, and saved with the scenario.

**Break-even.** Value in year t is the end-of-year portfolio, every account,
less the heirs' tax of 9.3 as if the plan ended that year (that year's end
balances; the heirs' returns default to that year's account rates), nominal;
the same for the baseline. Under the "rmd" pattern the heirs' age is the setting less
the years from t to the plan's last year (the setting is the age in the year after the
plan; at t the heirs are younger by that gap, never below 0). The break-even year is the first year from which the
plan's value is strictly above the baseline's in every year through the end. If
the plan is ahead from its first year, that year. Never ahead for good: "never";
plan and baseline equal in every year (no conversions): "not applicable". The
break-even age is each person's age in that year ("84 / 82" for two people; "deceased"
for one who has died by then), with the year. The app labels the plan minus
baseline value "Value of conversions", not "Conversion value": at brokerages
and on Form 8606, a conversion's value is the amount converted.

### 9.3 Heirs' tax benefit

The heirs' tax is projected under the 10-year rule for baseline and plan; the
benefit is baseline tax minus plan tax.

1. Every traditional IRA (both people's) and inherited IRA is drawn by the
   heirs over the 10 years after the plan ends, starting from its
   end-of-final-year balance (a negative balance counts as 0).
2. Each account grows at its own heirs' return: the "heirs' return" inputs, one
   per account, defaulting to the account's rate in the final plan year. The 4.1
   average applies: with start balance B and draw W, earnings = return ×
   (B + B − W) / 2, none if B − W is 0 or less.
3. Draw-down pattern (output setting):
   - `even` (default): in year k of 10, balance / (11 − k), so year 10 empties
     the account.
   - `rmd`: the annual minimum as in 7.4's stretch: the balance divided by the
     Single Life factor (reference data) at the heirs' age in the first year
     after the plan (output setting, default 50), less 1 for each later year (a
     factor below 1 draws the whole balance); then the whole balance in year 10.
4. Each year's tax is the flat heirs' rate (default 20%) on that year's draws.
5. The 10 years of tax are discounted to the end of the plan, year k by
   (1 + d)^k, where d is an output setting (default: the scenario's inflation
   rate), and summed: one rounding of the sum, as for present value (9.2).
6. The taxable account gets a basis step-up at death: no heirs' tax. Roth and
   the conversion account: none.

The rate, pattern, heirs' age, discount rate, and returns are output settings
shared by both cases. The "RMD divisor" setting (default 14.8) belongs only to
the one-year estimate of P17 and is unused otherwise; it stays so that saved
scenarios keep loading. Settings added later default when a saved
scenario lacks them. Each draw, each account's earnings, and each year's tax is
rounded (3.2).

### 9.4 Warnings

- Negative end balance in any account, any year (count of years per case).
- Non-convergence of the automatic-withdrawal solve.
- A Roth withdrawal, or a draw of conversion-account earnings, by an owner
  under 59½: tax on Roth earnings is not modeled (8.4, 8.4.1).
- Taxable account below its minimum after automatic withdrawals (by more than
  the larger of $1 and `Round_To`), and an unlisted account holding a balance
  then (7.7).
- An entered conversion or scheduled withdrawal capped by the available balance.
- A fill-to-target conversion (7.6.1, 7.6.2) whose target is already exceeded with no
  fill (one warning per failing limit), or that stops at what the IRA can convert while
  every active limit has room.
- SPIA purchase skipped (price above the funding account's start balance).
- QCD before the eligible age or above the annual limit.
- Missed RMD: a 10-year inherited IRA with a balance after its deadline (other
  RMDs are taken automatically).

Each warning keeps its text (`year: message`) and also carries what happened:
a kind (negative balance, solve not converged, taxable below its minimum, idle
account, capped scheduled withdrawal, capped conversion, capped conversion-account
withdrawal, early Roth withdrawal, fill target exceeded or limited, SPIA skipped, QCD early or capped,
missed RMD), the year and its figures. The app words them in plain language from
that data and never parses the text (11.1).

Not reproduced from RPM: results storage slots, the Summary and AA Summary
pages, the conversion verdict text, the plan/baseline waterfall, and the Social
Security breakeven. Scenario save, clone and diff replace them.

Not planned: a Social Security claiming-age sweep or calculator. Choose the
claiming age with a dedicated tool such as Open Social Security
(opensocialsecurity.com), then enter it in the scenario.

### 9.5 Conversion sweep

Beyond RPM. A sweep runs the plan once per fill target (7.6.1) and sets each
run against a reference, to see which target does best on a chosen measure.
A sweep changes nothing in the scenario. There are two, both on the Roth
conversions tab, under step 2 (the Test targets tab is gone; its address
redirects there): a **comparison of other targets** (9.5.1), and **Test one target by
itself**, the whole-plan sweep this section describes.

- **Targets**: "no fill" (the plan with no conversions at all), and a list of
  fill targets. Default: the top of each federal bracket with a top, 10, 12, 22,
  24, 32, and 35%. Optional: the IRMAA tiers 0 to 4 (6.1; they need the Medicare
  inputs), and, when the plan has an ACA block (6.2), the ACA limits at 150,
  200, 250, 300, and 400% of the poverty guideline. When the plan's own fill is
  an `agi` target, its amount is one more row, with the plan's yearly change;
  no other AGI amount is swept.
- **Each run** is the plan with its conversions replaced: the same source IRA
  and conversion account, no entered or calculated amounts (so no floor), and
  the fill, over one age range shared by every run. Everything else is the
  plan's, including its Social Security override and base-only withdrawal
  adjustments. The baseline is projected once. The default age range follows
  the plan's own conversions: a fill's range; a calculated schedule's; for
  entered amounts the owner's ages in the first and last year with an amount;
  with none, the first plan year to the horizon. The caller may give another.
- **Measures**, each for the run and as run minus baseline, in present value
  (9.2) except the counts. The sweep is not part of RPM parity: it uses the
  9.2 conventions and the 10-year heirs' projection (9.3) whatever the
  `parity` switch says.
  1. Ending portfolio, present value.
  2. Lifetime tax including the Medicare surcharge: federal, state, and IRMAA
     (6.1), present value of the sum.
  3. Heirs' tax: 9.3's discounted sum, which stands at the plan's end,
     divided by the 9.2 factor for N years (rounded once).
  4. Net of heirs' tax: 1 minus 3.
  5. Years with a Medicare surcharge (IRMAA above 0).
  6. Years without the ACA credit: years with a benchmark premium (6.2) and a
     credit of 0 (0 without the ACA inputs). A difference from the baseline is
     the years the conversions cost.
- **Fill warnings** (9.4) per run: the count of years with a fill warning, shown
  beside the measures.
- **Best**: for a chosen measure, the run with the highest 4, or the lowest
  2, 3, 5, or 6 (the first in the list on a tie). 4 is the default choice. It
  is a ranking of the measure alone: it does not weigh one measure against
  another, and the sweep says nothing about the plan's other years. 1 is shown
  in the baseline line but cannot be chosen, and after-tax income (9.2) is not
  a measure: both count a traditional IRA dollar like a Roth dollar, ignoring
  the tax still owed on it, so they would favour converting less.
- A target the plan cannot use (an IRMAA tier without the Medicare inputs, a
  bracket a scheduled law change leaves without a top) is left out of the run;
  the other targets still run. Runs are independent: the cost is
  one projection with fill trials (7.6.1) per target.

#### 9.5.1 Comparing other targets for one target

Each target in step 2 has a **Compare other targets for target N** button;
with no target (Fill to None), the button is **Compare targets for the whole
plan**, under the Fill to select. It answers "what would changing this target
buy me, with the rest of my plan as it is?"

Each target is a collapsible section headed "Target N", as Setup's sections are.
Its summary, updated as you type, gives the level and the ages ("22% bracket ·
ages 50 to 65", "IRMAA tier 0 · age 65 to the end of the plan"), and is empty
for a target with Fill to None. A single target starts open. With several, each
starts collapsed unless it has a message to show, and Add another target or
Remove reloads the tab with the target it lands on open. Opening and closing
survives edits. The target's own Compare button is inside its section, so it
collapses with it, and **Compare again** opens the target first. The × to remove
a target and the whole-plan button stay visible when a target is collapsed.

- **Runs**: the draft plan as it stands (step 1 and every other target
  unchanged), with target N's kind and level replaced by each alternative in
  turn, over target N's own ages. With no target, each alternative is added as
  target 1 over the plan's whole span: from the converting owner's age in the
  first plan year to the end of the plan. Each run is the draft changed
  exactly as the row's button changes it (below), so a row measures the plan
  its button leaves; an account selection the plan cannot use is reported,
  never replaced by other accounts. The alternatives are 9.5's list (IRMAA and
  ACA rows when the plan has those inputs; the plan's AGI amount when target
  N is an AGI target), plus a **Without target N** row: the plan with target N
  removed (later targets move up, 7.6.2), or with no target, no row. Targets
  overlapping target N's ages still apply: where targets overlap, the lowest
  one sets the amount (7.6.2).
- **Rows the plan has no inputs for**: when the compared span includes an
  age before 65 and the plan has no ACA block, a line under the table says
  "ACA income limits aren't compared because the plan has no ACA inputs. Add
  them in Setup under Health insurance."; when the span includes 65 or later
  and the plan has no Medicare inputs, the same for the IRMAA tiers. "Setup"
  links to that section's switch (the `#f-aca` or `#f-medicare` anchor).
- **Reference**: the draft itself, shown first as "Your draft · <target
  label>" (or "Your draft · Step 1 only") with every change 0 and no
  button. An alternative identical to the draft's target is that row, not a
  second one.
- **Columns**, each the run minus the draft in 9.5's present value: Change in
  value (measure 4), Change in tax including Medicare surcharges (2), Change
  in heirs' tax (3), and Years with warnings (fill warnings, 9.4; a count,
  not a change). A caption states the discount rate and that a positive tax
  change means paying more. The row with the highest value, the draft
  included, has its value in bold with a small "highest" beside it (read
  as "highest projected value"); none on an all-way tie.
- **Use** (row buttons read just Use, Remove and Add, each with screen-reader text
  naming the row and the target) sets target N's kind and level to the row's; its ages, step 1 and the other targets are
  untouched. With no target, **Add** makes target 1 that
  alternative over the displayed span and clears targets 2 and 3 kept behind
  a None. **Remove** on the Without row removes target N. Each returns to
  the tab with the draft unsaved; nothing is saved until Save.
- **When it runs**: only on the button, with the form's pending edits
  applied first; not while a field has an error (the button points to it).
  One comparison is open at a time: opening another replaces it. Any later
  edit to the draft replaces the table with "Your plan changed since this
  comparison" and a **Compare again** button; a Use, Add or Remove sent
  from a table whose draft has since changed is refused with that same
  notice, so a result never applies to a plan it was not measured on.
- **Test one target by itself**, collapsed below step 2, is 9.5's whole-plan
  sweep with its own ages and its baseline columns. A row's button,
  **Add**, shows only when the draft has no conversions (step 1
  None and no targets): it makes the draft exactly the tested plan, the tested
  target as target 1 over the tested ages, and the server refuses it for any
  other draft. The test needs a valid current draft (it never runs on the
  last valid build), builds its plan from the selected accounts with every
  target kept behind a None left out, and like the comparison it waits for a
  pending edit, goes stale when the draft changes, and Add is refused from a
  result measured on another draft. With conversions off and a Conversion
  Roth balance, no row is marked as the current plan. Otherwise there is no button, and a line under the table reads
  "To use a target in your plan, add a target or open Compare other targets for
  one. That shows its effect alongside your other settings."

## 10. Reference data

Tax brackets, deductions, IRMAA tiers, RMD and life-expectancy tables (Uniform
Lifetime, Joint Life, Single Life), Social Security claiming factors, NIIT and Social Security thresholds, OBBBA amounts, the SALT cap, the early-withdrawal penalty's
rate and age, QCD limits, and the ACA poverty guideline and applicable-percentage table live in
versioned data files (`flywheel/data/<year>.toml`), one per tax year. Each value cites
its source URL.
Updating to a new year is a data change, not a code change.

## 11. Architecture

- `flywheel/engine/`: pure Python library. Input: a scenario (validated with dataclasses
  or Pydantic). Output: a per-year table. No I/O except reading the reference
  data in `flywheel/data/<year>.toml`; no web code.
- `flywheel/app/`: local web app. See 11.1.
- Scenarios are stored as JSON files in a user folder.
- Tests: hand-checked unit tests per rule (for example a known Pub. 915
  worksheet), plus golden tests on synthetic households.

### 11.1 Web app

Audience: an open-source successor to RPM for Bogleheads users.

- **Run**: `uv run flywheel` from a clone, or `uvx --from
  git+https://github.com/davidski/retirement-flywheel flywheel`. Not published
  to PyPI. A `[project.scripts]` entry point starts uvicorn on 127.0.0.1 by
  default (`--host`; the app has no login, so keep it private), port 8765 by
  default (`--port`), and opens the browser (`--no-browser`). It answers only
  to `127.0.0.1` and `localhost`; `FLYWHEEL_ALLOWED_HOSTS` (comma-separated)
  adds hostnames, for example behind a reverse proxy.
- **Command line**: `flywheel run [scenario|-] [--compare|--sweep|--example]`
  projects a scenario file, saved scenario name, or stdin without the web app
  and prints the results as JSON, in the web app's results download envelope.
- **Stack**: Starlette with Jinja2 templates; htmx vendored in the repo; Tailwind
  CSS built by the pinned standalone CLI (`just setup` fetches it once, `just css`
  builds), with the built CSS committed; charts are server-rendered SVG.
- **Network**: no external requests. The typeface (Atkinson Hyperlegible
  Next, SIL OFL 1.1, license in `flywheel/app/static/fonts/OFL.txt`) is bundled, with a
  system font fallback.
- **Blank and 0**: a money amount is required, and 0 means none; a blank
  amount is an error. An optional setting (an age, a year, an override) treats
  blank as its default, and its placeholder names what blank does ("end of
  plan", "for life", "inflation"), never just "none" or "default". Where blank
  and 0 differ (cost basis, bracket growth), the field's note says what each
  means. Rows added to a table are left out by leaving them blank.
- **Screens**: a scenario library (list, open, create, duplicate, rename,
  delete, import an RPM workbook (11.2), data folder shown; a new scenario
  starts blank unless the example is chosen), and per scenario a tab bar:
  **Setup** (the whole page given to inputs, grouped by spec section,
  field-level validation messages; six groups in order of use: Who and when, What you own, Money in,
  Money out, Taxes, and How results are valued. Who and when holds the plan years, the
  people, and their birth years, optional birth months, death ages, and RMD start ages. What you own
  holds the taxable account, automatic withdrawals and the withdrawal order,
  the IRA and Roth table, Inherited IRAs, Contributions, Scheduled withdrawals,
  and Returns and allocation. Money in holds the income streams and Social
  Security, always shown under plain subheadings, and Annuity (SPIA). Money out
  holds living expenses, inflation, expense steps, temporary expenses, one-off
  adjustments, cash events, Health insurance, and QCDs. How results are valued
  shows the real discount rate and calculation rounding, then Heirs' tax and RPM compatibility, which
  holds every parity option. The sections that hold rarely changed settings are collapsed
  inside their group with a one-line summary of their values. A sticky index links to the six groups (one line, wrapping on a phone); a collapsed section with a message
  opens itself. Taxes holds its federal settings,
  then State income tax as one table with a column per state (the second
  column appears once a move year is entered) and the bracket tables below it,
  then Change in tax law, which holds the Social Security tax-free year and
  opens itself when it holds values or a message. With one person, owner
  choices for person 2 read "Person 2 (out)", the spousal top-ups box is hidden
  unless checked, and an Earned income, person 2 row with a message stays
  visible. Wide tables scroll inside their section, so the page itself never
  scrolls sideways); **Roth conversions** (an editable conversion and withdrawal
  amount per year, and on each row where the ordinary taxable income and the
  conversion fall in the federal brackets, the top rate, room left in that
  bracket, AGI, and the source IRA and Roth year-end balances); **Year detail**
  (one year at a time: money in, money out, and the net to the taxable account;
  each account's start, flows, earnings, tax, and end; the taxable account's
  basis and realized gain (4.5); the tax-return lines);
  **Results** (a headline: the strip's net, in words, and when the conversions pay
  off, from the break-even year of 9.2 ("ahead from the first year", a year and the
  ages, or "Conversions don't pay off before the plan ends"). The headline credits the conversions only when they are
  all that sets the plan apart from its baseline (9.1); when Social Security or baseline-only IRA withdrawals differ too,
  it reads plan against baseline ("Against the baseline, this plan ends …", "The plan pays off from …") and names
  every difference ("It differs from the baseline in conversions and Social Security."); year table with switchable column sets; a chart picker, one row
  of plain links per labeled category with the current chart marked rather than
  linked, over one shared chart. Balances: portfolio balance with the baseline
  and, beneath, the balances plan minus baseline (no tax still owed counted),
  value of conversions (the break-even value of 9.2: after all taxes, plan minus baseline), balances by account stacked, account mix, taxable account balance. Income and spending:
  income and expenses, expenses as a share of investments. Taxes: federal and
  state tax with average and marginal rates, taxable Social Security.
  Withdrawals: withdrawal rate, RMDs with the owners' IRAs and
  inherited IRAs as separate series. Each chart has its data table. The value chart is
  one single-axis area from a zero rule, the 9.2 break-even working per year in the
  chosen dollars (negatives drawn below the rule, never clamped), with the age ruler's
  marks and a labelled "Break-even" mark at the break-even year, none for "never" or
  "not applicable");
  **Cash flow** (RPM's portfolio cash-flow diagram for the plan,
  not the baseline, for the whole plan or one year (`?year=2031`). A server-rendered
  SVG of scaled arrows: columns for the portfolio (start and end boxes), taxable,
  IRAs, and Roth IRAs; arrow thickness is proportional to the amount on one scale
  per diagram, labelled in thousands, and zero flows are left out. Earnings, Social
  Security, other income, annuity payments, cash events, expenses (living,
  temporary, premiums), taxes, QCDs, and annuity purchases enter or leave from
  outside; withdrawals, RMDs, contributions, and conversions move between
  accounts. Inherited IRAs count with the IRAs and a Conversion Roth with the Roths.
  A balance table under it, the chart's data alternative, gives each group's start,
  in, out, and end, and every column adds up exactly (whole dollars; any rounding
  goes to the column's earnings). The portfolio row counts only money crossing the
  household's edge. Anything else the taxable account gains or loses is an "Other"
  arrow, so nothing is dropped. In today's dollars a whole plan carries each balance
  from year to year at that year's prices, and an "Inflation" arrow is what that
  takes off; one year has none. Works for read-only scenarios); **Compare** (plan vs its
  baseline, or any two scenarios; its lifetime figures end with a neutral Break-even
  age row (9.2), plain text like the other rows. For two scenarios the row
  reads "A minus B", the first year from which A's value stays above B's; its ages are
  A's people's (the plan shown), and when B's birth years differ the label says "plan's ages"). Only the tab row is pinned. A summary strip
  of plan-minus-baseline figures sits above each tab's content and scrolls with
  it: the ending portfolio less heirs' tax (the ending portfolio plus the heirs' tax
  avoided, so a traditional IRA dollar is not counted as a Roth dollar), the
  break-even age (9.2; a link to its year on Results, whose year-by-year table
  tags that row "Break-even"; no link or tag for "never" or "not applicable"; never
  coloured), lifetime income tax, and heirs' tax avoided. The Roth conversions mode and the Social Security case, which are inputs,
  show in the header beside the scenario name. Under the figures the strip names
  each case's cash problems with their years, written as runs ("2031-2040,
  2045"): the taxable account negative (9.4), and out of money, a year whose
  balances together end below 0. The taxable line is left out when it starts in
  the same year as running out. Only when neither happens, a caution names the
  years the taxable account ends below its minimum (9.4). Other accounts' negative
  balances stay in the Results warnings only. Lines that match in the plan and the
  baseline merge into one; the plan's year links to its row on Results. The lines
  are plain text, not live regions, because the strip is redrawn on every edit. CSV export of the year table.
- **Social Security cases**: primary and alternate benefit sets (benefit,
  claiming age, cut and cut year per person), and a case selector: Primary,
  Alternate, or None (no Social Security at all). As in RPM, the baseline always
  uses the primary set. Setup always shows both sets and labels the one the plan uses
  ("Primary · baseline and plan", or "Primary · baseline" and "Alternate · plan"; a rule and a tint mark the plan's set too);
  two buttons copy every
  per-set input from one set to the other (nothing is saved until Save). The PIA
  and the current benefit are typed per month and kept per year (monthly × 12; the
  monthly figure is shown to the cent, and a yearly amount that is not whole cents
  a month is carried exactly beside it and used while the monthly input still
  shows that amount to the cent).
  The year-by-year conversion amounts are entered
  conversions (7.6). The Roth conversions tab owns all conversion inputs, in two
  steps: "1. Minimum to convert each year" (the mode: None, Calculated
  schedule, Amounts you enter, in that order), the converting person, the calculated schedule's fields, and
  "2. Top up to a target" (the fill of
  7.6.1). Step 2's Fill to select (Target 1) is the fill's on/off switch: None (only step 1)
  is off; Federal tax bracket, Medicare IRMAA tier, ACA income limit and AGI amount
  are the kinds, each with a control fitted to it, the ages, and for AGI a yearly
  change. Add another target (7.6.2) adds a second and a third block of the same. With a target, the conversions grid adds a Set by column (7.6.2). The tab's layout: 7.6.1. With a fill,
  entered or calculated amounts are its floor and the converted amount is shown
  read-only beside them. Setup has no conversion section; its header shows the mode. With the ACA estimate on, the bars mark where
  ACA income reaches 100% and 400% of the poverty guideline. Setup's Health
  insurance section holds the ACA estimate (6.2) under "Before 65", usable with
  the IRMAA surcharge model off, and Medicare (6.1) under "From 65"; the ACA credit and
  net premium show as their own columns in Year by year and lines in Year
  detail. The Health insurance tab also appears with the IRMAA surcharge model on or when anyone is 64 or
  under in a plan year. It then adds an "ACA eligible" column per person (Yes or
  blank, from the 6.2 flags, with or without the IRMAA surcharge model or an ACA estimate), and
  the Compare tab's lifetime figures add each person's ACA-eligible years for plan and
  baseline. The whole-plan test's checkboxes (Roth conversions tab, 9.5.1) add the IRMAA tiers (with the
  IRMAA surcharge model) and the ACA limits (with an ACA estimate). "Add" sets the
  fill fields of target 1 (on, kind, level, the swept ages) and clears targets 2 and 3 kept behind a None; step 1 is already None, so no set amounts act as a floor.
- **Editor scope**: the demo's inputs plus income streams, inherited IRAs, both
  Social Security cases, returns and allocation (4.2 to 4.4: asset-class
  returns, a mix per account, rebalancing, the glide path, and the
  taxable-earnings split), scheduled withdrawals (7.2), conversion-account
  withdrawals entered by year (7.6), QCDs (7.5), cash events (5.4), and the SPIA
  (5.3). State brackets, IRA contributions, step changes, temporary expenses
  and the itemized deduction, a second state, a scheduled federal law change
  (8 step 6: a year, the seven rates, the bracket tops of each status, and the
  two standard deductions, in a collapsible Change in tax law section under Taxes; all blank for none), each person's Social Security
  COLA, FRA, extra benefit, and current benefit, one-off expense and AGI
  adjustments, the year federal tax on Social Security ends, each person's RMD
  start age (blank: the SECURE 2.0 age), and a "Joint Life" (spouse sole beneficiary) box on each
  IRA of a couple (Joint Life, 7.3; it stores the partner's birth year), excluded
  foreign income by year (a year and amount table under Medicare, 6.1), entered ACA
  benchmark premiums (a year, person, and annual amount table under ACA, 6.2; one row
  per person and year), and the heirs' return of each account (blank: its final-year
  rate, 9.3; an account not in the plan keeps none) have fields too.
  Expense steps, temporary expenses, bracket rows, each adjustment table, the
  excluded foreign income and entered ACA benchmark tables, and cash events
  start with 4, 4, 12, 2, 2, 2, and 1 rows; **Add row** gives one more (a button that
  posts the current fields to `/s/<name>/addrow` and sends the page to the new
  row), up to 40; each row has a **Remove** button (the same post to
  `/s/<name>/removerow`) that deletes it and moves the later rows up, and a
  table at its starting rows clears the last row instead. What you own puts the
  taxable account, the IRAs and Roths, then Automatic withdrawals under their own
  headings; Minimum taxable balance shows only while automatic withdrawals are on.
  A scenario the editor cannot show exactly opens read-only: Results, Detail,
  and Compare work; Setup and Roth conversions show why it
  cannot be edited, and every edit is refused. It is never half shown.
  - Inherited IRAs: each slot has an **Include** box, ticked by default. Cleared,
    the slot keeps every input (balance included) through edits, saving and
    reopening, but is off in the plan (7.4). Its withdrawal rows and yearly
    shares are checked like an on slot's, and a QCD row that names the slot is an error
    ("Inherited IRA 1 is switched off"). The section summary counts it as off.
  - Scheduled withdrawals: a table of the two schedules per IRA and Roth and the
    one per inherited IRA (amount, yearly change, start and end age). A schedule
    is a row with any of amount, start or end age filled; the first of an
    account's two is filled before the second, because the conversion falls
    between them. A $0 schedule is kept.
  - Conversion-account withdrawals: a **Withdraw** column in the Roth
    conversions tab's per-year grid, one amount per year beside that year's
    conversion, in every mode. The column is hidden until **Show withdrawals**
    is ticked (view state only: it is not stored in the scenario and never makes
    the draft unsaved, and a grid update leaves it as it was). While any year has
    an amount, $0 included, the column shows and the box is on and locked, since
    entered money is never hidden. A note under the box explains the column
    while the box is ticked; it names the selected Into account and follows it as it changes. The conversion
    column's header reads "Converted", with the accounts in text for screen
    readers. In entered mode its amount inputs show thousands separators
    (100,000), like every dollar input; a blank stays blank. Withdrawals work in every mode (entered, calculated, none, with or without a fill;
    with none of those, the account's opening balance is what they draw on). Blank
    is no withdrawal; $0 is kept. A draw above what the account holds after the
    year's conversion is capped, and the engine's warning shows above the grid and
    in Results. Year detail shows the draw as a flow of the conversion account.
  - Warnings (9.4), one look on every screen: a line per run of consecutive
    years with the same warning about the same account, in plain language with
    the run's length, linking to its first row; a warning with no year is a line
    with no link. Each affected year has a marker beside it and a light row tint;
    the marker is a button that opens a native popover with that year's figures,
    in that year's own dollars, naming the measure and the limit or balance.
    Results lists the lines above Year by year and marks its rows (every column
    set); Year detail has a panel for the year shown; the Roth conversions tab
    shows its own kinds (fill target exceeded or limited, conversion capped,
    conversion-account withdrawal capped) above and in its grid. One macro
    renders all of them. The whole-plan test and the comparison of other targets keep their
    count of fill warnings.
  - QCDs: four stream rows (Include, IRA, start age, amount, years) and each
    person's offset carried in. Include is ticked by default. Cleared, the row
    keeps its inputs through edits, saving and reopening, but the stream is off
    in the plan (7.5). The row is checked like a ticked one, except that its
    age and limit checks do not run. The section summary counts it as off.
  - Cash events: a table inside Money out (Include, age, person, cash in, cash
    out, capital gain, label of up to 120 characters), one row to start;
    **Add row** gives more, up to 40, and a scenario is refused only past 40
    events. A row with an age, label
    or amount is an event. Include is ticked by default. Cleared, the row keeps
    its inputs through edits, saving and reopening, is checked like a ticked
    row, and is off in the plan (5.4). The section summary counts it as off.
  - SPIA: one annuity, with its fields read only while it is on; the exclusion
    ratio only for a taxable-funded one.
  - A scenario with more QCD streams or events than the rows is refused.
  - Where they show: Year detail lists the annuity payments, cash events, the
    RMDs paid as QCDs, and the annuity purchase from the taxable account in the
    money lines, and the QCDs, annuity income, and capital gains in the tax
    return. The tax return lines before AGI follow Form 1040's line order
    (tax-exempt interest 2a, interest and dividends 2b/3a/3b, IRA distributions
    and conversions 4, annuities 5, Social Security 6a/6b, capital gains 7);
    amounts never taxed in the year are not on the return. Each optional line
    shows only when it is not zero. Ordinary dividends and interest is the
    non-qualified part plus the qualified dividends, as on a 1099-DIV and
    1099-INT, with the qualified dividends shown as included in it. Money in's
    "Interest and dividends" line is unchanged; when some of those earnings are
    never taxed (4.4 undistributed), a note under Money in says how much is
    growth not taxed this year and does not count in Total in.
    Year by year's Income set gains QCD, annuity, and cash-event
    columns, and the income chart the annuity payments, when the plan has
    them.
- **Behavior**: any input change recalculates and swaps in the results
  (debounced ~300 ms); saving is explicit, so an edit never overwrites a saved
  scenario by accident.
- **Dollars**: views default to today's dollars (deflated by the living-expense
  inflation rate, as in 9.2), with a nominal toggle remembered per scenario, shown
  only on Results, Year detail, Cash flow, and Compare. The engine stays nominal. Figures that
  are present value (9.2) say so with the discount rate: the summary strip, the
  Results headline, and the sweep. The strip's heirs' tax avoided stands at the
  plan's end (9.3); in present value it is divided by the 9.2 factor for N years,
  as the sweep's measure 4 is (under parity, as the ending portfolio is, by inflation
  alone, so the strip's net is the ending portfolio plus it, and the strip's lead says
  "except the net and heirs' tax avoided, in today's dollars"), and in nominal dollars it is labelled "at plan
  end". The plan-minus-baseline panel under the balance
  chart is plain dollars in the chosen setting, not discounted, says which in its
  title, and labels its final value. Dollar inputs show thousands separators (added
  by script on blur, removed before anything is sent).
- **First run**: a notice (not financial or tax advice; data stays on this
  computer; where it is stored). Also on the library screen; the footer keeps
  only the advice disclaimer, with the build beside it: a release as its
  version (v0.7.0), any other build as `dev | <short commit>`.
  On the library screen a scenario's name is the link that opens it; Duplicate,
  Rename, and Delete (which asks first) sit in a menu at the row's end.
- **Examples**: one synthetic example scenario ships with the app.
- **Appearance**: system, light, or dark, remembered in a cookie; the dark palette
  meets the same AA contrast floor.
- **Quality floor**: semantic tables with headers, full keyboard use, visible
  focus, AA contrast, a data-table alternative for each chart, reduced motion
  respected. Desktop first (1280 px+), usable on tablets; phones view results.
- **Design**: cool chart-paper palette (paper #F6F8F7, ink #1F2B33, grid #D3DCDF,
  plan #1D6A86, baseline #767E85 dashed, unfavorable #8A3A68); Atkinson
  Hyperlegible Next with tabular figures, chosen for legibility (its slashed
  zero and distinct 1/l/I are intentional; keep them); tabs across the top, each
  given the full width; the Results tab's full-width horizon chart with an age
  ruler marking SS claiming, first RMD, and deaths, and the Roth conversions
  tab's per-year bracket bars, are the signature elements.
- **Chart rules**: no dual-axis charts; to compare two scales, stack aligned
  single-axis panels that share the year axis (the taxes chart, and the
  portfolio balance with its plan-minus-baseline panel). Area, stacked, and bar
  charts start the y-axis at 0, and negative values are drawn below a zero rule,
  never clamped; line charts need not start at 0.
- **Notes in the editor**: a note sits beside what it explains, never gathered at
  the end of a section. A note about one field, or a pair of per-person fields,
  goes directly under it (under the pair); a note about a table row goes in a
  row under that row; a note about how to fill in a table or group comes before
  it, as its introduction. Notes stay visible text, not tooltips. Each input a
  note explains lists the note's `id` in its `aria-describedby`, after its error
  element, so a screen reader announces it on focus (`hint` on `fld`, `sel`,
  `cell`, and `selcell`; one note may serve several inputs). A note names its
  field when it could be read apart from it ("RMD start age: blank uses...").
  - Editor coverage. IRA 1, IRA 2, Roth 1, and Roth 2 can each belong to either
    person; a slot whose owner is not in the plan is left out. Conversions pick a
    source IRA and a target, a Roth of the same owner or a separate Conversion
    Roth. Files saved with the old per-person names (`P1 IRA` and so on) are
    renamed when loaded. A file with the old `ss_baseline` (a baseline claiming
    override) that differs from `ss` loads as primary = baseline, alternate = plan,
    case alternate; one that already uses the alternate set is refused. A blank Social Security COLA, federal indexing rate, or state escalation follows inflation, as does one a scenario file omits (an explicit 0 means none); an omitted flat-rate base is state AGI. The automatic-withdrawal order (7.7) is a
    "Choose the withdrawal order" box under Minimum taxable balance with one select per
    possible account, in drawing order; a blank select leaves the account out.
    Scheduled withdrawals have a "Baseline adjustment" column (9.1), one optional
    amount per withdrawal of IRA 1 and IRA 2.
  - Still opens read-only, as known limits: a state's AGI adjustments (no import
    sets them), a list past 40 rows (a plan has at most 40 years and no
    import makes a longer list), and a one-person plan whose IRA names a spouse
    beneficiary (the Joint Life box needs a partner; no import sets it).

### 11.2 RPM workbook import

Reads the Setup inputs of an RPM v26/v27 workbook into a scenario (with
`openpyxl`, a required dependency), flags anything it cannot map, and keeps nothing from the
workbook but the scenario: `flywheel/app/rpm.py`, `flywheel --import WORKBOOK NAME`, or
the library's import form. It uses the v27 cell map (v26 is read with it and
flagged); the imported scenario has `parity` on, and it round-trips through the
editor unchanged. Not imported, and flagged when set: future federal rate
changes. Base-case withdrawal adjustments (E221, E222, E224) import as
`base_withdrawal_adjust` onto plan withdrawals 205, 206 and 208, taking the plan
withdrawal's growth and ages (differing F:H is flagged as changed); one with no
plan withdrawal is flagged and left out, and with automatic withdrawals on a check
flag says the baseline is already sized. Inherited IRA
scheduled withdrawals (rows 216-217) import onto their inherited IRA, with ages
kept as entered (your age; a spouse-heir's account is flagged as changed); one
whose inherited IRA is not in the plan is flagged and left out. The alternative SS block (rows 138-145, the
primary block's layout 11 rows down: PIA, FRA, start age, and first-year months in
rows 138-139; COLA E140; started E141; automatic spousal E142; additional benefits
rows 143-144; cut E145:F145) imports as the alternate benefit set whenever it
holds a benefit, and E29 `y` selects it as the case (`n` keeps Primary). First-year months map as older
scenario files do (9): the birth month is 13 − the primary block's months (the alternate block's
when only it holds that person's benefit), and the alternate block keeps its
claiming age. When a not-yet-started alternate benefit's months differ from the
primary block's, the import flags it as changed: that set's first-year payment
now follows the birth month. RPM's
claiming ages are floored to whole years, as RPM does (V20). The
engine has one spousal setting and escalates additional benefits at the set's own COLA,
so a differing E142 in a couple (E142 is followed when E29 is `y` and the set holds a benefit, E131 otherwise), or a differing E140 with an additional benefit, is flagged as
changed. QCDs (D249; streams in columns E and F, rows 250-254: source `i1`, `i2`,
`h1`, or `h2`, first age, amount, years) import as QCD streams, each with Include
set from D249; a stream with a missing source IRA is flagged and left out, a stream on
a spouse-owned IRA has its first age converted from your age to the owner's,
and a check flag notes that RPM pays QCDs with no age test, limit, or offset
(V24). Cash inheritances, asset sales, and
expenditures (Setup rows 241-244) import as one-time events at the age in row
244, sales and expenditures with their row 243 labels; a cash inheritance is the
spouse's when F48 or F49 is `s`, and so is the inherited IRA itself, its first RMD age (E48 or E49) read
against the spouse's ages. A stretch IRA whose age (row 244) is your current age imports as held from the
year before the plan; a 10-year one keeps the plan's first year (7.4). Benefits already started (E130) import as the
current benefit of each person whose start age is their first-year age, as RPM
reads them. Automatic spousal benefits (E131 `y`) import as spousal top-ups for a couple; the
engine adds the excess where RPM replaces the own benefit (V4). The second state is read from column G and the move age H283 as a
year, at least the start year. The import does not reproduce V11 (RPM reads the
first state's deduction choice for the second): the second state keeps its own.

The SPIA (Setup rows 150-152) imports when its price (E150) and purchase age (G150)
are both nonzero, as RPM leaves it off otherwise. Funding E151 `t`, `i`, or `r` maps to the taxable account,
person 1's first IRA, or person 1's first Roth; the start age is G151, the income I150, the COLA I151, the end
age G152 (blank: the horizon), and the exclusion ratio I152 (taxable-funded only; flagged and dropped
otherwise). The annuitant is person 1. RPM pays the annuity to the end of the plan whether or not person 1 is alive, so the survivor share
imports as 100%, and the import flags it as changed. A start age before the purchase
age is moved up to the purchase age (flagged as changed); a blank start age is the purchase age.
The SPIA is left out, with a "not imported" flag naming the cell, when its funding is IRA 1 and that IRA is
person 2's (E151), when person 1 dies before the purchase age (F41; RPM buys and pays anyway, the engine
buys nothing), when the end age is before the start age, and when a value is one the engine refuses:
a negative price, purchase age, or income, a COLA of -100% or lower, or an exclusion ratio outside 0 to 1. The exclusion is RPM's, under `parity` (P20).

### 11.3 Include switches

RPM lets the user turn some inputs off without clearing them. Retirement
Flywheel keeps the same ability, so a what-if needs no retyping. An item that is
switched off keeps every input in the saved scenario, takes no part in the plan
or the baseline, raises no input errors from its own rows, and the Setup section
summary says it is off. An item that refers to a switched-off item (a QCD drawn
from a switched-off inherited IRA, say) is an input error that names it. Files
saved before a switch existed load with the item on.

| RPM switch                     | RPM cell            | Retirement Flywheel                                     | Status  |
| ------------------------------ | ------------------- | ------------------------------------------------------- | ------- |
| Include each inherited IRA     | E241 / F241         | Include box per inherited IRA slot (7.4)                | Done    |
| Include each of the six events | row 241, per event  | Include box per cash event (5.4)                        | Done    |
| QCDs on or off                 | D249                | Include box per QCD stream (7.5), not one master switch | Done    |
| Include Roth conversions?      | E28 (Include_Roth)  | Roth conversions mode None (7.6)                        | Done    |
| Use alternative SS benefits?   | E29 (SS_Comparison) | Social Security case selector (11.1)                    | Done    |
| Use auto withdrawals?          | I30 (Automate)      | Automatic withdrawals box (7.7)                         | Done    |
| Include IRMAA in expenses      | E185                | IRMAA in expenses box (6.1)                             | Done    |
| Escalate federal deductions    | H267 (Esc_Fed_Ded)  | Federal indexing rate after the last data year (8.1)    | Differs |
| State taxes Social Security    | E286 / G286         | Per-state Social Security share, 0 or 100% (8.2)        | Done    |

- Per item, not per feature: RPM's QCD switch turns both streams off at once;
  here each stream has its own box, which covers the same case.
- RPM leaves a SPIA off when its price or purchase age is 0, with no switch
  (5.3). A SPIA box is a candidate on the same terms, not part of RPM parity.
- Not reproduced: RPM computes switched-off items anyway (conversion rows stay
  filled, `docs/research/conv.md` quirk 21) and counts a switched-off inherited
  IRA in the first year's balance (quirk 11). Here a switched-off item is not
  computed.
- Escalation differs on purpose: RPM's switch freezes only some federal figures
  from the first year (`docs/research/tax.md` Q-T7). Here each year with a data
  file uses its published figures, and a federal rate of 0 freezes every indexed
  figure after the last data year (8.1).

## 12. Decisions

Decided (2026-12-29):

- State tax stays generic: flat percentage or up to N brackets (8.2), no
  bundled rules for particular states.
- The one-year heirs' estimate is replaced after parity by a full projection
  under the 10-year rule (9.3). The one-year estimate stays
  behind `parity` (P17).

## 13. RPM v27 quirks and differences

References such as [loop R5] cite a report in
[docs/research/](research/README.md) (`loop`, `ss`, `tax`, `conv`, `medicare`,
`outputs`, `rebal`). R is a rule number; other IDs are that report's candidate
quirks.

Former IDs, for older reports and notes:

| Former            | Now                                                                |
| ----------------- | ------------------------------------------------------------------ |
| Q1                | V1                                                                 |
| Q2                | Withdrawn: the married 65+ addition is indexed like the single one |
| Q3                | V35                                                                |
| Q4, Q5            | The rounding rule (3.2)                                            |
| V14               | Merged into V44                                                    |
| P2, P4, P5, P7    | V47, V48, V49, V50                                                 |
| P9, P10, P12, P14 | V51, V52, V53, V54                                                 |
| P11               | Merged into D2                                                     |
| P15               | Merged into V21                                                    |
| P16               | Split: P16a stays in 13a; the rest merged into V32                 |

### 13a. Reproduced behind `parity`

RPM modeling choices, not errors (section 2). Each changes results within the
parity scope and has a test. P17 is the exception: it doesn't change results in
the parity scope, and it keeps RPM's heirs' tax figure for comparison.

- **P1. Automatic-withdrawal tax lag.** The shortfall uses the prior year's
  total tax, 0 in year 1; the taxable account can end below its minimum. RPM's
  developer note: the current year's tax is left out to avoid a circular
  calculation. [loop R5, Q1; conv Q19]
- **P3. Present value.** Flows are discounted at the discount rate alone, as if
  it were nominal, with the first year one period away. The ending portfolio is
  deflated by living-expense inflation over N years. RPM does this only for the
  plan; Flywheel deflates the derived baseline the same way, so the difference
  is always available. A second scenario on Compare is a plan too.
  [outputs R14, R15, C2; loop R36, Q12]
- **P6. Rebalancing total counts only the taxable account's flows.** The stock
  target applies to start balances plus the taxable account's flows; the other
  accounts' flows are left out (RPM zeroes them on purpose), and in `r-t` the
  taxable account's flow stock is capped by the target left. [rebal R11, R16,
  Q1]
- **P8. Tax-exempt bonds under rebalancing.** All non-stock dollars earn the
  bond return. Tax-exempt earnings are computed apart from the rebalancing, from
  the taxable account's input mix at the tax-exempt return (4.4, mode `o`), and
  removed from taxable income. RPM's setup warns that tax-exempt should be 0 in
  these modes. [rebal R6, R7, R25, Q5]
- **P13. Automatic withdrawal sized in one pass.** The withdrawal is sized once,
  from taxable earnings computed without it and without the year's IRA
  contributions in the average; the taxable account then earns on the funded
  balance as usual. The same circularity cut as P1. Without parity the engine
  iterates to a fixed point (8.3). [loop R7]
- **P16a. Automatic withdrawals stay out of the earnings averages.** The 4.1
  average ignores automatic withdrawals (every IRA and Roth), so an account
  earns the same whatever is drawn, and an automatic withdrawal can take at most
  its balance after the year's earnings (7.7: `avail + earnings`, not the T
  formula); the drained account ends at 0. The same circularity cut as P1 and
  P13. Rebalancing modes: the accounts' flows in 4.3 drop automatic withdrawals
  the same way. Not reproduced: the SPIA payment credited back to an IRA or Roth
  (V34), and the other omissions from RPM's averages (V32). [loop R5, R8, Q2,
  Q13; rebal R19, R21]
- **P17. Heirs' tax is one year.** The heirs' tax (9.3) is RPM's one-year
  estimate for the year after the plan: the taxable account's earnings at the
  taxable heirs' return, less the qualified share, times the heirs' rate; and
  the traditional and inherited IRAs as one pool, balance / the RMD divisor
  (default 14.8), times the heirs' rate; Roth and the conversion account
  untaxed. Each step is rounded (3.2). Without parity: the 10-year projection.
- **P18. No taxable-account cost basis.** Sales from the taxable account realize
  no gain; only the qualified/LTCG share and entered gains are taxed. The
  opening basis input is ignored. Without parity: 4.5.
- **P19. No early-withdrawal penalty.** RPM does not model the 10% penalty on
  traditional IRA withdrawals before 59½, so under parity it is 0 and the tax is
  as before, including draws of early conversion layers (8.4.1). Without
  parity: 8.4. The early Roth warning is still emitted.
- **P20. The SPIA exclusion never ends.** A taxable-funded SPIA excludes the
  exclusion ratio times each year's payment, rounded (3.2), with no cap at the
  price recovered. The payment includes any COLA growth, so the excluded amount
  grows with it. Without parity: a fixed dollar amount (ratio × first payment),
  stopping once the price is recovered (5.3). [medicare E4]

### 13b. Divergences

Retirement Flywheel's results differ from RPM's in these cases on purpose,
either to follow the law or first principles, or by design. Retirement Flywheel
does not reproduce RPM's results here, regardless of any requested parity. To
keep checking the engine against RPM's stored results, the golden comparison
(`tests/test_golden_m6.py`) uses test-only code (`tests/rpm_errors.py`) to
re-apply RPM's behavior for the divergences that change its test cases: V21,
V48, V53, and V54. The others do not affect those cases.

Couples and deaths:

- **V1.** From the single-filing year RPM uses the single deduction rows, which
  test only person 1's age for the 65+ addition and OBBBA deduction. If person 1
  dies first, the survivor's deductions follow the deceased's notional age. [tax
  Q-T1, Q-T2]
- **V2.** After an IRA owner's death RPM keeps the RMD on the deceased's
  notional age; one method cell drives both IRAs; the IRA 2 beneficiary row
  lacks the start-age test. [conv R19, Q8, Q9]
- **V3.** Joint Life is a manual one-age-gap table in RPM, and turning it on
  breaks the inherited stretch lookup. Retirement Flywheel applies it
  automatically. [conv R18, Q10]
- **V4.** RPM's spousal benefit replaces the own benefit instead of adding the
  excess. [ss S5]
- **V5.** RPM's spousal and survivor choices use inconsistent flags, an
  asymmetric start-year test, mixed FRAs and amounts in different years'
  dollars. [ss S6-S9]
- **V6.** RPM lets a deceased's unclaimed benefit start later with delayed
  credits, and pays the smaller benefit for its start year after a death. [ss
  S10, S11]
- **V7.** RPM picks joint or single IRMAA thresholds from the exemption count.
  Retirement Flywheel's come from the filing status of the lookback year's
  return. [medicare C2]
- **V8.** RPM's ACA flag counts a dead person, ignores single status after a
  death, and leaves out benefits made untaxed by the "tax ends" year. The flags
  here are also computed without the IRMAA surcharge model (6.2). [medicare C7, C8; ss
  S15]

Taxes:

- **V9.** RPM uses an entered itemized deduction even when smaller than the
  standard one. [tax Q-T4]
- **V10.** RPM: a blank itemized end age with state deduction "itemized" gives
  itemized plus standard. [tax Q-T5]
- **V11.** RPM reads the first state's deduction choice for the second state.
  Retirement Flywheel and the import keep each state's own, so with a move
  between states whose choices differ, state tax differs from RPM. [tax Q-T6]
- **V12.** RPM's "no escalation" switch freezes only some federal figures. [tax
  Q-T7]
- **V13.** RPM's state LTCG inclusion setting has no effect; LTCG is always in
  state AGI. [tax Q-T8]
- **V15.** RPM counts money-market interest twice in NII. [tax Q-T11]
- **V16.** RPM's NIIT state-tax allocation uses a fixed $10,000 SALT cap. [tax
  Q-T19]
- **V17.** RPM's extra-exemptions input multiplies the married standard
  deduction. Not modeled in Retirement Flywheel. [tax Q-T15]
- **V18.** RPM's average rate is 0 whenever ordinary taxable income is 0; its
  marginal rate skips a bracket whose rounded tax is 0. [tax R12, Q-T14; outputs
  C10]
- **V19.** RPM has one state bracket table for both filing statuses. Retirement
  Flywheel allows one per status; entering the same table matches RPM. [tax
  Q-T16]

Social Security and income:

- **V20.** RPM accepts claiming ages under 62 (no reduction) and floors
  fractional ages; its first-year months factor also scales the additional
  benefit. Flywheel takes the claiming age in years and months and derives the
  first-year share from the birth month (5.1). [ss S4, S12]
- **V21.** RPM never deducts traditional IRA contributions: the money comes from
  the taxable account but stays in AGI, state AGI and the tax (8 item 1), and
  creates no basis, so it is taxed again when withdrawn. Law (IRC 219): the
  contribution is either deductible or, if not, adds basis (Form 8606). In
  Retirement Flywheel, it is deducted. [conv Q6; ss S19]
- **V22.** RPM starts a contribution only if its start age equals a plan age, so
  a past start age never starts. [loop Q6; conv Q6]
- **V23.** RPM's first plan year pays a pension or other income stream even if
  its end age has passed. [ss S17]

Withdrawals, RMDs, conversions, and QCDs:

- **V24.** RPM's QCD leaves the source IRA untouched: the IRA pays its full
  distribution, the taxable account pays the gift, and AGI drops by the full QCD
  with no cap, age test or owner's age. Same result while the QCD is no more
  than the IRA's distributions. [conv R21, R22, Q14]
- **V25.** RPM's automatic-withdrawal shortfall leaves out taxable SPIA income,
  entered LTCG and Roth contributions, and adds back QCDs with the opposite sign
  in its zero test. [loop R22, Q3, Q4]
- **V26.** RPM never draws Roth 2 automatically. [loop R21]
- **V27.** RPM does not cap a year-1 scheduled withdrawal or conversion at the
  available balance. [loop Q5; conv Q3]
- **V28.** RPM grows a scheduled withdrawal from the prior capped amount, so one
  cap lowers all later years. [conv Q18]
- **V29.** RPM's calculated conversions with a blank end age convert one year
  only. [loop Q11; conv Q4]
- **V30.** RPM does not use the conversion account's opening balance, and its
  cap on entered conversion-account withdrawals adds a different cell. [conv Q1,
  Q5]
- **V31.** RPM's RMD table stops at age 109 (age 90 in year 1), a start age
  under 72 gives an error, and its skip test does not count conversions. [conv
  Q7, Q17; loop Q16]

Earnings and outputs:

- **V32.** RPM's earnings averages leave out the scheduled withdrawals of
  inherited IRAs and Roth SPIA purchases (a traditional IRA's SPIA purchase
  stays in, which is inconsistent), and SPIA income credited back to an IRA or
  Roth, in every mode. From year 2, its taxable zero-earnings test also needs
  last year's start balance to be 0, so the account can earn a negative amount.
  Here these flows count and the test is the plain one (4.1). RPM's omission of
  automatic withdrawals is P16a, which parity keeps. [loop R8, Q2, Q13; conv
  Q16; rebal R19, R21, Q10]
- **V33.** RPM shows taxes, RMDs, and the heirs' benefit as baseline minus plan
  and the rest as plan minus baseline. Retirement Flywheel uses plan minus
  baseline throughout (heirs' benefit keeps its section 9.3 sign). [outputs C4]
- **V34.** RPM credits IRA- and Roth-funded SPIA payments back to the funding
  account (the IRA ones also taxed) and pays income when the purchase was
  skipped for a low balance. Here there is no purchase and no income, with a
  warning, even under `parity`. RPM also applies the exclusion ratio to every
  payment forever, which `parity` reproduces (P20). [medicare E1, E2, E4; loop
  Q9]
- **V35.** RPM's heirs' calculation taxes the baseline's Roth conversion
  account, but that account is always 0 in RPM's baseline, so it never fires.
  Retirement Flywheel taxes no Roth balance. [outputs R20, C5]
- **V36.** RPM's entered LTCG for a sale is also added as cash; events fire
  after the person's death. [medicare E6, E7]
- **V37.** RPM does not apply a tax-exempt share in IRAs and Roths (that slice
  earns nothing), and under method `a` takes tax-exempt earnings from the class
  mix. [medicare F3, F5]
- **V38.** RPM rounds end balances to whole dollars. Retirement Flywheel does
  not (matters only for `Round_To` below $1). [loop R2]
- **V39.** RPM's base-only withdrawal adjustment can carry its own growth rate,
  and the baseline's IRA 1 availability drops year-1 contributions. [loop Q7,
  Q8]
- **V40.** RPM's rebalancing gives Roth 2 its full desired stock even when the
  target is used up. [rebal Q3]
- **V41.** In mode `o` RPM rounds each account's blended rate to 0.1%;
  Retirement Flywheel uses exact rates in every mode. [rebal Q7; medicare R29]
- **V42.** RPM silently uses class returns when method `a` is combined with
  rebalancing. Retirement Flywheel rejects that combination. [rebal R8, Q8]
- **V43.** RPM does not limit the conversion account's stock outflow to the
  stock it holds. [rebal R16, Q12]
- **V44.** RPM's "Exclude income taxes" zeroes ordinary and state tax only; LTCG
  tax and NIIT stay. Retirement Flywheel excludes every income tax (8, item 7).
  [tax R14, R24, Q-T10; loop Q10]
- **V45.** RPM's NIIT threshold test uses plain AGI. Retirement Flywheel adds
  excluded foreign income (IRC 1411(d); 8, step 5). [tax 16]
- **V46.** RPM's tax-law change option replaces only the seven ordinary rates,
  separately for married and single, each from its own year (default 2025,
  before the first plan year, so it does nothing until a later year is entered);
  the first plan year never takes the new rate. Retirement Flywheel's replaces
  rates, bracket tops, and standard deductions from one year, in every year it
  applies including the first (8, step 6). The importer flags RPM's option as
  not imported. [tax 18, Q-T18]

Medicare, inherited IRAs, rebalancing, and Social Security:

- **V47.** RPM charges IRMAA only when exactly two people are enrolled: `Tax
  Tables!F65` zeroes every year with one enrollee, so there is no surcharge for
  a single filer, for a couple with one person under 65, or for a survivor. Law
  (CMS): the thresholds apply to individual returns and to survivors. RPM's
  Readme says the intent was a two-year pause after a death. In Retirement
  Flywheel, every enrolled person pays (6.1). V7 is about which thresholds
  apply; this is about whether the surcharge is charged. [medicare R10, C1]
- **V48.** RPM counts the inheritance year as year 1 of the 10-year schedule.
  Arriving in the plan, the account skips entry 1 and empties one year early; an
  inheritance before the plan is counted the same way, and one at the current
  age opens with its balance and pays entry 1 that year (the import does not
  copy this, 7.4). Law (IRC 401(a)(9)(H); Pub. 590-B): the deadline is December
  31 of the year containing the 10th anniversary of the owner's death. In
  Retirement Flywheel, entry k applies in the k-th year after the year inherited
  and the balance arrives at year end (7.4). [conv R24, R26, Q11; rebal Q4]
- **V49.** In rebalancing, RPM's IRA 1 takes the rest of the stock target even
  above its balance, so its non-stock dollars can go negative. Here it is capped
  at its balance. Not seen in practice. [rebal R13, Q11; medicare F4]
- **V50.** RPM splits inherited IRA 2's flows in rebalancing by IRA 1's stock
  share (a different column). In Retirement Flywheel, each account uses its own.
  No effect when the two shares are equal. [rebal R17, Q2]
- **V51.** From the allocation change age, RPM's start balance for the taxable
  account's tax-exempt earnings uses the second mix but its flows still use the
  first; the separate tax-exempt calculation of P8 too. In Retirement Flywheel,
  both use the mix in force. [medicare R38, F2]
- **V52.** RPM's Social Security benefit cut applies only to benefits paid in
  the cut year (and not in plan year 1) and carries forward through the base; a
  benefit that starts later, and any additional benefit, is never cut. This is a
  first-principles inconsistency in a hypothetical scenario, not a departure
  from law. In Retirement Flywheel, every benefit is cut once (5.1). [ss R8, S1]
- **V53.** In `t-r` and `r-t`, plan year 1, RPM counts an inherited IRA that
  opens with its balance twice in the rebalancing, as that balance and as an
  equal inflow: its earnings double, and the portfolio total behind the stock
  target is too large by the balance, which shifts the residual account's
  earnings. In Retirement Flywheel, it is counted once. [rebal R6]
- **V54.** In `t-r` and `r-t`, RPM counts an inherited IRA that arrives mid-plan
  in the portfolio total behind the stock target at its arriving amount, with no
  flow, in its arrival year, and takes its stock share of the target; its
  earnings that year are then discarded. The residual account (IRA 1) holds less
  of the stock target and earns less. In Retirement Flywheel, the account stays
  outside the total until year end and earns nothing (7.4). [rebal R17, Q4]

### 13c. Known RPM v27 data differences

Not reproduced: Retirement Flywheel uses the figures in `flywheel/data/`. The
parity check loads RPM's figures instead.

- **D1.** RPM v27's single-filer brackets for its first year (2027) are the 2026
  IRS brackets (10% to $12,400, 12% to $50,400, ...); its married brackets are
  2027 figures. Its standard deduction, 65+ addition and LTCG thresholds are
  2027 figures. (The golden copy's editable tax-year cell reads 2026 and shows a
  warning; the shipped workbook reads 2027. The cell feeds only labels, checks
  and a standalone tax calculator, not the projection.)
- **D2.** RPM grants the OBBBA 65+ deduction in its first three plan years by
  position (2027-2029 for a 2027 start), not for tax years 2025-2028 (IRC
  151(d)(5)(C)), and at any MAGI: its phase-out rate input (`Tax Tables!E14`)
  ships as 0, though the formula has the phase-out. Law: reduced by 6% of MAGI
  over $75,000 single / $150,000 joint. (With a rate set, RPM would test
  Medicare MAGI, which includes tax-exempt interest, not AGI plus excluded
  foreign income.) The parity data load sets `last_year` to the first plan year
  plus 2 and `phase_out_rate` to 0. In golden M1 for 2027, AGI is 80,800 and
  RPM's deduction is 24,700; the law gives 24,352. [tax R8, Q-T3]
- **D3.** RPM's claiming factors are rounded to three decimals (86.7%, 93.3%;
  spousal similar), not exact fractions. Only FRA 66 and 67 exist. [ss R2, S3]
- **D4.** RPM's IRMAA table is the CMS 2027 table, mislabeled 2026 (`Tax
  Tables!E26`). It is applied by plan position: unindexed in plan year 1, then
  indexed by living-expense inflation from plan year 2 (medicare C4). The
  engine's `2027.toml` holds the same CMS tiers, so the two agree when the plan
  starts in 2027 and differ otherwise (other start years use their own year's
  tiers, or the last file indexed). The golden comparison shifts the table one
  year for its 2026 start. [medicare R9]
- **D5.** RPM projects every federal figure from one first-year set; Retirement
  Flywheel uses each published year's file and indexes only after the last one.
  For parity, load RPM's first-year set as the only data year. [tax R1]
- **D6.** Not a difference; listed because the indexing paths differ. RPM's MFJ
  standard deduction is 2 x the single chain, rounded to 50, as law requires
  (IRC 63(c)(2)(A); 2027: 16,600 and 33,200), and so is the engine's: past the
  last data year only the single amount is indexed (rounded to 50) and MFJ is
  twice it. The real differences are RPM's rounding of the chain (D5, 3.2) and
  its extra-exemptions input (V17).
