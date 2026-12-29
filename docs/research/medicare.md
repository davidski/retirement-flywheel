# RPM v27 behavior: Medicare/IRMAA, ACA, SPIA, one-time events, allocation and taxable-earnings split

Researcher: medicare topic. Source: RPM v27.0 workbook only (read-only). Cell references are to the sheet named in each
item; "TT" = Tax Tables, "Det" = Details, "Base" = Base. Det and Base share the same row layout, and rows are years across
columns F..AS. Where I say "Details" the same holds for Base unless noted. Nothing was recalculated: cached example values
were used only to sanity-check my reading, and the shipped example household never reaches an IRMAA tier, so IRMAA
dollar behavior is from reading the formulas, not from observed output.

The workbook rounds almost every dollar line to the nearest `Round_To` (Setup I28, shipped 100). I call this "round to $100".

---

## 1. Rules

### 1A. Medicare Part B/D premiums and IRMAA

1. **Only the IRMAA surcharge hits the plan's spending. The base Part B/D premium does not.**
   - Det row 142 adds the annual surcharge (Det row 286) to living expenses when Setup E185 = "y". It adds nothing else for Medicare.
   - The base premium rows (TT 37, 38, 63, 76) are informational. Nothing else reads them. The only readers of TT rows 91/92 are Det 287/288, which cover ACA (1C).
   - The user is assumed to carry base premiums inside the living-expense input.
   - With E185 = "n" the surcharge is still computed and shown (Results row 32, Setup E184) but is left out of expenses.
2. **Premium inputs, all on Setup:**
   - E180: Part B per person per month, shipped 202.9, labelled "2026 rate".
   - E181: Part D per person per month, shipped 0.
   - E182 and F182: the two "previous years" MAGIs, blank in the shipped file (so 0).
   - E185: include IRMAA in expenses, shipped "y".
   - **E180 only feeds the informational rows.** The surcharge ladder is built from the monthly tier premiums in the TT reference table, not from E180. The table's own base figure (TT C40) differs from E180.
   - **E181 matters in one way only.** If it is greater than 0, each tier's surcharge also includes the Part D add-on. If it is 0, only the Part B surcharge is modeled. The size of E181 is irrelevant to the surcharge.
