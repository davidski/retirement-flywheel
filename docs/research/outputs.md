# RPM v27 behavior: outputs and scenario comparison (Retirement Flywheel milestone 4)

Source: `Retiree Portfolio Model v27.0.xlsm`, read-only. Sheets used: Setup, Details (the "Full"/plan case), Base (the baseline case), Results, Summary, AA Summary, Tax Tables (only for the Base/Full split). I also read the workbook's VBA module names and the copy macros, but only to see what they paste. The cached values in the file come from the shipped example (30 years, 2027 to 2056). In that example Include_Roth and SS_Comparison are both "n", so Details equals Base and every difference reads zero. The stored columns in Setup rows 504-522 hold an earlier run with Roth conversions on, and I use them to check signs.

Cell references are `Sheet!Cell`. Column F is the first plan year, F..AS are 40 year slots, and column E holds the lifetime total or final-year value. The year columns always run to 40, but flows after the horizon are zero because most rows are multiplied by an "in forecast" flag (Details row 278).

---

## Rules

### A. What a "case" is

1. RPM runs two complete copies of the model at once. **Details** is the plan ("Full"). **Base** is the comparison. Base re-computes its own balances, RMDs, taxes, IRMAA, and state tax from its own AGI, and does not copy Details. Results, Summary, and AA Summary only read from these two sheets.

