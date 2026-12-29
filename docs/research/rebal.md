# RPM v27: asset-class returns and rebalancing (Setup E76-E78, E77 = o / t-r / r-t)

Source: `Retiree Portfolio Model v27.0.xlsm`, read-only. Sheets traced: AA_Details_T-R, AA_Base_T-R, Rebal-Details_T-R, Rebal-Base_T-R, AA_Details_R-T, AA_Base_R-T, Rebal-Details_R-T, Rebal-Base_R-T, AA Summary, plus Details/Base rows 22-38, 139-148, 169-171, 205, 421-451, 504, and Setup rows 76-112, 272-279.
The workbook ships with E77 = `o`, so its cached Details numbers are the `o` case. The Rebal-* sheets still calculate in that state, and the example numbers below come from them (Rebal-Details_R-T, first row = plan year 1, age 62).

## Rules

### A. Which method runs

1. Setup E77 (named Keep_AA) is a three-way list: `o`, `t-r`, `r-t`. Setup E78 (named AA_Setting) turns it into a number: `o` or blank gives 0, `t-r` gives 1, and **anything else gives 2 (r-t)**.
2. Setting 0 (`o`): each account earns on its own fixed blended rate. Details/Base rows 22-27 give that rate, and rows 28-38 apply it to the account's average balance. The whole-portfolio allocation drifts after year 1. Setup J88 warns "portfolio allocation not maintained after first year".
3. Setting 1 or 2: Details/Base rows 28, 29, 30, 32, 33, 35, 36, 38 skip the rate rows. They look up the year in the Rebal-Details_T-R / R-T sheets (Base: Rebal-Base_*). They take the earnings column for that account. Columns are AE taxable, AF IRA1, AG IRA2, AH IRA1-inherited, AI IRA2-inherited, AJ Roth1, AK Roth2, AL Roth-conversion. Then they round again to Round_To.
4. In Base, row 38 (Roth conversion) and its balance row 18 do not exist, because Base has no conversions. Rows 28-30, 32-33, and 35-36 are wired the same way.
5. The AA_* sheets and the Rebal-* sheets are the same engine with the same formulas. Two differences:
   - The Details and Base twins differ only by the flag in A5 (1 reads Details, 0 reads Base).
   - AA_* sheets hard-code every flow column (taxable net change, IRA/Roth contributions, withdrawals, RMDs, conversions) to 0. Rebal-* sheets pull the real flows.
   So AA_* is "beginning-of-year allocation, ignoring flows". It feeds only the display page AA Summary, never the projection. Nothing in Details, Base, Summary, or Results reads AA_*. Only Details/Base rows 28-38 read Rebal-*.

### B. Class returns and allocation inputs (settings 1 and 2)

6. Only two classes are used: stocks at Setup G81 (default 7.5%) and bonds at G82 (4.5%). Every non-stock dollar in every account is treated as a bond, at the same rate in every account. The rates are the exact inputs, with no rounding to 0.1%.
7. The tax-exempt (G83) and money-market (G84) rates, and the per-account bond and tax-exempt percentages (F91:H96), are ignored in settings 1 and 2.
   - Setup shows alerts when the tax-exempt or money-market allocations are not 0 (G87, B91, B104, G100, G113, G88). It does not block the calculation.
   - The account's own stock percentage (E91:E96, post-change E104:E109) is used only as a desired stock share for that account.
8. The rebalancing sheets use the class rates and ignore Use_Class (E76). With E76 = `a` (account method) and E77 ≠ `o`, rows 22-27 still show the per-account rates, but earnings use the class engine.
9. The portfolio target is Setup E99 (stock share, named Stock_Alloc_BegTar) from the start. From the glide-path age on it is E112 (Stock_Alloc_ChgTar). The target's bond, tax-exempt, and money-market entries (F99:H99, F112:H112) are not read.
10. Glide path: Change_Age is Setup E102 (0 or blank means no change). A year is "changed" when **your** age that year (Rebal column B, taken from the Summary sheet) is at least Change_Age. From that year on:
    - the portfolio target switches to E112;
    - each account's desired stock share switches to its post-change input (E104:E109);
    - the class returns do not change.
    E102 is validated to lie between your starting age and the age in G41. Setup J104:J109 (balances "at the change year") are display only.