3. **Tier table (TT rows 40-56, hard-coded reference data, not Setup inputs).**
   - There are 5 surcharge tiers above a base level.
   - Single thresholds are in col E of rows 40, 42, 44, 46, 48. Joint thresholds are rows 41, 43, 45, 47, 49.
   - Joint is exactly 2x single, except tier 5, where joint is a separate fixed figure (row 49 = 750,000 against single row 48 = 500,000, which is the law's shape).
   - Monthly tier premiums are in col C. Each tier's incremental surcharge is the difference from the previous tier (rows 52-56, col D, plus the Part D difference in col E).
   - A tier applies when MAGI is **strictly greater than** its threshold, so MAGI exactly at a threshold stays in the lower tier.
   - The surcharge is cumulative: tier 1's increment applies above the first threshold, tier 2's is added above the second, and so on.
   - The "up to" thresholds and "tier N start" thresholds line up as follows: row 40 starts tier 1, row 42 starts tier 2, row 44 starts tier 3, row 46 starts tier 4, rows 48/49 start tier 5.
4. **MAGI definition for Medicare (Det row 284).** AGI + tax-exempt interest (the tax-exempt earnings of the taxable account, Det 282) + a user-entered "excluded foreign income" (Det row 283, a user adjustment row), rounded to $100. **Non-taxable Social Security is deliberately not added.** Readme change log 2019: "Removed non-taxed SS benefits from MAGI calculation for Medicare". It is added only in the ACA MAGI (Det 285).
5. **Two-year lookback (TT row 33 for the Full case, TT row 68 for Base).**
   - The MAGI tested in plan year N is the plan's own Medicare MAGI of year N-2.
   - Year 1 uses Setup E182. Year 2 uses Setup F182. By position, E182 should be the MAGI of the year two before the first plan year, and F182 the year before the first plan year. The sheet has no per-cell label that says this, so this is my inference.
   - If those cells are blank they act as 0, so **no surcharge occurs in the first two plan years** ("first years with no history" = no surcharge unless the user types MAGIs).
   - Full uses the Full case's MAGI history. Base uses Base's history, and Base IRMAA is separate (TT rows 66-78).
6. **Who is enrolled (TT rows 29, 30, 35).**
   - A person counts as enrolled for the **whole** plan year in which they reach age 65, and every later year (age reached in the year > 64). There is no proration for a birthday month.
   - A person stops being counted the year **after** their end age, when it is entered. The death-age year itself still counts in full.
   - A person also stops after the last plan year.
   - For a single filer with no spouse age, the spouse is simply never enrolled.
7. **Which threshold column (TT row 34).**
   - If the "tax return status" value for the year is exactly 2, the joint thresholds are used. Anything else uses single thresholds.
   - That status value comes from the same row as personal exemptions (TT row 99). It is 2 for a married couple until the single-rate start year (the year after the first death, or the user override), then 1. For a single filer it is 1.
   - It is 0 after the plan horizon.
8. **Surcharge arithmetic (TT rows 57-62).**
   - For each tier, if the lookback MAGI exceeds the threshold, add that tier's incremental monthly surcharge multiplied by the number enrolled (TT row 35).
   - Sum the five tiers. Multiply by 12 for the year. Round to $100.
   - This is where one person versus two persons pays: with both spouses enrolled, the monthly figure is doubled.
9. **Indexing (TT rows 37, 40-49, 52-56).** Starting in the second plan year, every threshold and every surcharge rolls forward by the Setup living-expense inflation rate (Setup F173, the same rate as living expenses), compounding.
   - Thresholds are rounded to 0.1 each year.
   - Monthly surcharge increments are rounded to **whole dollars** each year, compounding on the rounded value.
   - The first plan year uses the table figures as typed, with no indexing from the table's own year. The table is labelled as updated for 2026 and the model's first year in the example is 2027.
10. **Spouse-check factor, the "two-year pause after death" (TT rows 65 and 78).**
    - The Details/Base IRMAA line (Det row 286) is the monthly surcharge total x 12 x this factor.
    - As built in v27, **the factor is 1 only when exactly two people are enrolled, and 0 whenever one or zero are enrolled.** A third multiplier zeroes every year with exactly one enrollee, which swallows the "death in the last two years" test in the first multiplier.
    - Consequences:
      - No surcharge is ever charged for a single filer who never had a spouse.
      - No surcharge is charged in years when only one spouse has reached 65. This matters for a couple with an age gap.
      - After a death, the surviving spouse is never charged a surcharge, in the "pause" years or later.
    - The informational total in TT row 62/63 and the ages string (TT row 64) behave differently from Det 286. Row 63 does not use the factor. Row 64 does.
    - Readme: 2019 "added two year pause if a spouse dies". 25.1: "Spouse Check factor ... fixed to not show a 1 after death year". I believe the 25.1 change over-reached. See quirk C1.
11. **No same-year circularity.** The year's surcharge depends only on year N-2, so Det row 142 does not depend on the current year's tax.
12. **Surcharge placement in expenses (Det row 142).**
    - Year 1 is living expenses + surcharge + temporary expenses.
    - Later years: take last year's base living expense (with last year's surcharge and temporary expense removed), inflate it by the living-expense inflation, apply the age-step change at the entered age if this is that year, add this year's surcharge, round to $100, then add temporary expenses.
    - So the surcharge is never inflated in itself and never compounds into the base. Readme 2020 change log confirms this was a bug fix.
13. **Output (Det 286, Setup E184/F184).** The total surcharge, a count of years with a surcharge, and the ages when it applies are shown on Setup. They are informational.

### 1B. ACA premium tax credit (pre-65): only a yes/no flag

14. **RPM v27 does not estimate a credit amount.** There are no ACA inputs on Setup.
    - Details rows 287 (you) and 288 (spouse) are 1/0 flags, "years eligible", fed from TT rows 91/92.
    - Setup E186 shows only "N years qualify". Base shows "not calculated". Nothing flows into taxes, expenses or balances.
