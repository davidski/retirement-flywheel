# RPM v27 — multi-year loop, circularity, withdrawals, expenses, end of plan

Source: `Retiree Portfolio Model v27.0.xlsm` (read-only). Sheets read: Details (plan), Base (baseline), Setup, Results, Tax Tables (only where referenced), Rebal-* (only to see how they plug in). All row/cell references are to **Details** unless I say "Base". Columns F..AS are plan years 1..40 (F = first year). Row 4 = "Your" age, row 5 = Spouse age (blank string when single), row 7 = calendar year. Values quoted ("year 1 earnings is 9,400") come from the cached example household in the workbook, not from my own run.

## Rules

### A. Calendar, flags and rounding

1. Year 1 is `First_Year` (Setup E39); `Total_Years` (E40) is 1-40. Row 278 is a 1/0 "year is in the forecast" flag (year − first year ≤ Total_Years − 1). Start balances, contributions, expenses and several other rows are multiplied by this flag. Every column after the last plan year therefore starts at zero. Nothing is liquidated at the end (see rule 35).
2. Almost every dollar line is rounded to `Round_To` (Setup I28, example/recommended 100) with "round half up to a multiple". This covers each year's start balance, earnings, withdrawals, RMDs, expenses and each tax bracket. A few rows round to whole dollars (rows 262-273 end balances, row 19). The next year's start balance (row 8-18) is re-rounded to `Round_To`, so rounding is cumulative and path-dependent. A $1 rounding option is allowed. Tax-bracket rounding is capped at $100 (Setup H28 note).
3. Everything is annual, nominal, "Your"-age driven. Age ranges for contributions, withdrawals, conversions, temporary expenses and events are all in **Your** age. Only the inheritance event and RMD ownership can use Spouse age.

### B. Year flow: one acyclic pass

4. For each year the model works from this year's start balances (row 8 taxable, 9-10 IRAs, 12-13 inherited IRAs, 15-16 Roths, 18 conversion Roth). Year t+1's start equals year t's end balance (rows 262-272), rounded.
5. **There is no iteration and no circular reference.** The workbook has no iterative calc enabled, and the sheet has an explicit developer note (rows 482-489 col C) saying the taxable earnings calc leaves out current-year tax to avoid circularity and that current-year earnings are "slightly overstated". The circle is cut in three places:
   - (a) Taxable earnings (row 28) are computed from the pre-tax balance path (row 504). Current-year taxes never feed current-year earnings.
   - (b) IRA and Roth earnings (rows 29-38) leave out the current year's *automatic* withdrawals (and Roth earnings also leave out SPIA purchase/income and conversion-IRA earnings).
   - (c) Automatic withdrawals (rows 95, 103, 116, 117, 126, 135) size the deficit using the **prior year's** total income tax (row 334 = minus last year's row 145). Year 1 uses zero tax.
6. **Taxes are paid in the same year** they are computed. Year t's federal + state tax (row 145 = rows 214 + 241) is computed on year t's income and subtracted from the taxable account in year t (row 148). It earns nothing on the cash that pays it, because earnings ignore taxes. It is not deferred to the next year. Only the auto-withdrawal estimate lags a year.
7. Order within a year (what feeds what):
   1. Start balances.
   2. Scheduled flows by account. These are IRA/Roth contributions, manual IRA and Roth withdrawals (capped by "available" balance, see rules 15-19), RMDs, Roth conversions, inherited-IRA RMD/withdrawals, SPIA purchase/income, QCD, and events (inheritance cash, asset sale, special expenditure).
   3. Income and expenses: SS, pensions/other income, expenses (rows 141-144).
   4. Earnings on each account (rows 28-38), from start balance and "end before earnings".
   5. Automatic withdrawals (if on). This uses rows 319-335 and the prior-year tax.
   6. AGI, deductions and taxes (rows 150-241, 280-305, Tax Tables).
   7. End balances: taxable end = start + net funds (row 148); other accounts roll forward by their own rows (262-272).
   Row 273 is the total. A check cell (D273) flags an error if start total + net yearly change ≠ end total.

### C. Earnings convention (all accounts)