### C. Per-year allocation, r-t (stock to Roth before taxable)

All amounts are the first thing computed for the year, on balances at the start of the year.

11. The total to allocate is: the sum of all eight start balances (taxable, IRA1, IRA2, IRA1-inherited, IRA2-inherited, Roth1, Roth2, Roth-conversion) **plus the taxable account's net change before earnings and taxes** (Details row 504, ID 467). Other accounts' flows are not in the total. The total is col V, and target stock dollars Z = V × target%.

12. Each account has desired stock dollars = start balance × its desired stock share. The balance used is the start balance only, not the flow.

13. Stock dollars are handed out in a fixed order. Each account gets its desired amount, capped by the target not yet used, floored at 0 (Roth2 is the exception, see Quirk 3).

    - r-t order: Roth1, Roth2, Roth-conversion, Taxable, IRA2, IRA1-inherited, IRA2-inherited, then IRA1.
    - IRA1 takes whatever is left of the target (stock dollars = target minus all the others), floored at 0.
    - Taxable's cap is raised by its own net-change stock share, so the post-flow taxable stock plus the others' start stock matches the target.
    - When the sum of desired stock exceeds the target, the accounts at the end of the order are cut first, starting with IRA1.

14. If desired stock is below the target, the "WANTED" stock is the target minus the taxable net change times the taxable stock share (DH). The shortfall is wanted minus the sum of desired (DR). It is limited to the total headroom (balance minus desired stock, summed over accounts, EA). The extra stock goes by headroom in this order:

    - r-t: Roth1, Roth2, Roth-conversion, Taxable, IRA1, IRA2, inherited IRA1, inherited IRA2.
    - t-r: Taxable, Roth1, Roth2, Roth-conversion, IRA1, IRA2, inherited IRA1, inherited IRA2.
    The assigned stock for an account is the larger of its normal result and its shortfall-adjusted amount.

15. The t-r sheet is the same machine with the order changed. The order is Taxable, Roth1, Roth2, Roth-conversion, IRA2, inherited IRA1, inherited IRA2, then IRA1 (remainder), with the same caps.

16. Account flows (contributions, withdrawals, RMDs, conversions) are split into stock and bond by the account's desired stock share, not by the allocated start mix. A stock flow cannot exceed the stock held (outflow clamp).

    - Exception: the taxable flow in r-t is capped by what remains of the target.
    - The Roth-conversion account's flow (conversion in plus withdrawal out) has no outflow clamp.
    - Only IRA1 funds conversions (IRA1 flow = RMD, contributions, withdrawals, SPIA purchase, less conversion). IRA2 has no conversion path.

17. Inherited IRAs: each balance includes the inheritance amount of the arrival year (Details rows 12 + 105 for IRA1, rows 13 + 106 for IRA2). They use the IRA1 / IRA2 stock share (for the RMD flow share see Quirk 2).

### D. Per-account earnings (same convention as `o` and as the SPEC)

18. Earnings for an account = stock class return × average stock balance + bond class return × average bond balance. The "average" is (start + start + net flow) / 2. This is the same half-year convention as `o`, applied separately to the stock and bond halves.
19. The flows in each account's average are the same set as in `o`:
    - Taxable: Details row 504 (SS, SPIA, other income, IRA/Roth flows, special events/QCD, minus total living expenses).
    - IRA1: rows 87+91+94+96 less the conversion.
    - IRA2: rows 98+99+102.
    - Inherited IRA: RMD only (rows 110/111).
    - Roth1: rows 120+123.
    - Roth2: row 124.
    - Roth conversion: conversion plus its withdrawals.
    Auto-withdrawals, taxes, and SPIA purchases from IRA2/Roth are left out of the earnings average, but they are in the balances. This is the same as in `o`, and RPM notes that current-year earnings are therefore slightly overstated.