15. **Flag test.** A person is flagged in a year if:
    - their age in the plan row is 64 or under, **and**
    - the ACA MAGI (Det row 285 = AGI + non-taxable SS + tax-exempt interest + foreign income, the same year, no lag) is strictly above 100% of the poverty guideline and strictly below 400% of it.
16. **Guideline table (TT rows 80-87).**
    - Hard-coded first-year guideline amounts for one and two people (TT E80, E81). They look like an older year's figures than the model's first year.
    - They are grown by the federal tax-factor inflation rate (Tax Tables D10, shipped 3.2%), not the living-expense rate, and applied on the plan row.
    - The 400% cap is a hard cliff. Entries for 138% and 250% exist but are not used.
17. **Which thresholds.**
    - "You" uses married (two-person) thresholds if the Setup filing status is "m", otherwise single thresholds. It does not switch to single in the survivor years.
    - "Spouse" always uses the married thresholds. It reads as not flagged when no spouse age exists, because an empty-string age compares as over 64.

### 1C. SPIA

18. **Inputs (Setup rows 150-153).**
    - E150 purchase price.
    - E151 funding account: t = taxable, i = IRA 1, r = Roth 1. No other accounts are allowed.
    - G150 your age at purchase.
    - G151 start age for payments.
    - G152 end age, blank = through the end of the plan.
    - I150 annual income.
    - I151 COLA.
    - I152 exclusion ratio. In the example, I153 shows the non-taxable part of the income.
    - A SPIA is on only if purchase price and purchase age are both nonzero.
    - Example values: 100,000, taxable, buy at 79, start at 78, income 9,000, COLA 0, exclusion 0.75. The example starts payments a year **before** the purchase age.
    - Validation on G151 asks for start >= purchase age, but nothing enforces it. N149 says to enter the income with the buy age if the purchase was in an earlier year.
19. **Purchase (Det rows 84 / 96 / 127; Base the same).**
    - In the year when **your** age equals the purchase age, the price leaves the chosen account. Only the Full and Base cases both include the SPIA.
    - The purchase happens only if the price is not more than that account's **start-of-year** balance. Otherwise the purchase is silently set to 0 (Setup B154/B155 warn about this).
    - Taxable purchase: counted with special events in Det row 85, so cash flows earn the half-year convention in that year (1D rule 31).
    - IRA purchase: counted in the IRA 1 end-of-year and earnings base but **not** as an IRA distribution (Det rows 175-176 exclude it), so it is not taxed.
    - Roth purchase: reduces the Roth 1 balance, not taxed.
    - A purchase age before the first plan year never triggers a purchase. Income can still be entered for it (see 20).
20. **Payout (Det rows 62-64).**
    - The first plan year pays the full entered income if the start age is at or below your age. It ignores end age and horizon in that column only.
    - Later years: in the start-age year, pay the entered income. After that, last year's rounded payment x (1 + COLA), rounded to $100, while last year's payment was above 0.
    - Payment stops when end age (if any) is passed, or when income is 0, or when the plan's final year for "you" is passed. That final-year test uses the plan's last age (Setup G41 = start age + years - 1), **not** the end age where you die (Setup F41/H41). So payments continue after your death, to the end of the plan, unless end age is set.
    - Income is attached to **your** age only.
    - The payout is tracked in three rows by funding account. Only the row for the chosen account is nonzero.
21. **Taxation.**
    - Taxable SPIA: income is in AGI (Det 173) less an exclusion of ratio x that year's income, rounded to $100 (Det 174). The ratio is the single input I152, applied every year with no cap or end.
    - IRA SPIA: the full income is in AGI, with no exclusion.
    - Roth SPIA: no tax. It is not in AGI (Det 173 omits it).