2. The Base column formulas match Details line for line except at these points (found by diffing Details!F:G against Base!F:G):
   - **No Roth conversions.** Details applies conversions (rows 128-135, 345-346, 408-418) only when Include_Roth = "y" (Setup E28). Base has none of those rows. Its "Roth IRA, conversion" account (Base row 18) stays at zero for the whole run, and Base row 38 (conversion-account earnings) is blank.
   - **Default Social Security only.** Details uses the alternative SS block (Details rows 44-59) only when SS_Comparison = "y" (Setup E29). Base always uses the default benefits (Base F49 = F43, F60 = F54).
   - **Optional base-case IRA withdrawal adjustments.** Setup E221, E222, and E224 (named tIRA_Withdr_Base1/2/3) default to 0. A positive value makes Base withdraw more from IRA 1 or IRA 2 than the plan does, and a negative value makes it withdraw less. The idea is that conversions need extra withdrawals to pay their tax, which the baseline then doesn't need. Start age, end age, and yearly escalation are copied from the plan's withdrawals (Setup F221:H224 point at the plan's cells). The withdrawal is still capped by the account balance (Base rows 88, 89, 99 against rows 343, 347, 359).
   - **No ACA premium tax credit in Base.** Base has no ACA MAGI row (Base F285) and no ACA years-eligible rows (Base F287:F288).
   - **IRMAA uses its own block.** Base reads its own MAGI-two-years-back block (Tax Tables rows 66-78). Details reads rows 32-65.
   - **State IRA subtotal.** Base's state IRA-withdrawal subtotal (Base row 223) leaves out the Roth conversion row, because Base has none.
   - **Inherited-IRA RMD factors.** Base rows 108-109 and 552-556 simply copy the plan's factors. Base!E550 says "same as Full – not used".
   - **Allocation sheets.** Base uses its own `AA_Base_*` and `Rebal-Base_*` sheets with the same AA_Setting switch.
   - **Taxable-account audit rows.** Base row 526 averages start and end balances slightly differently from Details. This is an audit row only and changes no result.
   - Everything else is shared by both cases and is **not** a source of Full-versus-Base difference. That covers all other inputs, and also the "user adjustment" rows (Details rows 143, 181, 206, 225, 283, 301). Base links to those rows, so a user adjustment hits both cases. See also quirk C7: the alternative federal tax rates (Setup E33) are read by both cases.

3. Because of rule 2, "baseline" in RPM means: **same inputs, no Roth conversions, default SS claiming, and optionally a base-only IRA-withdrawal tweak (default 0).** If both toggles are "n" the two cases are identical and every difference is 0. Results K162:K167 (repeated at M129:M134 and I366:I371) list which options are active ("Roth conversions included", "Base case is using IRA withdrawal adjustment", "Using alternative SS benefits", "Federal tax rate change being used", "Income taxes set to zero"). These are warnings to the user and change nothing.

4. Exclude_Taxes (Setup E32, default "n") zeroes federal and state tax in both cases.

### B. Rounding (Round_To)

5. Round_To (Setup I28, default **100**) is not just a display setting. It is built into nearly every calculated line in Details and Base as "round to the nearest Round_To". It applies to:
   - starting balances (Details F8:F18);
   - every account's yearly earnings;
   - each SS benefit and pension line;
   - contributions, withdrawals, RMDs, and conversions;
   - deductions, each bracket's tax amount, state tax, and NIIT;
   - living expenses;
   - the IRMAA estimate.
   Totals are sums of already-rounded lines, so no total is exactly "true". Results!E (lifetime totals) are plain sums of the rounded yearly cells.

6. Summary is a separate display layer. Its units come from Summary!W2 (named Sum_Rnd, default 1000, so "($000)"). Every Summary cell is a Details cell divided by that value and rounded to a whole number, except some balance cells in the first and last rows that keep one decimal (Summary F8 and BV8:CA8). Summary totals are sums of rounded cells, so they can drift by one unit from the engine. Summary!E49 and K2 compare the sum with the engine's ending balance and raise an alert only if the difference is more than 1.

### C. Per-year outputs on Results (plan case, rows 10-33)

7. Start-of-year balance (Results row 10) = Details row 19: taxable + IRAs + inherited IRAs + Roth + Roth conversion account, all at the start of the year.

8. Yearly change (rows 11-17), which sums to the net change (row 18):
   - Row 11, earnings: growth, interest, and dividends from every account, including the Roth conversion account, plus the user's LTCG input (Details row 136).
   - Row 12, "pensions, annuities, wages": SPIA income from any of the three funding accounts (Details row 65) plus pensions and other income (row 70).
   - Row 13, Social Security (Details row 61).
   - Row 14, inheritances and asset sales (Details rows 78-81 and 105-106). This covers both the taxable and the inherited-IRA part of an inheritance.
   - Row 15, special expenditures, SPIA purchases (any funding account) and QCDs, as negatives (Details rows 82-84, 96, 127, 137).
   - Row 16, minus total living expenses (Details row 144). That is base living expenses, plus temporary expenses, plus IRMAA if IRMAA_Incl is "y", plus the user's expense adjustment.
   - Row 17, minus federal plus state income tax (Details row 145).
   IRA withdrawals, RMDs, contributions, Roth conversions, and Roth withdrawals do **not** appear. They are transfers inside the portfolio and net to zero. They show up only in the by-account activity table (Results rows 55-107).

9. End-of-year balance (row 19) = start of year plus the net change. The final-year value (E19) is the balance at the **end** of year Total_Years, taken by position (Setup E40, default 30, maximum 40), not by looking for a particular year. The model's horizon is a fixed number of years from First_Year (Setup E39). A death age (Setup F41 or F42) ends that person's income and benefits. It does not shorten the model, and the portfolio is still projected to the horizon.

10. Row 20, "annual withdrawal rate" per year. Take living expenses plus taxes, subtract SS, SPIA/pension/wage income, and the part of taxable-account earnings that is distributed (earnings times one minus Taxable_Tax_Rate; Taxable_Tax_Rate is derived at Setup G276 from the distributed-versus-undistributed growth inputs E275:E276, and is 0.75 in the example), and divide by the start-of-year balance. If the result is negative or the end balance is not positive, the value is 0. E20 divides the sum by Total_Years, so years with zero values still count. Row 21, "expenses as a percent of balances", is (special expenditures + living + taxes) divided by start balance. These two rows are information only and feed nothing.

11. Tax rows (rows 23-29):
    - Federal AGI: Details row 184.
    - MAGI for Medicare: Details row 284. It is AGI plus tax-exempt interest plus user "excluded foreign income".
    - NIIT: Details row 303.
    - **Federal income tax (row 26)** = ordinary-bracket tax + LTCG tax + NIIT (Details row 214).
    - Row 27, effective and marginal rate, is a text label. The effective rate is federal tax divided by (AGI minus deductions), that is, by taxable income including LTCG. The marginal rate is the ordinary rate of the highest ordinary bracket that has income in it. It is shown as "-" after Final_Year.
    - **State income tax** (row 28): Details row 241.
    - **"Net income after taxes"** (row 29) = Details row 243 = "Total Income" (Details row 71) minus federal and state tax. "Total Income" is account earnings in all accounts (taxable, IRA, inherited IRA, Roth, Roth conversion) plus SS, SPIA income, and pensions/wages/other income. Withdrawals, RMDs, conversions, inheritances, and sale proceeds are **not** in it, and living expenses are not subtracted. So this is mostly "investment growth plus guaranteed income minus tax". It is not spendable income. See quirk C3.

12. Other per-year lines: Required Minimum Distributions (row 31) = IRA 1 plus IRA 2 RMD, gross of any QCD (Details row 176; inherited-IRA RMDs are excluded and appear separately in Details row 178). IRMAA estimate (row 32) = Details row 286. Roth conversions (row 33) = Details row 180.

### D. Lifetime figures

13. All "Total" cells in column E are straight sums across F..AS of the (rounded) yearly values. Lifetime federal tax is Results E26. Lifetime state tax is E28. Lifetime federal + state is E17 (negative). Lifetime "net income after taxes" is E29. Lifetime IRA RMDs is E31 (and E393 for Details, E396 for Base). Lifetime SS is E122 (Details) and E142 (Base).

14. Present value ("DCF", column D) is computed only for a fixed list of rows. All use the same formula: Excel's NPV of F..AS at `Discount_Rate` (Setup I31, default 3%, a nominal rate), divided by Round_To, rounded to a whole number, times Round_To. The list: federal tax (D26), net income after taxes (D29), SS benefits by person (D115-D116 and D130-D131), taxable SS (D126, D153), the Roth-conversion lines (D186-D188), Base fed tax and Base net income (D346, D349), RMDs (D391-D396), earnings (D400-D406), and AGI (D411-D412). The only unrounded PV is D408.
    - **Timing:** Excel's NPV treats the first cell as one period away. So the first plan year's flow is discounted by 1 full year, the second by 2, and so on. I checked this against the cached example: end-of-year discounting gives 107,484, which rounds to the stored D26 value of 107,500. The "start of year 1 = no discount" convention would give 110,709.
    - Years after the horizon contribute zero. There is no mid-year adjustment.

15. **Ending portfolio, nominal and PV.** Nominal: Details!E19 (Results E19, Setup E13). PV is not in Results at all. It is on Setup rows 64-71 (G column, "Current Dollars"). Each account's ending balance is divided by `(1 + Inflation)^Total_Years`, using the **inflation** rate (Setup F173, default 2%) and the full horizon. The Base case has no PV of its ending portfolio. That PV does not use Discount_Rate. So RPM has two different PV bases (Discount_Rate for flows, Inflation for the final balance).

16. **Lifetime taxes, after-tax income, and RMDs, Full vs Base** are on Results rows 365-373:
    - Row 367: balance at Final_Year, Full (D367 from Details), Base (E367), difference F = Full − Base, and G = percent of Base.
    - Row 368: number of years Full's year-end portfolio is larger (D) or smaller (E) than Base's (strict > and < on each year's end-of-year difference, Results row 384; years equal count in neither).
    - Rows 369-370: net income after taxes, nominal and PV, F = Full − Base.
    - Rows 371-372: federal tax, nominal and PV. **F is Base − Full** (so positive = the plan saves tax), but G is still (Full − Base)/Base.
    - Row 373: IRA RMDs. **F is Base − Full** (positive = plan reduces RMDs).
    State tax and total federal + state are not compared on this table. State is in the tax comparison block (rows 356-360 per year, Full − Base, with a PV difference D358 and D360 only for federal tax and net income).

17. Roth conversion analysis (Results rows 161-198, a hidden/collapsed section) repeats the same Full/Base pairs and adds a text verdict column H: "convert" if Full is higher for portfolio/earnings, or lower for tax and RMD; "don't convert" if the opposite; "-" if exactly equal. RMD effect: Results D182 and E182 are IRA 1 RMD for Full and Base (inherited IRA excluded); D183 and E183 are an estimate of tax on that RMD, computed as RMD times that year's **average** federal rate (Details row 548, sum over years). The ending balance block (rows 194-198) lists taxable, IRAs (including inherited IRAs), Roth and Roth-conversion balances with and without conversion.

18. Comparison tables (Results rows 219-229, 288-339, 354-360, 376-414) are Full minus Base per year for: balances, earnings, income, expenses, taxes, and every row of the by-account activity table. Base's own activity table and tax table (rows 202-214, 234-286, 342-349) read Base. (See quirk C9.)

### E. Heirs' tax benefit (Results rows 185-199, confirmed)

19. The inputs are **two typed constants on the Results sheet itself, not Setup**: tax rate `Tax_Est` = Results!N193 = **20%**, and RMD divisor `RMD_Est` = Results!N195 = **14.8** (the comment on N194 says use the beneficiary's single-life factor, with examples 22.9 at age 75, 18.7 at 80, 14.8 at 85). The "heirs' return" rates (Results G194:G197) are Taxable_Return2, tIRA_Return2, Roth_Return2, and RothConv_Return2 (Setup J81:J86), which are the rates in force **after the allocation change age** (Setup E102) when asset-class mode is on, and the same as the beginning rates otherwise. They are not separate inputs.

20. Calculation, two columns: "With conversion" (Details final balances, column D) and "Without" (Base final balances, column E). Balances are the end-of-final-year values (Details/Base E8, E11+E14, E17, E18). Every cell is rounded to Round_To.
    - **Taxable (row 194):** earnings in the year after the plan = balance × Taxable_Return2, rounded (H194/I194). Tax = that earnings × (1 − Taxable_LTCG_Adj) × tax rate, rounded again (L194/M194). `Taxable_LTCG_Adj` (Setup F277) is the share of net yearly taxable growth that is qualified dividends or LTCG, computed from Setup E277 ÷ E275 and rounded to 2 decimals. In the example, 72,700 × (1 − 0.13) × 20% = 12,650, shown as 12,600. The LTCG share is left out of the taxed amount (my reading: heirs are assumed to pay no tax on that part).
    - **Traditional IRAs (row 195):** the D195 balance is IRA 1 + IRA 2 **plus inherited IRAs**, all treated as one pot. First-year RMD = balance ÷ 14.8 (J195/K195), rounded; tax = RMD × rate, rounded (L195/M195). No earnings tax is charged, only the RMD. Only one divisor is used for everyone.
    - **Roth (row 196):** no tax in either column (L196/M196 are constant 0).
    - **Roth conversion account (row 197):** With-conversion tax is a hard 0 (L197). Baseline tax is balance × RothConv_Return2 × rate (M197), the formula on row 197 that applies earnings tax to a Roth balance. Because Base's conversion account is always 0 (rule 2), M197 is always 0 in v27. Quirk Q3 never has an effect.
    - Totals: H198:M198 sum rows 194-197. The earnings in H195:I198 (the "Earnings in Final_Year+1" columns) are shown but do not feed any tax figure other than the taxable row.
    - **Heir_benefit = M198 − L198 = Base heirs' tax − Plan heirs' tax** (L199). Positive means the conversion plan leaves heirs less tax. Setup I337 displays it as "Heir tax benefit". This agrees with SPEC section 9.

21. Dead-end calculation: Results rows 419-422 ("RMD deposited into taxable account", cumulative growth, "RMD earnings", E422 = lifetime) are computed from Base RMDs but nothing reads them.

### F. Warnings and checks

22. Negative balances (the only warnings RPM produces):
    - Details/Base row 20 flags a year "Negative" if any of these start-of-year balances is below zero: taxable, IRA 1, IRA 2, inherited IRA 1, inherited IRA 2, Roth 1, Roth 2, Roth conversion. AT20 counts the flagged years in each case (Negative_Full for Details, negative_base for Base).
    - Final balances: Details/Base C11 (IRA total < −1), C14 (inherited IRA < 0), C17 (Roth < 0) and C19 (any of taxable, IRA, inherited, Roth conversion negative at the end).
    - Setup J33/H72/P169 show "negative final account balances" if any of 5 final balances in either case is negative. J34/J35/N71/N73/N154/N168 give year counts for Full and Base. J36 adds "increase IRA withdrawals or reduce expenses" if auto-withdrawals are on and Full has negative years. Results B218 repeats this. Results C367 shows "Fail!" if the **Base** total ending portfolio is below zero.
    - The model does not stop or clamp. Balances are allowed to go negative. Earnings for an account whose end-before-earnings balance is zero or less are set to 0.

23. There is **no missed-RMD warning** in RPM, and there cannot be one in the usual sense. RMDs are computed as a function of the prior balance and paid automatically every year the owner is old enough and alive. The only checks near RMDs are Setup C46/C47 (missing RMD age or owner entries for an IRA with a balance) and D44/D51 (Table II / 10-year-younger-spouse alert).

24. There is no non-convergence warning because RPM has no iteration (the file's calc settings leave iterative calculation off). Taxable earnings use the average of the start balance and the end balance before taxes, so tax does not feed back into earnings.

25. Integrity checks that exist: Results D18 and C108 (Results end balance equals Details E19), Results C287 (Base portfolio table equals Base!E19), Setup AI12:AK27 (aggregate error flag, Setup E25 message), Details rows 506-530 (rebuilds taxable and IRA earnings and compares to the Earnings section; Setup AI17 sums them), Details D273 (start + net change equals final total), Summary E49/K2, and Details E274:E276. Details D296 holds the typed SALT limit 10,000 that NIIT uses (Base reads it).

### G. "Copy results" storage

26. Setup rows 497-845 hold a snapshot store. Column E (rows 504-844, the named range Current_Results) is a live list of about 340 items: key results at the top (rows 504-522) followed by **every Setup input** (rows 525-844). Columns G..J are four slots (row 498 numbers 1-4, row 501-503 hold a user description). Each copy button (macros Copy_Results1..4, and Copy_Sum1..4 for the quick summary) pastes the **values** of E504:E845 into the chosen slot. Column F shows "<#>" for any item whose live value differs from slot 1's stored value. There is a "clear saved" macro that empties G501:J845. Nothing is recalculated or compared by the macros themselves.

27. The top of Setup (rows 9-22) holds a small quick-results table: current (E, live) plus four pasted slots (F-I, named QR_1..4): Final_Year portfolio, first-year living expenses, total federal taxes, total SS, Roth conversions, ending Roth-conversion IRA, IRA 1 RMD, Base portfolio, portfolio difference, allocation method.

28. Results has a second storage block (N169:R183) filled by the macro Copy_Paste_Roth. It pastes values of the Roth summary area D174:H183 into N174 so a result can be compared with a later change. Each slot has a typed description.

### H. Summary and AA Summary sheets

29. **Summary** is a printable table with three blocks of 40 rows. Rows 8-47 are the plan year by year, rows 56-95 the baseline, and rows 104-143 are plan minus baseline cell by cell. Left to right: ages and year; start-of-year balances by account; earnings and income by source (taxable, IRA, inherited IRA, Roth, Roth conversion, SS you, SS spouse, SPIA, pension, other); expenditures and receipts (living, taxes, inherited taxable, asset sales, special expenditures, SPIA purchases from three accounts, inherited-IRA events, QCD); IRMAA memo; a recomputed end-of-year portfolio (AN = start total + income − living − taxes − events); then every IRA/Roth withdrawal, RMD, conversion, and contribution by account (AP:BT); and finally end-of-year balances by account (BV:CA). Row 48 holds totals or final balances and row 49 is the check described in rule 6.

30. **AA Summary** is a diagnostics and presentation sheet. For the plan (rows 11-50), the baseline (rows 60-99) and the difference (rows 108-153):
    - Columns F-O: stock and bond percentages of each account at the start of each year, taken from whichever allocation sheet matches AA_Setting (taxable-first or Roth-first, otherwise the original method).
    - Columns P-AC: a yearly roll-forward of the taxable account (start balance, earnings, pension and SS, RMD and other transfers, living, IRMAA, taxes split into ordinary, LTCG, NIIT, and state, marginal rate, year-end).
    - Columns AD-AR: the same for Roth, Roth conversion, and IRAs.
    - Column AU/AV: average federal rate and an "after-tax" total (taxable + Roth + Roth conversion + IRAs × (1 − that year's average federal rate); in the last row it falls back to the lifetime average).
    - Columns AX-BA: check sums (should be 0 within rounding).
    - Rows 156-175: a "waterfall" that explains the ending-balance difference between plan and baseline step by step (taxable change from pension/SS income, from RMD change, from living expenses, from taxes on conversion, from IRMAA, T-IRA net withdrawals, conversion withdrawals, reduced RMD, IRA earnings, Roth earnings) and prints the conversion benefit as dollars and percent.
    None of these cells feeds back into the model. All depend on Sum_Rnd (display units).

---

## Inputs

| Input                                         | Setup cell (name)                      | Default / example              | Notes                                                                                        |
| --------------------------------------------- | -------------------------------------- | ------------------------------ | -------------------------------------------------------------------------------------------- |
| Include Roth conversions?                     | E28 (Include_Roth)                     | n                              | Plan only. Base never converts.                                                              |
| Use alternative SS benefits?                  | E29 (SS_Comparison)                    | n                              | Plan only. Base always default benefits.                                                     |
| Exclude income taxes?                         | E32 (Exclude_Taxes)                    | n                              | Both cases.                                                                                  |
| Test future tax rate changes?                 | E33 (Tax_Rates_Alt)                    | n                              | Both cases (see C7).                                                                         |
| Round results to nearest                      | I28 (Round_To)                         | 100                            | Applied at every line, not only at display.                                                  |
| Min. taxable account balance                  | I29 (Taxable_Min)                      | 10,000                         | Used only by auto-withdrawals.                                                               |
| Use auto withdrawals?                         | I30 (Automate)                         | n                              | Both cases except Roth-conversion auto draws.                                                |
| PV discount rate                              | I31 (Discount_Rate)                    | 3%                             | Nominal rate for the NPV rows.                                                               |
| Inflation                                     | F173 (Inflation)                       | 2%                             | Also used for the PV of the ending portfolio (G64:G71).                                      |
| Base IRA withdrawal adjustments               | E221, E222, E224 (tIRA_Withdr_Base1-3) | 0, 0, 0                        | + increases base withdrawals, − decreases. Must be 0 if the plan has no matching withdrawal. |
| First year, years to forecast                 | E39, E40                               | 2027, 30                       | Maximum 40 years.                                                                            |
| Heirs' tax rate                               | **Results!N193** (Tax_Est)             | 20%                            | Typed on Results, not Setup.                                                                 |
| Heirs' RMD factor                             | **Results!N195** (RMD_Est)             | 14.8                           | Typed on Results, not Setup.                                                                 |
| Heirs' return rates                           | Setup J81:J86                          | derived                        | Late-period rate or beginning rate (see rule 19).                                            |
| Taxable-account growth split (Taxable_Adj1-4) | E273:E277                              | 10,000 / 2,000 / 2,000 / 1,000 | Produces Taxable_Tax_Rate (G276) and Taxable_LTCG_Adj (F277).                                |
| Summary display units                         | Summary!W2 (Sum_Rnd)                   | 1000                           | 1000 or 100.                                                                                 |
| Stored results / storage slots                | Setup G501:J845                        | 4 slots                        | Macro-filled values only.                                                                    |

## Order of operations (per year, as it matters for outputs)

1. Start balances: year 1 comes from Setup (rounded to Round_To). Later years come from the prior year's ending balances.
2. Income and cash flows for the year: SS (with first-year months), SPIA, pensions/other, inheritances, asset sales, special expenditures, scheduled and automatic IRA/Roth withdrawals, RMDs (from the prior balance), conversions (plan only), QCDs, and contributions.
3. Earnings per account = rate × (start balance + end balance before earnings and before tax) ÷ 2, rounded to Round_To (zero if the account would end at or below zero). Allocation modes AA_Setting 1 or 2 replace this with a lookup in the rebalancing sheets.
4. Taxes from AGI, deductions, brackets (Details rows 184-241), then NIIT; tax is paid from the taxable account the same year.
5. Taxable-account net change = earnings + income deposited + withdrawals/RMDs deposited − living expenses − taxes ± events (Details rows 139, 148). End balances per account: Details rows 262-273.
6. Results reads each Details/Base row for each year; lifetime totals are plain sums; PV rows apply the NPV rule; final balances take the value in position Total_Years.
7. After the whole run, the heirs' calculation uses the final balances once.
8. Base is computed alongside with the differences in rule 2, then Results subtracts column by column.

## Candidate quirks

- **C1. Round_To is everywhere.** Parity with RPM means rounding each line item to the nearest Round_To (default $100), in the same places RPM does. Starting balances are rounded too. SPEC Q4/Q5 mention two instances. In v27, per-bracket tax amounts are rounded with **Round_To**, not with the separate `Tax_Rounding` (Tax Tables D15, default 100). Tax_Rounding only controls rounding when the bracket thresholds are inflated (it uses the smaller of Round_To and Tax_Rounding), and ED_Rounding (D16, 50) does the same for standard deduction and exemption indexing. If a user sets Round_To to 1, Q4 changes with it.
- **C2. Two different PV conventions.** Flows use Discount_Rate on nominal dollars with first-year-one-period-away timing. The ending portfolio's "current dollars" uses Inflation over Total_Years. SPEC section 3 calls the discount rate a "real" rate. RPM applies Discount_Rate to nominal flows, so a literal real rate would need a conversion (or the user would enter a nominal rate).
- **C3. "Net income after taxes" is not spendable income.** It contains account growth in IRAs and Roths and excludes the withdrawals that actually fund spending. A plan that converts more to Roth shows a different value mainly through growth and taxes. SPEC's "lifetime after-tax income" should say which definition it wants.
- **C4. Mixed sign conventions.** Plan − Base for balances and income, but Base − Plan for taxes, RMDs, heirs' benefit, and the Roth analysis rows 179-183. G371 (percent) has the opposite sign from F371 on the same row. SPEC says "plan minus baseline" for all.
- **C5. Q3 never fires in v27.** Base's Roth-conversion account is always 0 (Base F18 blank, no conversion rows), so the baseline's taxed Roth-conversion earnings (M197) is always 0.
- **C6. Heirs' calculation simplifications.** One flat divisor for all traditional balances (owner and inherited, both people); taxable heirs' tax is on one year of earnings only, not on the inherited principal; the rates used are the post-change-age rates; every step is rounded twice.
- **C7. Alternative tax rates are not isolated by Base.** The Results comments (M133, K166, I370) say alternative federal rates are compared against "default rates" in Base. But Base's bracket formulas match Details exactly and read the same Tax Tables rows, and the toggle (Setup E33) rewrites those rows. So both cases get the alternative rates, and a plan-minus-baseline comparison does not show the effect of a rate change. I found no place where Base reads unaltered rates.
- **C8. Results Base portfolio table omits IRA/Roth SPIA purchases.** Results row 209 (Base) sums Base rows 82, 83, 84, and 137 only. Row 15 (Full) also includes rows 96 and 127. If a SPIA is funded from an IRA or Roth account the Base table on Results will not reconcile with Base!E19 (C287 would show "Error"). Engine values are unaffected. Treat as a Results-sheet bug, not engine behavior.
- **C9. Comment/formula mismatch on RMD tax.** Results B183's note says "based on yearly marginal rates", but D183 and E183 use the average-rate row (Details/Base row 548). The marginal-rate row (547) is not read.
- **C10. Effective rate denominator.** Fed tax ÷ (AGI − deductions), so it includes LTCG income in the base and can go negative if that denominator is negative. The marginal rate ignores the SS tax torpedo, LTCG stacking, and NIIT.
- **C11. SS breakeven (Results rows 157-158).** E157 and E158 add the ages of all sign changes. If the cumulative difference crosses zero twice the result is the sum of two ages. If it never crosses, H130/I130 show "Same" even when the benefits differ. These only matter with SS_Comparison on.
- **C12. Averages divide by Total_Years including idle years.** E20 and E21 (and E214) divide the sum of yearly ratios by Total_Years, while years with zero start balance contribute 0.
- **C13. Negative-balance checks are start-of-year only** (eight lines) plus five final balances. Nothing flags a mid-year shortfall that is covered by next year's income. Taxable can go negative without any rule beyond the alert.
- **C14. Orphan calculation** (Results rows 419-422).

## Open questions

1. SPEC section 9 says the summary shows "ending portfolio (nominal and present value)". In RPM the PV of the ending portfolio is on Setup rows 64-71, uses Inflation, and exists only for the plan. Which should Retirement Flywheel follow (the Discount_Rate NPV used for flows, or inflation)? Should the baseline also get a PV?
2. Which definition of "lifetime after-tax income" does Retirement Flywheel want: RPM's (growth + SS + pensions − tax) or something spendable (e.g. withdrawals + income − tax)? See C3.
3. RPM computes the PV rows with NPV timing (first year discounted one period). SPEC doesn't state a timing convention. Pick end-of-year (RPM) or beginning/mid-year and document it.
4. Should Retirement Flywheel keep the heirs' tax rate and RMD divisor as scenario inputs (SPEC does) or default them from the beneficiary's age? RPM types both on the Results sheet, outside Setup.
5. Should Retirement Flywheel reproduce the base-case IRA-withdrawal adjustment (Setup E221, E222, E224)? SPEC section 9 defines baseline as "no conversions, default claiming ages" with no such adjustment.
6. C7: should Tax_Rates_Alt apply to both scenarios as in RPM, or only to the plan? SPEC doesn't mention alternate-rate toggles; the sunset schedule in SPEC section 8 would apply to both.
7. Whether the Results-sheet "Base" reconciliation bug (C8) should be reproduced. It does not affect any engine number; recommend not reproducing it.
8. I did not check the SS first-year-months, SPIA, QCD or RMD-table details beyond how they feed the outputs. Those belong to other topics.