20. Earnings per account are rounded to the nearest Round_To (Setup I28, default 100) in the Rebal sheet (AE:AL), then again in Details rows 28-38. The stock and bond dollars inside the Rebal sheet (cols AO onward) are not rounded.
21. Zero guards (so a dead account earns nothing): Taxable earns 0 in year 1 if start + net change is ≤ 0. In later years it earns 0 only when the prior year's start balance was 0 **and** start + net change ≤ 0. So a once-funded taxable account that goes negative still gets an (overdraft) earnings figure. IRAs and Roths earn 0 if the prior and current start balances are both 0, or if end-before-earnings is ≤ 0. Roth conversion: 0 only if end-before-earnings is ≤ 0.
22. Earnings are added to the account at the end of the year (Details row 8 next column = this balance + row 148 net funds, which include earnings, minus total expenses and federal + state tax). Taxes never enter the average, so there is no circularity with the tax calculation. The conversion amount is a user input and does not depend on taxes either.

### E. Splitting taxable earnings (Details rows 169-171, 205, 421-451; Setup rows 272-279)

23. The split does not depend on the allocation. It uses fixed Setup fractions.
24. Taxable earnings (row 28 or its Rebal value) go in whole into the taxable balance.
25. Tax-exempt part (row 449, shown negative in row 170): static, computed from Setup's taxable-account class mix (E91:H91 or post-change E104:H104) and the tax-exempt class rate G83. It uses class rates rounded to Round_To. It does **not** come from the Rebal sheets. Settings 1 and 2 require this mix to have 0% tax-exempt, so this part should be 0 (see Quirk 5).
26. Remaining base R = row 28 minus the tax-exempt part. Two constants from Setup rows 273-277:
    - Unrealized/undistributed share (named Taxable_Tax_Rate, Setup G276) = 1 − (distributed gains/divs/interest estimate E276 ÷ net yearly growth), rounded to 2 decimals. Net yearly growth is E273 − E274, or, if E273 is 0, the model's own first-year taxable earnings (Details F28) less tax-exempt.
    - Qualified/LTCG share of the base (named Taxable_LTCG_Adj, Setup F277) = qualified-dividend/LT-gain estimate E277 ÷ the same net growth, rounded to 2 decimals.
27. Unrealized part (row 171, shown negative) = unrealized share × R, rounded to Round_To. It is not taxed.
28. LTCG / qualified part (row 205) = LTCG share × R (not × R minus the unrealized part). It is taxed at the LTCG rates and removed from ordinary income (row 192 subtracts total LTCG, row 207).
29. Ordinary interest/dividend income = R − unrealized − LTCG part.
30. Example in the shipped file: shares are 75% unrealized and 13% LTCG, giving, for year 1, taxable earnings 9,400, tax-exempt 2,800, unrealized 5,000, LTCG 900, ordinary 700 (all rounded to 100).
31. User-entered LTCG (Setup, row 206, flows to F136 and F182) is on top of the calculated part and is not scaled by earnings.

### F. AA Summary

32. AA Summary reads AA_Details_* (no flows), not Rebal-*. It shows beginning-of-year stock/bond share by account: taxable, Roth (1+2 together), Roth-conversion, T-IRA (all four IRAs together), portfolio.
33. It reads the R-T sheet only when AA_Setting = 2. For 0 and 1 it reads T-R. The title in J7 says "Maintain Individual Account AA" for 0.

## Inputs (Setup cells; default values are those in the shipped example, all user-editable)