22. **Where the cash goes.**
    - Taxable SPIA income is cash added to the taxable account (Det row 139 and the pre-earnings net change, Det 484).
    - **IRA SPIA income and Roth SPIA income are added back into IRA 1 / Roth 1 end-of-year balances** (Det rows 263, 269, and the next year's start balances in row 9/15). They are not paid out as spendable cash and they are not in the taxable pre-earnings flows. They are, however, counted in "Total Income" (Det 71) and in the summary of income (Det 255).
    - IRA SPIA income that is taxed in AGI also stays in the IRA, so it is taxed again when withdrawn. See quirk E1.
23. **Earnings convention for the SPIA-funding account.** IRA 1's earnings base includes the purchase but not the SPIA income deposit (Det row 29). Same half-year convention as the rest.

### 1D. One-time events (Setup section 7, rows 239-247)

24. **Six cash events**, each with include (y/n, row 241), cash amount (row 242), and age (row 244):
    - inheritance 1 and 2 (cols E, F);
    - asset sale 1 and 2 (cols G, H);
    - special expenditure 1 and 2 (cols I, J).
    - Rows 243 carry text labels for the sale/expenditure columns. For inheritances, row 243 is the inherited-IRA dollar amount.
    - Row 245 holds the stretch or 10-year choice for inherited IRAs only.
25. **Timing.** An event fires in the plan year when the relevant person's age equals the event age exactly (Det rows 78-83).
    - Sales and expenditures match **your** age.
    - Inheritances match the inheritor's age: "you" or "spouse", chosen by Setup F48 (inheritance 1) and F49 (inheritance 2).
    - There is no alive-check. An event at an age reached after the person's end age but within the plan still fires.
26. **Cash inheritance, sale proceeds and expenditures** are added (or subtracted for expenditures) in one taxable-account line (Det row 85) as a nominal amount. There is no inflation, no tax and no basis on any of them.
    - Sale cash is treated as already net.
    - The Setup helper at L240-L243 only grows a today's-dollar estimate to the event age: today's amount x (1 + escalation rate)^(event age - your age). It does not feed the model.
    - A user can enter taxable capital gains for a sale on a Details **input row** (row 206, "User input LTCG"). That row adds the amount to taxable-account cash (Det 136, 139) **and** taxes it as LTCG. It is also summed with the asset sale lines in the event summary (Det 250).
27. **Inherited IRA events** (Setup E243/F243, rows 105-107 in Det) are gated by the same include switch. The amount arrives in the inherited-IRA balance at the **end** of the event year (the next year's start balance includes it), with one exception: an event in the first plan year goes into the starting balance. RMD/withdrawal details belong to another topic.
28. **Cash events inside earnings.** Event cash is part of the taxable account's pre-earnings net change (Det row 502), so an event earns half a year of return in its own year (see 1E).

### 1E. Asset allocation, returns and rebalancing

29. **Return method (Setup E76).**
    - "a": one nominal return per account (E81:E86 for taxable, IRA 1, IRA 2, Roth 1, Roth 2, Roth conversion; shipped 7%, 5.5%, 5%, 5%, 4.5%, 5%).
    - "c": each account's return comes from its asset-class mix and the four class returns (G81:G84, shipped stocks 7.5%, bonds 4.5%, tax-exempt 3%, money market/other 1.5%).
    - Class return per account = weighted sum, rounded to 3 decimals (0.1%). The money-market share is whatever is left after stocks, bonds and tax-exempt, also rounded to 3 decimals.
    - Tax-exempt share is entered only for the taxable account. For IRAs and Roths, the formula ignores a tax-exempt entry while still deducting it from the money-market remainder (quirk F3).
30. **Inherited-IRA return mapping (Det rows 23-24, 32-33).** Inherited IRA 1 earns IRA 1's return. Inherited IRA 2 earns IRA 2's return.
31. **Earnings convention in the original method (Setup E77 = "o").**
    - Each account earns (start balance + start balance adjusted for the year's flows before earnings and taxes) / 2 x rate. Details:
      - Taxable: flows are the SS, SPIA taxable income, other income, contributions, withdrawals/RMDs, auto withdrawals, special events, QCD and living expenses (Det 482-506). Taxes are left out (comment in Det says doing otherwise would be circular).
      - IRA 1: contributions, entered withdrawals, RMD, SPIA purchase and conversion (but not auto withdrawals and not IRA SPIA income).
      - IRA 2, Roth, inherited: their own flow lines.
    - Earnings are rounded to $100. If the post-flow balance is zero or negative, earnings are 0.
    - Each account's rate for the year is the account-level rate (Det rows 22-27).
32. **Allocation change (Setup E102, "your age").**
    - If it is 0 there is no change.
    - Otherwise, in the "c" method, from the year your age reaches the change age (inclusive) each account uses the second allocation table (E104:G109 giving rates J81:J86) instead of the first.
    - The change does nothing under method "a".
    - The re-allocation balances shown in J104:J109 are information only (beginning balances for the change year). They do not drive anything.
33. **Rebalancing modes (Setup E77, AA_Setting E78).**
    - "o" = original: each account keeps its own allocation, so the whole portfolio drifts (Setup warns "portfolio allocation not maintained after first year").
    - "t-r" (E78 = 1) = annual rebalancing to a portfolio stock target, putting any needed extra stock into taxable first, then Roth 1, Roth 2, Roth conversion, IRA 1, IRA 2, inherited IRA 1, inherited IRA 2. Calculated on sheet `Rebal-Details_T-R` (Full) and `Rebal-Base_T-R` (Base).
    - "r-t" (E78 = 2, any other text) = same, with Roth 1, Roth 2, Roth conversion, taxable, IRA 1, IRA 2, inherited IRA 1 and 2 as the priority. Sheets `Rebal-*_R-T`.
    - The mode picked in Setup selects which sheet supplies each account's earnings (Det rows 28-38).
34. **Rebalancing algorithm in plain words (from `Rebal-Details_*`).** For each plan year:
    1. Portfolio value = start-of-year balances of all accounts plus the taxable account's pre-earnings net flow for the year.
    2. Target stock dollars = that value x the target stock percentage (Setup E99 before the change age, E112 from the change age; both on your age). Bonds are the remainder. The target tax-exempt/money-market percentages must be 0 (Setup warnings G87, G88, G100, G113).
    3. Each account has its own preferred stock percentage (the per-account table in Setup E91:E96, or E104:E109 after the change age). Add up each account's preferred stock dollars.
    4. If the target is above that sum, the shortfall is placed in the priority order above, each account taking at most its remaining bond headroom.
    5. If the target is below the sum, accounts are filled in the same priority order until the target is used up, so later accounts in the order lose stock first.
    6. IRA 1 is the residual account, not capped at its balance (quirk F4).
    7. Each account's stock portion earns the stock return and its bond portion the bond return, both on the average of start and flow-adjusted balance, using the class returns only (the "a" method rates are ignored in this mode).
    8. Earnings are rounded to $100 and feed Det rows 28-38.
35. **AA_* sheets and AA Summary are reporting only.** `AA_Details_*` / `AA_Base_*` are fed to `AA Summary` for display; no Det/Base formula reads them. They assume zero flows in the year (net change and RMD/withdrawal columns hard-coded 0), so the percentages on the summary page do not match the allocation that the `Rebal-*` sheets actually used (quirk F6).
36. **Class returns for rebalancing do not change in time** (Rebal W/X columns use the Setup class returns every year). Only the target and per-account preferred percentages change at the change age.

### 1F. Taxable-account earnings split

37. **Gross taxable earnings (Det row 28)** come from rule 31 or the rebalancing sheet.
38. **Tax-exempt share (Det rows 421-451, 170).**
    - The taxable account is split by the Setup class mix (stocks, bonds, tax-exempt, money market).
    - The year's pre-earnings net flow is spread pro rata by the **default (year 1) mix**, then the average balance of each class earns its class return, each rounded to $100.
    - Only the tax-exempt line is used. It is subtracted from taxable earnings (Det 170) and appears in Medicare MAGI, ACA MAGI and state tax-exempt income (Det 224, scaled by the state "to include" percent, Setup E289/G289).
    - From the change age the start-of-year balance split uses the second mix, but the flow split keeps using the first (quirk F2).
39. **Non-distributed ("unrealized") share (Det row 171).** A single fraction, derived once from three Setup estimates (rows 273-277: yearly growth, tax-exempt part, "LT/ST gains distributed"), is removed from the taxable earnings before tax:
    - Setup computes distributed share = distributed amount / (growth - tax-exempt), rounded to 2 decimals; the non-distributed fraction is 1 minus that (G276).
    - If the distributed amount is 0, the fraction is 0, meaning **everything is taxed** (the input is an "off" switch).
    - The same fraction is applied every year to (taxable earnings less tax-exempt earnings), rounded to $100.
    - The reduction is never taxed later. There is no deferred-gain realization in the plan.
40. **Qualified dividends / LTCG share (Det row 205).** A second fraction, from Setup E277 / net growth (rounded to 2 decimals, F277), times (taxable earnings less tax-exempt earnings), rounded to $100, gives the year's LTCG/qualified amount (plus any user-input LTCG, Det 206). The remaining taxable earnings are ordinary interest/dividends. Ordinary taxable income subtracts the whole LTCG amount (Det 192).
41. **State tax** gets the LTCG (Det 222), tax-exempt (Det 224) amounts scaled by the Setup state percents.

---

## 2. Inputs (Setup cell, shipped example value)

| Item                                                    | Cell                   | Shipped value                                    |
| ------------------------------------------------------- | ---------------------- | ------------------------------------------------ |
| Part B premium (per person/month)                       | E180                   | 202.9 ("2026 rate")                              |
| Part D premium                                          | E181                   | 0                                                |
| MAGI two years before first plan year                   | E182                   | blank (0)                                        |
| MAGI one year before first plan year                    | F182                   | blank (0)                                        |
| Include IRMAA in expenses                               | E185                   | y                                                |
| SPIA price / account / buy age                          | E150 / E151 / G150     | 100,000 / t / 79                                 |
| SPIA start age / end age                                | G151 / G152            | 78 / blank                                       |
| SPIA income / COLA / exclusion ratio                    | I150 / I151 / I152     | 9,000 / 0 / 0.75                                 |
| Event include y/n (6 events)                            | E241:J241              | all y                                            |
| Event cash                                              | E242:J242              | 60,000; 40,000; 100,000; 400,000; 80,000; 20,000 |
| Inherited IRA amount (inheritances 1, 2)                | E243, F243             | 40,000; 60,000                                   |
| Event age                                               | E244:J244              | 77; 72; 86; 84; 74; 74                           |
| Stretch vs 10-year (inherited IRAs)                     | E245, F245             | s; t                                             |
| Inheritor (inheritance 1 / 2): y or s                   | F48 / F49              | y / s                                            |
| Return method (a/c)                                     | E76                    | c                                                |
| Rebalancing mode (o / t-r / r-t)                        | E77                    | o                                                |
| Account returns (account method)                        | E81:E86                | 7%, 5.5%, 5%, 5%, 4.5%, 5%                       |
| Class returns                                           | G81:G84                | 7.5%, 4.5%, 3%, 1.5%                             |
| Per-account class mix (stock, bond, tax-exempt)         | E91:G96                | e.g. taxable 45% / 0 / 50%                       |
| Portfolio target mix, before change                     | E99:G99                | 60% / 30% / 10%                                  |
| Allocation change age (your age)                        | E102                   | 80                                               |
| Per-account mix after change                            | E104:G109              | taxable 25% / 0 / 70% ...                        |
| Portfolio target mix after change                       | E112:G112              | 30% / 45% / 20%                                  |
| Taxable growth, tax-exempt part, distributed, LTCG part | E273, E274, E276, E277 | 10,000; 2,000; 2,000; 1,000                      |
| Round results to                                        | I28                    | 100                                              |
| Living-expense inflation (also indexes IRMAA)           | F173                   | 2%                                               |

Reference data that is **not** a Setup input: IRMAA thresholds and monthly tier premiums (TT C40:E51), ACA poverty guideline figures (TT E80:E81). Tax Tables D10 (3.2%) indexes the ACA guideline.

---

## 3. Order of operations within a plan year

1. Ages for you and spouse are set (Det row 4/5). Enrollment count (TT 29/30/35) and tier column (TT 34) are set for the year.
2. IRMAA: lookback MAGI is picked from the year-before-last (user inputs in years 1 and 2), tier increments are summed per enrollee, x 12, x spouse-check factor, rounded to $100. It goes into living expenses (Det 142) when E185 = "y".
3. Events and the SPIA purchase for the year are fixed from ages (Det 78-84, 96, 127). The SPIA payout row is computed.
4. Taxable pre-earnings net change (Det 504) = SS + taxable SPIA income + other income + IRA/Roth flows + events + QCD - living expenses (incl. IRMAA). Taxes are not in it.
5. Earnings per account = rate x average of start and start-plus-flows; rounded to $100 (or from the rebalancing sheet).
6. Taxable-account split: tax-exempt part is subtracted, the undistributed fraction is removed, an LTCG share is carved out (Det 169-171, 205).
7. AGI, MAGI (Medicare, ACA) are built; taxes are computed; taxes are deducted from the taxable account.
8. End-of-year balances; IRA/Roth SPIA income is added to those accounts here (Det 263/269); next year's start balances equal these.
9. MAGI for this year is stored; it becomes the lookback for the plan year two ahead.

Timing summary: balances at start of year; cash flows and events earn for half the year; taxes earn nothing in their own year; the SPIA price is judged against the start-of-year balance.

---

## 4. Candidate quirks (RPM vs law / first principles)

Prefixes: C = Medicare/ACA, E = SPIA/events, F = allocation/earnings.

- **C1. IRMAA is zero unless exactly two people are enrolled.** Single filers, a spouse not yet 65, and every year after a death get no surcharge at all, though the law keeps charging a survivor (at single-filer thresholds, with a lookback that may still be joint income, which is what the 2019 "pause" was for). SPEC section 6 says the tier is "held for two years" after a death. RPM v27 instead charges nothing. Needs a decision on parity vs correct.
- **C2. Tier selector reads the exemptions count.** The joint/single test uses the personal-exemption figure (TT row 99). If the user adds extra exemptions (Setup AC262:AC264, shipped 0), a couple tests as 3 and falls to single thresholds; a single filer with one extra would use joint thresholds.
- **C3. Base premium is not modeled and Part B input is mostly decorative.** The user's living expenses must already include Part B/D. Setup E180 does not feed the surcharge. The table's base Part B figure differs from E180.
- **C4. IRMAA indexing uses the living-expense inflation rate** and rounds each year on the rounded prior value (thresholds to 0.1, surcharges to whole dollars); the real thresholds follow CPI-U with their own rounding. Not copied for parity.
- **C5. Whole-year enrollment in the year of the 65th birthday** (no proration). Law starts Medicare the month of the birthday. Same age-reached convention as the spec, so consistent with section 3 of SPEC.
- **C6. ACA is a flag, not a credit.** SPEC section 6 lists "ACA premium tax credit for pre-Medicare years (optional)". RPM only counts qualifying years. Deciding whether Retirement Flywheel should estimate a dollar credit is a scope question, not parity.
- **C7. ACA flag counts the dead.** "You" row 91 relies on TT row 29, which reads 0 after your end age, so the age test passes (0 is not over 64). In the shipped example the flag turns on again in years after "you" die (2051, 2055, 2056) just from MAGI being in band. Not law-correct.
- **C8. ACA thresholds ignore the survivor's single status** ("you" follows the Setup input; "spouse" always married). The guideline figures are older than the model's first year and are grown by the tax-factor rate.
- **E1. IRA-funded SPIA income is taxed and also stays in the IRA.** It is in AGI, and it is added to the IRA 1 balance, from which later withdrawals/RMDs are taxed again. Roth-funded income is added back to the Roth and so is not spendable either. Real-world: payments are distributions you can spend. Probably a simplification; flag.
- **E2. Purchase skipped, income still paid.** If the price exceeds the start-of-year balance, the purchase becomes 0 (Setup warns) but the income stream still pays. Same when the purchase age is before the plan starts (intended by the N149 note, but identical code path).
- **E3. Income runs to the plan's last year, not to your death.** The stop test uses the plan's final age (Setup G41), not the end age at death (Setup H41/F41). Effectively a 100% survivor annuity unless end age is entered. First plan year ignores end age.
- **E4. Exclusion ratio never expires.** It is a user-entered percent applied to every year's income including COLA increases. Law fixes the excluded dollar amount and stops it once the cost basis (price) is recovered, after which payments are fully taxable. The shipped example excludes 95,200 of 100,000 price over its life, so the cap is not hit there. Exclusion applies only to taxable-funded SPIA.
- **E5. Rounding drift.** Each year's income is last year's rounded value x (1 + COLA), rounded to $100 again.
- **E6. Asset sale has no basis or gain.** Tax on gains happens only if the user types LTCG on a Details input row, and that same row **also adds the amount as cash**, which can double count the proceeds already entered as the sale amount. Needs confirmation of what the author intends for the entered cash (net vs gross).
- **E7. Events fire without an alive-check** (after a person's end age within the horizon).
- **F1. Unrealized growth is never taxed**, and the taxable fraction is frozen from the year-1 Setup estimates. Entering 0 for "distributed" turns the adjustment off (100% taxed) rather than meaning 0% distributed.
- **F2. Taxable-account class split uses the first-year mix for flows** even after the allocation change age, while start balances switch to the second mix. Affects only the tax-exempt earnings figure.
- **F3. Class return ignores tax-exempt %, but the money-market remainder subtracts it** for IRA and Roth rows. Entering a tax-exempt % there silently earns 0 on that slice.
- **F4. Under rebalancing, IRA 1 stock dollars are a residual with no cap at its balance**, so bond dollars can go negative if the target is high. The Rebal sheets take stocks in a fixed account order.
- **F5. Tax-exempt earnings use the class table even with the account-return method ("a").** The taxable earnings come from the single account rate, but the tax-exempt part is computed from the class mix and class return, so the two can be inconsistent (the sheet reports the gap in Det row 452).
- **F6. `AA Summary` page reports a zero-flow approximation** of the allocation. Example: the summary shows 58.1% stock in taxable in year 1, the Rebal calculation actually used 56.4% (112,875 / 200,000). Display only.
- **F7. Rebalancing ignores the "a" account returns and the Use_Class switch;** it always uses the class returns.

---

## 5. Open questions

1. Exactly what the 25.1 "spouse check" fix was meant to achieve. Is the permanent zero for one enrollee (single filer, survivor) intentional? Needs the author or the Bogleheads thread. For Retirement Flywheel: reproduce C1 behind a `parity` switch, or implement the law (survivor charged, single thresholds, lookback joint MAGI)?
2. Meaning of Setup E182 vs F182 (which is the older year)? I inferred E182 = year N-2 for plan year 1 and F182 = N-1 for plan year 2 by position.
3. Is the Part D add-on meant to be switched by E181 > 0 only? I read it that way.
4. Does a user enter asset-sale cash net or gross, and should Details row 206 LTCG be additional cash? (E6)
5. Should Retirement Flywheel estimate a dollar ACA credit (new feature) or keep RPM's eligibility-year count?
6. Rebalancing flows: confirm the stock-fill order I read from the `Rebal-*_T-R` and `_R-T` sheets with a worked example. I read formulas for year 1 only; I did not trace multi-year paths or the Base copies line by line (they share the structure).
7. AA_* sheets: I treated them as report-only because no Det/Base/Rebal formula reads them. Confirm no macro (VBA) uses them.
8. VBA macros in the .xlsm were not inspected (only cell formulas), so macro-driven copy/clear behavior (default allocations, example loaders) is unknown.
9. Whether the Setup input of the **model's end age (F41/H41)** should end the SPIA payout in Retirement Flywheel (E3).