8. Earnings = rate × average of (start balance) and (start + that year's flows before earnings and tax), rounded. This matches SPEC §4 for the taxable account. Flows enter the average at full weight, i.e. half-year earnings.
   - **Taxable** (row 28; detail rows 479-513): flows included are SS, taxable SPIA income, other income (pensions/wages), IRA/Roth contributions (negative), manual and auto IRA withdrawals, RMDs (both IRAs and inherited), inherited-IRA withdrawals and auto, Roth withdrawals (existing, conversion, and both autos), special events/annuity purchase/QCD, and living expenses. Excluded: federal/state tax (rule 6) and user-input LTCG (row 136, which is added to cash but not to the earnings average).
   - **IRA 1** (row 29): start, plus contributions, manual withdrawals, RMD, SPIA purchase, minus conversions. Excluded: auto withdrawals and the SPIA income that is credited back to the IRA.
   - **IRA 2** (row 30): start, plus contributions, withdrawals, RMD. Excluded: auto.
   - **Inherited IRA 1/2** (rows 32-33): start plus that year's RMD only. Manual inherited withdrawals and auto are not in the average. They use IRA 1/IRA 2's rates (row 23-24).
   - **Roth 1** (row 35): start, plus contributions, withdrawals. **Roth 2** (row 36): start plus withdrawals. Conversion-Roth (row 38): start, plus conversions, plus conversion-account withdrawals. Auto withdrawals are excluded everywhere.
9. A "no earnings" guard zeroes earnings when the account's end-before-earnings balance is ≤ 0. In year 1 this test is the same for all accounts. From year 2 on, the taxable test only zeroes earnings when *last year's* start balance was also exactly 0 (see Quirk 2).
10. Rates (rows 22-27): the rate is the "beginning" rate until `Change_Age` (Setup E102), then the "change" rate, when the asset-class method (`Use_Class`="c", Setup E76) is used. With the account method ("a") the change rate is not used. Class rates are a weighted average of class return × allocation, rounded to 3 decimals (Setup I91..I96, I104..I109). With no change age the change rate equals the beginning rate (Setup J81 formula).
11. When `AA_Setting` (Setup E78) is 1 or 2 (rebalancing methods t-r / r-t), the earnings in rows 28-38 come from a lookup into `Rebal-Details_*` / `Rebal-Base_*` sheets instead of the average formula. Those sheets read this sheet's "net change before earnings + taxes" lines. **I did not trace these sheets**; see Open questions.

### D. Contributions, withdrawals, conversions

12. **Contributions** (IRA 1 row 87, IRA 2 row 98, Roth 1 row 120; Setup E199:H201). Amount `Add` in the start-age year, then each later year = prior year amount × (1 + yearly change), re-rounded each year, until end age (blank end age = to the plan end). They are paid from the taxable account (rows 74-77). There are no Roth 2 contributions. Contributions start only if the start age *equals* an age in the plan (see Quirk 6).
13. **Manual IRA withdrawals**: IRA 1 has two schedules (#1 row 88, #2 row 89), IRA 2 has one (row 99). Each pays the schedule amount × growth^(years since the first year paid), capped at what is "available". The year-1 amount is not capped (see Quirk 5). They are income (taxable) and are deposited into the taxable account. **They do not count toward the RMD**: RMD is taken in addition (Setup D203 comment; Details rows 94/102 are separate).
14. **Roth withdrawals**: Roth 1 has two schedules (rows 121-122), Roth 2 one (row 124). They are capped at available balance, never taxed, and go to taxable. Escalation works as in rule 13. A blank end age means no end.
15. **Availability caps** (detail schedule rows 338-364 and 385-415). Order inside IRA 1: start balance + contributions − RMD − SPIA purchase → manual withdrawal #1 → Roth conversion → manual withdrawal #2 → earnings and SPIA income (visible only to automatic withdrawals). So manual withdrawals and conversions cannot spend current-year earnings, while auto withdrawals can. Withdrawal #1 is capped by the balance remaining after RMD; conversion after #1; #2 after the conversion. End ages for IRA withdrawals are enforced through the availability cell (zero outside the age range).
16. **Roth conversions** come only from IRA 1 (Setup N66 and row 263 treat the conversion as an IRA 1 outflow). They count in AGI that year (row 180) and land in the conversion-Roth account (row 18/272), which earns its own rate (row 27). Two methods:
    - "Calculated" (Setup E329 = c): start amount in start year, then prior × (1+escalation), capped at availability, through the end age.
    - "Entered" (e): per-year amounts in Setup C344:C383 (withdrawals from the conversion Roth in D344:D383), capped at availability.
    Setup E28 `Include_Roth` must be "y", otherwise Details = Base on this item.
17. **Conversion-Roth withdrawals** (rows 129/131/134) are tax-free and go to taxable.
18. **Cash buffer**: RPM has *no cash-buffer account*. The taxable account plays that role, and `Taxable_Min` (Setup I29, example 10,000) is only used by the automatic-withdrawal feature (rule 21).
19. The first-year withdrawal row for IRA 1 requires a positive start balance for IRA 1 (row 88/89/99 first column test `tIRA_Begin>0` / `tIRA_Begin2>0`).

### E. Automatic withdrawals and minimum taxable balance

20. Off by default (`Automate`, Setup I30 = "n"). When "y", rows 95, 103, 116, 117, 126, 135 pull from retirement accounts to refill the taxable account.
21. **Trigger and amount**: deficit = `Taxable_Min` − (start taxable balance + "taxable changes excluding automatic", row 335). If the deficit is positive, withdraw that amount in this order, each account drained to zero before the next: IRA 1 → IRA 2 → Inherited IRA 1 → Inherited IRA 2 → Roth 1 → conversion Roth. (The Setup comment lists "Traditional IRAs, Inherited IRAs, Roth IRA 1, Roth Conversion IRA (Full case only)".) **Roth 2 is never auto-withdrawn.** Each account is limited by its own "available for automatic" amount (rows 351, 362, 377-378, 394, 413), which includes this year's earnings.
22. Row 335 is a *hand-built subset* of the real taxable-account change: earnings excl. auto, SS, other income, events+QCD, IRA 1/IRA 2 contributions, IRA withdrawals/RMDs, inherited RMD/withdrawals, Roth withdrawals, conversion withdrawals, living expenses, and **minus last year's total tax** (row 334). See Quirks 3-4 for what it leaves out.
23. Because the tax used is last year's, and because auto withdrawals themselves create income tax, the taxable balance will not land exactly on `Taxable_Min`. The Setup comment (H29/H30) says so, advises $10k or more, and warns that negative taxable balances are more likely otherwise. Setting the minimum blank defaults to 0.
24. Auto withdrawals are taxable income (IRA rows added to AGI row 175/177) except Roth ones. They are included in the taxable earnings average (row 504) but not in the retirement accounts' earnings (rule 5b).

### F. Expenses

25. Year-1 expenses = `Living_Expenses` (Setup E173, "first year, excluding income taxes") + IRMAA estimate (if `IRMAA_Incl` = "y", Setup E185) + temporary expenses. **Year 1 is not inflated.**
26. Year t ≥ 2: (prior year's living expense, with the prior year's temporary expense and prior year's IRMAA removed) × (1 + `Inflation`, Setup F173); then × (1 + `Expense_Change`, Setup H173) **only in the single year where Your age = `Expense_Chg_Year`** (Setup G173; it is an age, not a year, despite the name); then add the year's own IRMAA; round to `Round_To`; then add the year's temporary expense. Because each year builds on the prior year, the step change is permanent, and it is a one-time ×(1+x) at that age.
27. **Temporary expenses** (Setup E177:G177): a flat amount per year for ages start..end inclusive, **not inflated and not subject to the step change**, added after rounding (row 141).
28. **User expense adjustment** (Details row 143, free-entry cells): added to that year only. It is not carried forward or inflated, because the next year builds from row 142 not row 144. Base reads Details row 143.
29. Taxes are a separate line (row 145) and are not in "living expenses". `Exclude_Taxes` (Setup E32 = "y") zeroes the ordinary-bracket and state taxes, but see Quirk 10.
30. Expenses go to zero after the last plan year (flag).
31. IRMAA uses MAGI from two years earlier (row 286, Tax Tables rows 62/65; Base rows 75/78). If `IRMAA_Incl` is "n" the estimate is reported but not charged to the plan.

### G. Income into the loop

32. SS, pensions, other income, SPIA income (taxable account) go to the taxable account in the year received (rows 61, 62, 70). SPIA income from IRA 1 or Roth 1 is *credited back to that IRA/Roth*, not paid out as cash (rows 63, 64, row 263/269 include them); it is still taxed in AGI for IRA SPIA (row 173) and not for Roth.
33. **RMDs** (rows 92-102): RMD for year t = start-of-year balance (row 9/10) ÷ distribution period from the Tax Tables uniform lifetime table (default) for the owner's age that year, starting at `IRA_RMD_Age` (Setup E46/E47, example 73). The full RMD is deposited in the taxable account in the same year. After the owner's end age the surviving spouse is the beneficiary and uses her/his age (rows 563/564, default table or single-life "alternative"; method in Setup G46/G47). Year 1 has no beneficiary term. RMD is skipped from year 2 if last year's start + withdrawals + RMD was ≤ 0. A QCD reduces the *taxable* RMD income (row 179) and is paid out of the taxable account (row 137 is negative cash).
34. Inheritance (IRA) arrives at the **end** of the year of the inheritance age and starts earning/RMD in the next year, except when the inheritance age is the first plan year (then it is a start balance, rows 12-13 and 105-106). Cash inheritance, asset sale, special expenditure and SPIA purchase from taxable hit row 85 and are half-year-weighted in taxable earnings.

### H. End of plan and present value

35. The last plan year's end balance is the plan's ending balance (`E8:E19` = INDEX into the row at `Total_Years`). No liquidation tax, no step-up, no sale of the taxable account. Heirs' effect is calculated on the Results sheet (`Heir_benefit` = Results L199). That is outside my topic and I did not trace it.
36. **Present value, two different mechanisms**:
    - (i) Setup G64:G71 "Current Dollars" = ending balance ÷ (1 + **expense Inflation**, Setup F173)^`Total_Years`. It does *not* use the PV discount rate.
    - (ii) Results D-column "DCF" cells (taxes D26, net income after tax D29, SS D115/D116/D130/D131/D126/D153, etc.) = Excel NPV of the yearly row at `Discount_Rate` (Setup I31, example 3%, described as a *real* rate): the first plan year's flow is discounted one full period (end-of-year convention), and trailing years past the plan are presumably zeros (I did not check every Results row for post-plan zeros).
    - The discount rate is "only used for analysis, not in any model calculations" (Setup H31 comment).
37. Stop condition: if any account's year-end balance is negative the model flags it (row 20, C11/C14/C17/C19 "Negative Balance!", count in `Negative_Full` = Details AT20, Setup H72 monitor). It does not stop, floor, or borrow; the taxable account just goes negative. A negative taxable balance does not accrue overdraft interest in year 1 but may from year 2 (Quirk 2).

### I. Base vs Details

38. Base (sheet `Base`) is a second full copy of the same engine with the same row layout (rows 1-636 map one-to-one; I compared columns F and G row-by-row). It runs the plan with **no Roth conversions**, **default (non-alternative) SS**, and the **base-case IRA-withdrawal adjustments**. Differences found in formulas:
    - Rows 18, 38, 128-135, 345-346, 409-418 (conversion Roth) are empty in Base. IRA 1 availability in Base has no conversion step.
    - SS rows 44-48, 55-59 (alternative claiming) are empty; Base rows 49/60 always use the default benefit.
    - IRA 1 and IRA 2 manual withdrawals (rows 88, 89, 99) in Base use the "optional base case withdrawals" (Setup rows 221-224): base amount = compare amount + base adjustment, own start/end/escalation cells (G/H/F 221-224). Details uses rows 205-206, 208 only. Intent (Setup D219): reduce withdrawals that Details needs only to pay conversion tax. Default adjustments are 0.
    - Base reads contributions (87, 98), user expense adjustment (143), user income (181), LTCG (206), state income (225), excluded foreign income (283), NIIT adjustment (301) straight from Details, so user entries on Details apply to both.
    - IRMAA row 286 uses a separate Tax Tables block (rows 75/78) because Base has its own MAGI.
    - The taxable earnings, tax, auto-withdrawal logic and rounding are otherwise identical, and Base uses its own prior-year tax for the auto lag (Base G334).
    - Rebalancing earnings in Base are read from `Rebal-Base_*` rather than `Rebal-Details_*`.
39. "Base" is therefore **not** "everything off". It still has expenses, taxes, RMDs, manual withdrawals, SPIA, events and QCDs. Base is "no conversions + default SS + base withdrawal adjustments". (Setup E21 "Portfolios difference" = quick-start check vs Base should be 0 when both options are "n".)
40. Setup flags: `Include_Roth` (E28) and `Use alternative SS` (E29) both "n" make Details = Base.

## Inputs (Setup cells; example values are the workbook's sample, not defaults unless stated)

| Input                                                                       | Setup cell                                  | Example / default                                                |
| --------------------------------------------------------------------------- | ------------------------------------------- | ---------------------------------------------------------------- |
| First year / years to forecast                                              | E39 / E40                                   | 2027 / 30 (1-40)                                                 |
| Your age / Spouse age (blank = single)                                      | E41 / E42                                   | 62 / 61                                                          |
| Model end ages (death)                                                      | F41:H42                                     | Your 85-91, Spouse 90                                            |
| Round results to nearest                                                    | I28                                         | 100 (recommended)                                                |
| Min. taxable balance (auto withdrawals)                                     | I29                                         | 10,000 (recommended; blank → 0)                                  |
| Use auto withdrawals?                                                       | I30                                         | "n" (stated default)                                             |
| PV discount rate                                                            | I31                                         | 3% (real)                                                        |
| Exclude income taxes?                                                       | E32                                         | "n"                                                              |
| Include Roth conversions / alt SS                                           | E28 / E29                                   | "n" / "n"                                                        |
| Beginning balances: taxable, IRA 1/2, Roth 1/2, conversion                  | E64:E69                                     | 200k / 500k / 200k / 75k / 25k / 0                               |
| Return method (a = account, c = class)                                      | E76                                         | c                                                                |
| Allocation maintenance (o, t-r, r-t) / summary selector                     | E77 / E78 (0,1,2)                           | o / 0                                                            |
| Account returns / class rates / allocations / change age + new allocation   | E81:E86, G81:G84, E91:H96, E102 + E104:H109 | see sheet; change at age 80                                      |
| Living expenses, inflation, step age, step %                                | E173, F173, G173, H173                      | 70,000, 2%, age 80, +20%                                         |
| Temporary expense: amount, start age, end age                               | E177, F177, G177                            | 5,000, 62-66                                                     |
| IRMAA: include in expenses                                                  | E185                                        | "y"                                                              |
| IRA contributions: amount, yearly change, start, end (IRA 1, IRA 2, Roth 1) | E199:H201                                   | IRA 2: 6,500 age 62-70; Roth 1: 1,000, +10%/yr, 62-65            |
| IRA 1 withdrawals #1, #2                                                    | E205:H206                                   | 40,000 +3%/yr 62-69; 10,000 −10%/yr 70-75                        |
| IRA 2 withdrawal                                                            | E208:H208                                   | none                                                             |
| Base-case adjustments, IRA 1 (#1, #2), IRA 2                                | E221:H222, E224:H224                        | 0                                                                |
| Existing Roth withdrawals: Roth 1 (two), Roth 2                             | E211:H213                                   | Roth 1 30,000 at 80 and 10,000 at 80; Roth 2 5,000 +10%/yr 70-75 |
| Inherited IRA withdrawals (IRA 1, IRA 2)                                    | E216:H217                                   | 4,000 at 77-79; 1,000 +10% at 78-80                              |
| RMD start age and owner, IRA 1 / IRA 2                                      | E46:F47 (method G46:G47)                    | 73 / 73                                                          |
| RMD table (default / optional)                                              | Tax Tables C314                             | d                                                                |
| Roth conversion method, start amount, escalation, start/end age             | E329, E332:E335                             | e; 15,000, 9.5%, 62-70                                           |
| Roth withdrawals (calculated method)                                        | F332:F335                                   | 10,000, +50%, 75-76                                              |
| Entered conversions / withdrawals by year                                   | C344:D383                                   | sample amounts                                                   |
| Events: inheritance, asset sale, expenditure, SPIA                          | E241:I245, E150:I152                        | inheritor, ages, amounts per sheet                               |
| Details-only free-entry rows (not on Setup)                                 | Details rows 143, 181, 206, 225, 283, 301   | blank                                                            |

## Order of operations (one year, cell rows)

1. Start balances: row 8 (taxable), 9-10 (IRAs), 12-13 (inherited IRAs), 15-16 (Roths), 18 (conversion Roth). Row 19 total.
2. Rates for the year (rows 22-27).
3. Contributions (87, 98, 120).
4. RMDs (92-102, 110-112) and QCD (137).
5. Manual withdrawals #1, conversion, #2 (88, 133, 89, 99) in the availability schedule (rows 338-353, 356-364).
6. Roth manual withdrawals (121-125) and conversion-Roth withdrawals (134).
7. Income rows: SS (61), SPIA (62-65), other income (66-70). Events (78-85). LTCG user input (136).
8. Expenses (141-144).
9. Taxable "end before earnings" = start + rows 483-503 (row 504/506). Taxable earnings (row 28).
10. IRA/Roth earnings (29-38). Inherited earnings (32-33).
11. Taxable changes excluding automatic (rows 319-335, using last year's tax in 334). Auto withdrawals: IRA 1, IRA 2, inherited 1, inherited 2, Roth 1, conversion Roth (95, 103, 116, 117, 126, 135).
12. Taxable net change (row 139), taxes (AGI rows 150-184, deductions 186-190, ordinary tax 192-201, LTCG 205-210, NIIT 291-303, state 219-241), total tax row 145.
13. Net funds to taxable (row 148 = 139 − living expenses − taxes). Ending balances (rows 262-273). Next year's start = this year's end, rounded.

## Candidate quirks (RPM does X; first principles/law says Y)

1. **Taxable earnings ignore same-year tax, and auto-withdrawal tax lags one year** (rules 5-6). It is documented in the sheet, but a faithful reimplementation must reproduce the lag (use prior year tax, zero in year 1) and the exclusion of taxes from the average, even though a proper solver would iterate. SPEC §8's "fixed-point loop" would give *different* numbers than RPM. If Retirement Flywheel solves the circle exactly for parity runs, flag that results differ from RPM by roughly (tax × rate / 2) per year on the taxable account.
2. **Zero-earnings guard is inconsistent between year 1 and later years** (row 28 F vs G+). Year 1: zero earnings if start + net changes ≤ 0. Year 2+: zero only if *last year's start balance* was 0 and this year's end-before-earnings ≤ 0; otherwise earnings are computed on the average even if the end-before-earnings balance is negative, which can give negative earnings (an overdraft charged at the account's return rate) or positive earnings on a positive average. It looks like the test meant to use this year's start balance (G8=0), not F8. IRA/Roth rows use "last year's and this year's start both 0, or end ≤ 0 ⇒ zero", so those are consistent except year 1.
3. **Auto-withdrawal sizing leaves out cash items** (row 335): taxable SPIA income (row 62), user-input LTCG (row 136), and Roth 1 contributions (row 76) are in the true taxable change (row 139/77) but not in the subtotal in rows 319-334. With a taxable-account SPIA, the automatic withdrawal is *over*-sized by that income; with Roth contributions, *under*-sized.
4. **Sign inconsistency inside row 319 (earnings excl. auto)**: the "is it ≤ 0" test subtracts the QCD row (adds the donation back) but the average uses plus the QCD (a reduction). Only matters near zero but is a copy error.
5. **First-year manual IRA withdrawal is not capped at the available balance** (rows 88/89/99 first column); later years are. A start balance smaller than the first-year withdrawal goes negative in year 1. It also isn't escalated if the start age is before the first plan year (it pays the base amount, not the grown amount).
6. **Contributions require start age = an age in the plan** (rows 87/98/120: equality in year 1 and in the restart test), whereas withdrawals use "start ≤ age". A contribution schedule whose start age is *before* the first plan age silently never runs.
7. **Base-case withdrawal escalation uses its own growth cell** (Esc_Base, Setup F221-F224) applied to the *sum* (compare + adjustment), not the compare cell's rate. The Setup comment says "the interim percent changes will be identical", but nothing forces that. If the two growth rates differ, Base differs from Details for reasons other than conversions.
8. **Base IRA 1 detail schedule drops year-1 contributions**: Base F353 (first column only) leaves out contributions, while Details F353 includes them, so Base year-2 start for the *availability schedule* (row 338, not row 9) is short by the year-1 IRA 1 contribution. It affects manual-withdrawal/conversion caps and auto availability in Base if IRA 1 contributions exist. The Setup example has none on IRA 1.
9. **IRA SPIA income is credited back into the IRA** (row 63 in row 9/263) *and* taxed as income in AGI (row 173), but never paid out as cash. The sheet comment calls this "income treated like an RMD", but no cash arrives to fund the tax. Roth SPIA income is credited to Roth with no tax.
10. **`Exclude_Taxes` leaves some taxes in**: it zeroes ordinary-bracket taxes (rows 194-200, 606-612) and state tax (rows 234-236, 239). The LTCG tax (rows 208-210, worksheet rows 600-605) and NIIT (row 303) do not reference the switch. I did not recompute with the switch on, so "LTCG and NIIT still charged" is inferred from formulas.
11. **Calculated-method Roth conversions with a blank end age run for one year only** (row 130: "age ≤ end age" is false when end is blank), while the Setup comment (D335) and the availability test (row 345) say blank means "to the model end". Only matters if a user leaves the end age blank.
12. **PV mismatch**: the "Current Dollars" column on Setup (G64:G71) discounts at the *expense inflation rate*, whereas every Results "DCF" uses the *PV discount rate*. They are two different "present values" and both sit in the output. Which one Retirement Flywheel calls "present value" in SPEC §3 (user-set real discount rate) matches only the Results DCF.
13. **Inherited-IRA earnings only see the RMD**: manual inherited withdrawals and auto withdrawals are not in the earnings average, so an inherited IRA with a big manual withdrawal earns a full year on money already gone.
14. **Rounding is cumulative** (rule 2). Contributions and withdrawals grow from the *rounded* prior-year amount, so the series drifts from the exact geometric growth by up to Round_To/2 per year. A reimplementation that grows the unrounded amount will differ by small amounts in later years.
15. **Expense step change is keyed on age, not year**, even though the name says "Expense_Chg_Year". A person entering a calendar year (e.g. 2045) would never trigger it.
16. **RMD guard looks at a stale composite** (row 562 G: skip if *last year's* start + manual withdrawals + RMD ≤ 0). It ignores last year's conversions, auto withdrawals and earnings. If an IRA was emptied only by conversions/auto, this guard does not trip, but the zero start balance gives a zero RMD anyway. Low impact.

## Open questions

1. **Rebalancing sheets** (`Rebal-Details_T-R/R-T`, `Rebal-Base_*`, `AA Summary`) replace rows 28-38 when `AA_Setting` ≠ 0. I only confirmed that they read "net change before earnings + taxes" lines from this sheet by column index (Details col AW). Whether they use the same half-year averaging is not verified; likely another researcher's topic.
2. **Exact rule for IRA SPIA purchase size check** (row 96 compares price to *this year's start* balance of IRA 1; Readme C374 says the taxable check was fixed to use the current-year start). Not fully traced for Roth.
3. **Does `Taxable_Tax_Rate` (Setup G276, example 0.75) feed back into the cash balance?** Row 171 reduces AGI by that share of net taxable earnings, but the full earnings are still added to the cash balance (row 139). I treat this as a tax-side rule (someone else's topic) and not as a balance rule.
4. **Heirs / ending-balance treatment** (`Heir_benefit`, Results L199) is not traced here. SPEC §9 describes it. I only confirm that the plan-end balance passed to it is the final-year end balance (rule 35).
5. **Tax Tables RMD lookup extent**: later columns look up rows 317-396 but year-1 uses rows 317-377. Whether the table has entries between 377 and 396 (ages past ~120?) was not checked. Probably irrelevant.
6. **Whether Spouse-owned IRA 2 is allowed a non-"d" RMD method and Roth 2 gets any auto-withdrawal in other versions** — in v27 it does not (rule 21). No evidence that this is intended.
7. **Zero-start-year edge cases** for the "first year with start age earlier than first plan age" behavior in withdrawals (Quirk 5/6) were derived from formula reading only, not from a perturbed run. I did not run a recalculation, since I may only read the file; cached values were used for the numeric spot-checks listed under the "Taxable year-1 earnings, year-2 expenses, tax lag" examples above.

## Worked spot checks from cached values (example household)

- Year 1 taxable earnings: start 200,000; net changes before earnings and tax (row 504) = −22,500 (other income 20,000 + IRA 1 withdrawal 40,000 − contributions 7,500 − living expenses 75,000); average (200,000 + 177,500)/2 × 5% = 9,437.5, shown as 9,400 (rounded to 100).
- Year 2 living expenses: (75,000 − 5,000 temp) × 1.02 = 71,400, + 5,000 temp = 76,400 (matches).
- Tax lag cell: year 2's row 334 shows −4,800, the same as year 1's row 145 total tax (4,800).
- Taxable end year 1 = 200,000 + (net funds −17,900) = 182,100 = year 2 start (rounding already at 100).