| Input                                                                                                         | Cell                                                           | Default                                                                                  |
| ------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------- | ---------------------------------------------------------------------------------------- |
| Return method (a / c)                                                                                         | E76                                                            | c                                                                                        |
| Allocation method (o / t-r / r-t)                                                                             | E77                                                            | o                                                                                        |
| Derived AA_Setting                                                                                            | E78                                                            | 0                                                                                        |
| Class returns: stock / bond / tax-exempt / MM                                                                 | G81:G84                                                        | 7.5% / 4.5% / 3% / 1.5%                                                                  |
| Account return rates for method `a`                                                                           | E81:E86                                                        | 7% / 5.5% / 5% / 5% / 4.5% / 5%                                                          |
| Beginning account mix (stock / bond / tax-exempt) per account (taxable, IRA1, IRA2, Roth1, Roth2, conversion) | E91:G96                                                        | e.g. taxable 45/0/50, IRA1 65/35, IRA2 50/45, Roth1 60/35, Roth2 55/30, conversion 60/40 |
| Portfolio target at start                                                                                     | E99 (F99, G99 not read in 1/2)                                 | 60% stock                                                                                |
| Glide-path age (your age; 0 = none)                                                                           | E102                                                           | 80                                                                                       |
| Account mix after change                                                                                      | E104:G109                                                      | e.g. taxable 25/0/70, IRA1 35/65                                                         |
| Portfolio target after change                                                                                 | E112                                                           | 30% stock                                                                                |
| Rounding                                                                                                      | I28 (Round_To)                                                 | 100                                                                                      |
| Taxable earnings split                                                                                        | E273 growth, E274 tax-exempt, E276 distributed, E277 qualified | 10,000 / 2,000 / 2,000 / 1,000                                                           |

## Order of operations (one plan year, settings 1 and 2)

1. Details/Base compute the year's flows: income, expenses incl. IRMAA, contributions, withdrawals, RMDs (from the prior-year balance), conversions. Totals feed row 504 (taxable) and the IRA/Roth flow rows. Auto-withdrawals and taxes are not in these.
2. Start balances (rounded to Round_To) are read into the Rebal sheet by ID lookups on Details/Base column AW.
3. Rebal: total V, target Z, desired stock, shortfall/headroom, ordered stock assignment, flow split, per-class average balances, per-account earnings, rounding.
4. Details/Base rows 28-38 look up the earnings for the year. Row 139/148: taxable net funds = earnings + other taxable flows − expenses − taxes.
5. Rows 169-171, 205: tax-exempt, unrealized, and LTCG parts of taxable earnings, then AGI and tax.
6. Next year's start balance = this start + earnings + flows − taxes (taxable), rounded to Round_To. There is no intra-year compounding.

## Worked example (shipped file, Rebal-Details_R-T, plan year 1, age 62)

- Start balances: taxable 200,000, IRA1 500,000, IRA2 200,000, Roth1 75,000, Roth2 25,000. Taxable net change −22,500. V = 977,500, Z = 60% × V = 586,500.
- Desired stock (balance × share): Roth1 45,000, Roth2 13,750, taxable 90,000, IRA2 100,000, IRA1 325,000. Sum 573,750.
- Shortfall = Z − taxable net change × 45% − sum desired = 22,875. Roth1 headroom is 30,000, so Roth1 stock = 67,875 (90.5% of its balance).
- Taxable flow: stock −10,125, bond −12,375. IRA1 takes the remainder: 325,000 stock.
- Allocated stock after taxable flow = Z exactly (check column AC = 0).
- Taxable earnings = average stock 84,938 × 7.5% + average bond 103,813 × 4.5% = 11,042, rounded 11,000. Under `o` the same year gives 9,400 (blended taxable rate 5.0%).

## Candidate quirks (RPM does X; first principles / law say Y)

1. **Target total includes taxable's net change but no other account's flows.** The portfolio target % is applied to start balances plus only the taxable net change. IRA/Roth flows (RMDs, conversions, contributions) are not in the total, and the target check sums leave those accounts' flow stock out. A first-principles rebalance would use the same total for all accounts. Not confirmed whether this is intended; it looks like a deliberate partial fix, since the other accounts' flow terms are multiplied by zero in the formulas.
2. **Inherited IRA2 RMD flow is split with IRA1's stock share** (Rebal col CL uses CB, not CJ) in both T-R and R-T. This matters only if the two IRA mixes differ.
3. **Roth2 is not capped by the portfolio target** in either order (Rebal AW in R-T, BE in T-R). Roth1 (in r-t) is capped, but Roth2 takes its full desired stock even if the target is already used. The check columns do not catch it.
4. **Inherited IRA arrival-year earnings differ by method.** In `o`, the year's inheritance (Details rows 105/106) earns nothing in the arrival year. In 1/2 the deposit is a start balance (K, M) and earns a full year. Example: IRA2-inherited in 2038 earns 3,600 in the r-t sheet and 0 under `o`.
5. **Tax-exempt earnings are not tied to the Rebal engine.** Rows 421-451 use the static Setup taxable mix. If the user leaves tax-exempt above 0 under 1/2, Setup alerts but the calculation continues: the Rebal engine treats that money as bonds, and row 449 also removes tax-exempt earnings from AGI, so those earnings are counted as bond earnings and then excluded as tax-exempt.
6. **The earnings split is allocation-blind.** The unrealized share and LTCG share are year-1 constants (rounded to 2 decimals) and apply to total taxable earnings in every year. A stock-heavy taxable account in r-t/t-r has the same unrealized share as a bond-heavy one, and the glide path doesn't change it.
7. **Blended account rate is rounded to 0.1% under `o` but class rates are exact under 1/2.** Setup I91:I96 rounds each account's blended return to 3 decimals. So moving from `o` to t-r/r-t changes earnings even for an identical mix.
8. **`a` (account method) is silently overridden by t-r / r-t** (rule 8). The per-account return inputs are ignored in the earnings.
9. **E77 typos become r-t.** Anything that is not `o`, blank or `t-r` maps to 2. The list validation prevents it from the UI, but a pasted value does not.
10. **Auto-withdrawals, SPIA purchases out of IRA2/Roth, and inherited-IRA voluntary withdrawals are in balances but not in the earnings average** (shared with `o`). RPM says so in its own notes. Earnings in years with automatic withdrawals are overstated.
11. **IRA1 stock is a residual and not clamped to IRA1's balance.** If the target is high and other accounts are bond-heavy, IRA1 stock could exceed IRA1's balance and bonds go negative. I did not find a case in the example (check columns AC/AD are 0 there). Treat as unverified.
12. **Roth-conversion account flow has no outflow clamp** (stock share of flow can exceed stock held if conversion withdrawals are large). Unverified in practice.
13. **AA Summary shows the no-flow allocation, which differs from what earnings used.** Example year 1 in the R-T sheet: AA_Details gives Roth1 stock 71,250 (target 600,000 on 1,000,000 with no taxable flow) while Rebal uses 67,875 on 977,500. It also reads the T-R sheet when AA_Setting is 0.
14. **Roth conversions only come out of IRA1** (the "you" IRA). The SPEC only says the conversion account belongs to the person who converts, so check the milestone-3 conversion design against this IRA1-only source.

## Open questions

1. What does RPM do if Change_Age is not an age in the plan (outside the age row)? Setup AB102 does an exact MATCH, so J104:J109 error out. I did not trace whether this propagates into Details. The Rebal sheets do not use AB102.
2. Whether the display-only J104:J109 matter for any output. I found none, but did not trace Results and Summary column by column. A scan of formulas shows only Setup, Details, Base, and AA Summary reference the allocation settings or Rebal/AA sheets.
3. Settings 1/2 run for at most 40 plan years (Rebal rows 8-47, lookup range D8:AL47, exact year match). Longer plans would fail the lookup.
4. Whether to reproduce the check columns (AC/AD) as engine assertions. They are 0 in the example.
5. Not a question: the workbook's data validation lists E77 as `o, t-r, r-t` and E76 as `a, c`.
