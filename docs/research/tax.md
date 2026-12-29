# RPM v27 taxes beyond M1: indexing, sunset, deductions, filing switch, state tax

Source: `Retiree Portfolio Model v27.0.xlsm`, read-only. Sheets used: `Tax Tables` (TT), `Details` (D; `Base` is formula-identical, spot-checked), `Setup` (S).
Cell values quoted are the cached values of the example household shipped in the file (first year 2027, you 62 / spouse 61, married, single from 2051).
"Plan year columns" are F..AS; F = first year. Round_To = S!I28 (default 100) is the master rounding unit.

## Rules

### A. Federal tax factors and indexing

1. **Tax factors are first-year inputs, not a lookup by calendar year.** The model holds one set of factors, entered by hand in TT (col F for the first year; col E is a "memo" of the prior year and is not used in any calculation I found). The factors year is TT!D9 and must equal First_Year (S!E39), or a warning appears (TT!E9, TT!E93, S!C39). So RPM cannot start a plan in a year other than the one the tables were loaded for. Updating RPM each year means retyping TT. This is the "reference data per year" idea in SPEC section 10.
2. **One user-set rate drives the federal indexing.** TT!D10 (default 3.2%, typed on TT, not on Setup; S!H268 only displays it) is the "inflation adjustment for future years". TT!C10 is the rate actually used by most federal items: it equals D10 if the Setup switch S!H267 (Esc_Fed_Ded, default "y") is "y", else 0. Setting the switch to "n" freezes the items listed in rule 3 at first-year dollars.
3. **Items indexed by C10 (so the switch turns them off):**
   - standard deduction per person (TT row 11)
   - the ordinary brackets, married (rows 112..142) and single (rows 178..208)
   - the 65+ standard-deduction additions (see rule 5)
   - the OBBB 65+ deduction, but see rule 8
4. **Rounding of each indexed item.**
   - The standard deduction is indexed year over year, each year from the previous year's *already rounded* value: `round_to_50(prev × (1+C10))`. The 50 is ED_Rounding, TT!D16, a fixed constant.
   - Ordinary and LTCG bracket tops are also chained from the previous year's rounded value: `round(prev × (1+rate) / U) × U`, with U = min(Round_To, 100) (TT!D15 "Tax_Rounding"=100; display in TT!C15). With Round_To = 100 this is $100.
   - The rounded-chain compounding drifts a little below the true compounded figure over 30 years.
   - The first plan year is not rounded: F11 = D11 as typed, and brackets are as typed.
5. **65+ standard-deduction additions are indexed a different way from the standard deduction.** The values actually used are TT rows 102/103 (married: you / spouse) and TT row 170 (single). They are `round_to_50( base × (1+C10)^(years since first year) )`, using the *first-year base amounts* D12 (married, 1,700) and D13 (single, 2,100). The year-over-year rounded chains in TT rows 12/13 are display only and drift lower. Example: in 2051 row 102 gives 3,600 and row 12 gives 3,450. The first year is the unrounded base. A person gets the addition in any year their age in that year is 65 or more (TT rows 94/95).
6. **Items NOT indexed:**
   - Social Security taxability thresholds: base 32,000 / 25,000 and additional 12,000 / 9,000 (TT C20:D21).
   - NIIT thresholds, 250,000 married and 200,000 single. They have their own escalation cell, TT!F161 (NIIT_Esc_Input), which is 0 and labelled "set to 0 for 2026+". The formulas would index NIIT if the cell were non-zero, using the same rounding.
   - NIIT rate 3.8%.
   - The SALT limit used for the NIIT allocation: Details!D296 = 10,000 constant.
   - The OBBB deduction amount (see rule 8).
7. **Items indexed by a *different* rate that ignores the escalation switch:**
   - The LTCG 0%/15% thresholds (TT rows 146/151 married, 212/217 single) are indexed by D10 directly (TT!D10 = Tax_Esc_Input), same rounding as brackets. They keep indexing even when S!H267 = "n". Federal LTCG rates (0/15/20%) are constants.
   - ACA poverty thresholds (TT rows 83-87) also use D10.
   - The Medicare premium and IRMAA tiers use the separate "Inflation" input (not my topic).
8. **OBBB 65+ deduction ("senior deduction").**
   - Inputs: amount TT!D14 = 6,000 per eligible person; phase-out threshold TT!C14 = 75,000 (times 2 for a married count); phase-out rate TT!E14 = **0**.
   - Per-year amount (TT row 14): first three plan columns F, G, H hold the phase-out formula: amount if MAGI is below the threshold, else amount reduced by rate × excess, floored at 0. With the rate at 0 there is *no* phase-out, matching SPEC section 8.
   - From the fourth plan column (I) the cell is a typed 0. Later columns just inflate that 0.
   - Eligibility: age ≥ 65 in the plan year, per person (TT row 100 married: you + spouse; TT row 168 single: you only).
   - It is subtracted in addition to either the standard or the itemized deduction (Details row 188).
   - Because the cutoff is positional, not calendar-based, the deduction runs 2027, 2028, 2029 in the shipped file.
9. **Standard vs itemized deduction.**
   - Itemized amount: S!E267 (default 25,000, in first-year dollars; 0 = use standard). It grows by S!E268 (default 5% per year, independent of the tax-factor inflation, no switch). It ends after *your age* S!E269 (default 68). Help text calls it a "year", but the formula compares your age (TT row 94). Blank end age (0) means itemize for the whole plan. S!F269 displays the equivalent year.
   - Used amount (TT row 106 married, row 173 single): **if the itemized figure is > 0 it is used outright, with no comparison to the standard deduction.** After the end age the deduction becomes standard + the 65+ additions. The 65+ additions are *not* added while itemizing.
   - Rounding: itemized rounds to 50 in TT, then Details row 189 rounds the final total to Round_To.
   - The itemized series is unchanged by the switch to single (the same amount continues), and Exemptions do not apply to it.
10. **Personal exemptions: effectively none.** There is no dollar exemption in the federal calc (TT memo row 22 shows 0 since 2018). The "Exemptions" inputs (S!AC262 additional count, AC263 start age, AC264 end age, labelled "stored for future use", all blank) only change TT row 99 (married filing count 2 → 2 + Add in the age window). That count multiplies the standard deduction (TT row 101 = per-person standard deduction × count) and the OBBB phase-out threshold. The single path (TT row 167) is display only, so for single filers the inputs do nothing. Itemizers are unaffected.
11. **Married vs single tables and the switch year.**
    - Married-only (S!E262 = "m") plans use the married tables until the *Single rate start year* S!E263, then every federal table switches to the single column set for that year and after: ordinary brackets, LTCG thresholds, NIIT threshold, the standard/itemized selection (TT rows 106 vs 173), OBBB (rows 100 vs 168), the SS base amounts, and the state exemption count.
    - S!E263 is: blank for single; else the override year S!E264 if > 0; else the year in which your age equals *Your end age + 1* (S!F41) if set; else the year in which spouse age equals *spouse end age + 1* (S!F42); else blank (never).
    - Both end ages set is flagged an error (S!F43). With no end ages and no override, married forever.
    - The test inside formulas is `year < start` = married (calendar year, Details row 7), start blank = married.
    - A single-filer plan (S!E262 = "s") uses the single tables everywhere from year 1.
12. **Marginal and average rate definitions (Details rows 215-216).**
    - Average = (ordinary tax + LTCG tax + NIIT, i.e. row 214) ÷ (AGI − total deductions), i.e. ÷ taxable income including LTCG. It is zero when *ordinary* taxable income (row 192) is zero, even if LTCG tax or NIIT is positive. It is federal only (no state). Lifetime figure E215 uses the totals.
    - Marginal = the rate of the highest ordinary bracket that has a non-zero tax after per-bracket rounding. It does not reflect LTCG stacking, NIIT, the SS "torpedo" or IRMAA. A bracket whose rounded tax is 0 is skipped, so being a few hundred dollars into the 12% bracket can still show 10%.
    - Results!F27 prints "average-marginal" as one string.

### B. Federal tax calculation in the year

13. **Ordinary taxable income** (Details F192) = AGI (row 184) − total deductions (row 190, a negative number) − total LTCG (row 207), floored at 0. The floor means excess deductions never reduce LTCG (see quirks).
14. **Ordinary tax** = sum of seven bracket rows (194-200). Each bracket's tax is rounded to Round_To (100) *before* summing (SPEC Q4). With Exclude_Taxes (S!E32) = "y" each row is 0.
15. **LTCG** (rows 205-210, 585-603). LTCG amount = the taxable-account LTCG share (S!F277, 2-decimal share, default 0.13) × (taxable-account earnings less tax-exempt earnings), rounded to Round_To (SPEC Q5), plus user-input LTCG (Details row 206). It is carved out of the ordinary base and taxed with the IRS qualified-dividend/cap-gain worksheet logic: 0% up to the threshold, 15% up to the upper threshold, 20% above, stacked on ordinary taxable income. The 15% tax is rounded to Round_To; the 20% tax is not rounded. Married vs single thresholds follow the switch year.
16. **NIIT** (rows 290-303).
    - Net investment income = money-market interest (row 450) + net taxable-account earnings after the non-taxable portion (rows 169+170+171) + SPIA annuity income (row 173) + user LTCG (row 206), less an allocated state-tax deduction.
    - State-tax allocation (row 296): only if itemizing (TT row 105 or 172 non-zero); equal to state tax × NII ÷ AGI, capped at 10,000.
    - Threshold test uses plain AGI (row 184) against 250,000 / 200,000 (married until the switch year). Tax = 3.8% × min(NII, AGI − threshold) + user adjustment (row 301), rounded to Round_To.
    - Total federal tax (row 214) = ordinary + LTCG + NIIT.
    - Rows 585-614 also compute a "line 25 = smaller of worksheet tax or bracket tax" figure in row 305, but nothing reads row 305 (only its sum cell). It is a memo.
17. **Social Security taxation** (rows 151-166, 183).
    - Provisional income = ½ × benefits + (income before taxable SS, incl. tax-exempt earnings added back).
    - Standard Pub. 915 85% worksheet with base amounts 32,000 / 25,000 and additional bands 12,000 / 9,000 (married until the switch year, else single).
    - Benefits are 0%-taxed from year S!E135 (SS_NoTax, "year Federal taxes on SS are 0%"; blank = never) onward (row 183). State tax uses the same row 183.
18. **"Tax-law change / sunset" option** ("Test future tax rate changes?", S!E33, default "n"; S!E314 shows using/not using).
    - It only replaces the *seven ordinary rates* (not bracket tops, deductions, LTCG rates, NIIT, or SS thresholds). Rates in S!E318:E324 (married) and S!H318:H324 (single) are the "new" rates (file values: married 15/20/30/33/38/40/45%, single 14/19/29/32/37/39/44%, apparently "tax increase" examples).
    - Each takes effect in the plan year equal to the Change Year (S!F318 married, S!I318 single; rows below link to the first cell; file value 2025) and *persists* every later year (TT row 113 etc. carry forward the previous column).
    - The first plan-year column never takes the new rate (it has typed values). The change year must be after the first year or nothing happens; the shipped 2025 is inert. The help text says it must be greater than the start year.
    - It applies to both Details and Base (they share TT), so the baseline is also affected.
    - Rate-change years are matched per bracket; they can be edited individually since rows 319..324 are formulas pointing at row 318.
    - There is no itemized-deduction or standard-deduction "law change" option.

### C. State tax

19. **Two states, moving by age.** "Current state" and "Future state" inputs sit side by side (cols E and G in S rows 283-301). The move happens in the plan year when *your age* (Details row 4) reaches S!H283 (State_Move_Age); S!H284 displays the year. Blank or 0 = no move. SPEC says "move in a given year"; RPM keys on age (the error text S!I284 says "year" but the formulas compare age).
20. **Method choice is global, not per-state.**
    - S!E281 (State_Method) is "percent" or "bracket" (default "bracket" in the file) and applies to both states.
    - Percent method: rate S!E283 / S!G283 (the two states) × a base chosen per state by S!E292 / S!G292: "a" = state AGI (default), anything else = state taxable income.
    - Bracket method: three brackets per state (S!E299:F301 and G299:H301): rates per bracket, plus upper limits for brackets 1 and 2; bracket 3 is open. **One bracket table for both filing statuses**; the table does not change at the single switch. Each bracket's tax is rounded to Round_To.
21. **State AGI** (Details rows 219-226) = federal income before taxable SS, minus Pension 1 and minus all IRA-type lines (IRA withdrawals, RMDs, inherited IRA withdrawals/RMDs, QCD, Roth conversions), then adding back:
    - Social Security: federal taxable SS (row 183) if S!E286 / G286 = "y", else 0. All-or-nothing, no state-specific partial taxation.
    - Pension 1: S!E287 / G287 fraction (default 1 / 0.5). Pension 2 and other income streams are always fully included, no switch.
    - IRA withdrawals + RMD + QCD (net) + Roth conversions: S!E290 / G290 fraction (default 1 / 1).
    - Federal tax-exempt interest: S!E289 / G289 fraction of the tax-exempt earnings *in the taxable account only* (row 170).
    - Plus a user adjustment (Details row 225, S!H281 shows total).
    - The LTCG switch S!E288 / G288 has no effect (see quirks).
22. **State deductions and exemptions** (TT rows 231-244, Details 229-232).
    - Count (TT row 231): 2 married, 1 single/after the switch year, 0 after the horizon.
    - Personal exemption S!E297 / G297 and standard deduction S!E296 / G296 are *per person*, times the count. The help says exemptions only; the standard deduction is scaled by the count too.
    - Deduction choice S!E295 / G295 "i" = use the federal itemized amount, anything else = state standard deduction. If "i", then after the itemized end age the state standard deduction is used instead.
    - State taxable income = max(state AGI − chosen deduction − exemptions, 0).
23. **State escalation** (S!E291 / G291, default 2% each). It applies to the exemption, standard deduction (rounded to 50, chained, and rescaled by the change in count at the switch year so it halves), and the bracket tops (rounded to min(Round_To,100), chained). Bracket rates are flat. Each state's escalation runs from year 1 for both states. Itemized deductions use S!E268, not this rate. The Esc_Fed_Ded switch does not affect state escalation.
24. **State tax paid** (Details row 241) = bracket total (row 237, floored at 0) or percent amount (row 239), by S!E281; both zero when Exclude_Taxes = "y". State tax is added to federal tax in the year's expenses (Details F145 = F214 + F241).

## Inputs (Setup cell, default in the shipped file)

| Input                                                                           | Cell                                                                        | Default                                                                     |
| ------------------------------------------------------------------------------- | --------------------------------------------------------------------------- | --------------------------------------------------------------------------- |
| Filing status m/s                                                               | S!E262                                                                      | m                                                                           |
| Single-rate start (calc) / override year                                        | S!E263 / S!E264                                                             | formula (2051 here) / blank                                                 |
| Itemized: first-year amount / yearly change / end age                           | S!E267 / E268 / E269                                                        | 25,000 / 5% / 68                                                            |
| Escalate federal factors?                                                       | S!H267                                                                      | y                                                                           |
| Tax-factor inflation rate                                                       | TT!D10 (not Setup)                                                          | 3.2%                                                                        |
| First-year federal factors (std deduction, 65+ additions, brackets, LTCG, NIIT) | TT!D11:D13, F-col rows 112-226                                              | 2027 file values                                                            |
| OBBB amount / threshold / phase-out rate                                        | TT!D14 / C14 / E14                                                          | 6,000 / 75,000 / 0                                                          |
| NIIT escalation                                                                 | TT!F161                                                                     | 0                                                                           |
| Round results to                                                                | S!I28                                                                       | 100                                                                         |
| Extra exemption count / start age / end age                                     | S!AC262 / AC263 / AC264                                                     | blank                                                                       |
| Exclude income taxes?                                                           | S!E32                                                                       | n                                                                           |
| Test future tax rate changes?                                                   | S!E33                                                                       | n                                                                           |
| New ordinary rates, married / single; change year (married / single)            | S!E318:E324 / H318:H324; S!F318 / I318                                      | listed in rule 18; 2025                                                     |
| Year federal tax on SS ends                                                     | S!E135                                                                      | blank                                                                       |
| State method (bracket/percent)                                                  | S!E281                                                                      | bracket                                                                     |
| Percent rate, state 1 / 2; move age                                             | S!E283 / G283; H283                                                         | 1% / 2%; 84                                                                 |
| SS taxed? (y/n)                                                                 | S!E286 / G286                                                               | n / y                                                                       |
| Pension 1 / LTCG / tax-exempt / IRA inclusion fractions                         | S!E287:E290; G287:G290                                                      | 1,0.5,1,1 / 0.5,0,0,1                                                       |
| State escalation                                                                | S!E291 / G291                                                               | 2% / 2%                                                                     |
| Percent base (a = AGI)                                                          | S!E292 / G292                                                               | a / a                                                                       |
| State deduction i/s; standard deduction; personal exemption                     | S!E295:E297; G295:G297                                                      | i,5,000,2,000 / s,6,000,4,000                                               |
| State brackets (rate, limit)                                                    | S!E299:F301; G299:H301                                                      | 2% to 10,000, 3% to 30,000, 4% above / 5% to 25,000, 7% to 80,000, 8% above |
| User adjustments (Details sheet input rows)                                     | Details rows 181 (AGI), 206 (LTCG), 225 (state AGI), 283 (MAGI), 301 (NIIT) | blank                                                                       |

## Order of operations within a plan year (Details, same for Base)

1. Income rows 169-181: taxable-account earnings, less tax-exempt earnings, less the non-taxable (deferred) share, other income, SPIA, IRA withdrawals/RMDs, inherited IRA, QCD, Roth conversions, user adjustment. Plus user LTCG (row 206) → row 182. Taxable-account earnings (row 28) use the start/end average and exclude the year's taxes, so tax does not feed its own year's earnings.
2. Social Security taxation (rows 151-165) using row 182 plus tax-exempt earnings → row 183 (zeroed from the SS_NoTax year) → AGI (row 184).
3. Deductions (rows 188-190): OBBB (married: both spouses by age; single: you only), then itemized if > 0 else standard + 65+ additions, all rounded to Round_To. Married or single set by the switch year.
4. LTCG (row 205/207), ordinary taxable income (row 192).
5. Ordinary tax by bracket (194-200, each rounded), LTCG tax (worksheet rows 585-603 → 208, 209), NIIT (290-303 → 212). Federal tax (214), average and marginal rate (215, 216).
6. State AGI, deductions, exemptions, bracket or percent tax (219-241). Uses the same year's federal numbers; no separate state circularity.
7. Total taxes (federal + state) become a year-end expense (F145), reducing the taxable account in F148.

Timing: all taxes are for the calendar plan year and paid within it; no estimated-tax lag. The OBBB deduction's phase-out test uses the same year's MAGI (Details row 284) but is disabled by the 0 rate. IRMAA uses MAGI from two years earlier (not my topic).

## Candidate quirks (RPM does X; law/first principles say Y)

- **Q-T1. SPEC Q1 does not match what I read.** SPEC says a couple stays on the married deduction schedule for the whole plan. In the workbook, from the Single rate start year (S!E263), Details F188/F189 switch to the single rows (TT 168/173) with the single standard deduction and single 65+ addition. Cached values confirm it: total deduction falls from 75,700 (2050) to 39,900 (2051). So either Q1 describes a different configuration (override year, Setup combination) or it needs re-checking against the oracle. What I did find is the narrower issue in Q-T2.
- **Q-T2. Survivor's 65+ test uses *your* age only.** On the single path (TT rows 168 and 170) eligibility for the 65+ addition and the OBBB deduction tests only "your" age (row 94). If you are the one who dies first, the survivor (spouse) is judged by the dead person's notional age; if the spouse dies, it works. The single 65+ addition also keeps being awarded for the dead person's age. Law: test the survivor's own age.
- **Q-T3. OBBB deduction is positional, one year too long.** Years with 6,000 are the first three plan columns (2027, 2028, 2029 as shipped). Law: tax years 2025-2028. A different First_Year shifts the window. The cutoff is a typed 0 in the fourth column (TT!I14). The phase-out machinery exists but its rate is 0 (law: 6% over 75,000 / 150,000 MAGI), so a user cannot get the real phase-out without editing TT!E14.
- **Q-T4. Itemized is used even when smaller than standard.** TT rows 106/173 pick itemized whenever the amount is > 0. Law: take the larger.
- **Q-T5. Itemized end is an age, escalates at its own 5% rate.** Not tied to the tax-factor inflation. A blank end age means itemize through the horizon. State "i" mode then adds state standard deduction every year (TT row 237: itemized + standard when your age is greater than End_Itemized = 0, always true). So with itemizing configured to run the whole plan and State deduction "i", the state deduction is itemized *plus* standard. Probable bug.
- **Q-T6. Future-state deduction reads the current state's choice.** TT row 244 tests `State_Deduct`, not `State2_Deduct`. In the cached example State 2 is set to "s" (standard) yet row 244 computes itemized.
- **Q-T7. Escalation switch is only partial.** S!H267 = "n" freezes the standard deduction, 65+ additions, and ordinary brackets only. LTCG thresholds and ACA poverty levels still index at TT!D10, state figures still index at State_Esc, and itemized still grows at S!E268. Details labels "Escalation turned off" on the state rows (D231, D233) are misleading.
- **Q-T8. State LTCG switch is dead.** Details row 222 computes `CapGain_State × LTCG` but nothing reads it (state AGI row 226 omits it). LTCG is fully in state AGI through row 219 regardless of S!E288 / G288. The Setup help does not mention an LTCG switch either.
- **Q-T9. Pension 2 and other income have no state switch.** Only Pension 1 is adjustable. Tax-exempt interest switch covers only taxable-account tax-exempt earnings.
- **Q-T10. Exclude_Taxes does not exclude LTCG tax or NIIT.** The "y" setting zeroes ordinary and state tax rows only. Rows 600, 603, and 303 have no Exclude test.
- **Q-T11. NIIT double counts money-market interest.** Row 291 adds all money-market earnings (row 450) while row 292 (net taxable-account earnings after the deferred share) already contains the distributed share of those same earnings. Small amounts in the example (100 + 1,600).
- **Q-T12 (not a quirk, implementation note).** Ordinary taxable income (row 192) subtracts LTCG before flooring at 0, but the LTCG worksheet (rows 585-603) stacks LTCG on total taxable income (AGI less deductions, floored at 0, row 585). So unused deductions do shelter LTCG, as in law. Follow row 585 for the LTCG split and row 192 for the ordinary brackets.
- **Q-T13. 65+ addition indexing is inconsistent.** Closed-form vs stepwise-rounded chain (rule 5). Drift is ~150 per person per year by 2051.
- **Q-T14. Average rate = 0 whenever ordinary taxable income is 0** even with LTCG tax or NIIT due; denominator is taxable income, not AGI or total income.
- **Q-T15. Exemptions input multiplies the standard deduction** (married only, via TT row 99), not an exemption amount; no effect for single filers. Law: personal exemptions are 0 under current law.
- **Q-T16. State brackets and filing status.** One bracket table for married and single; it is not halved at the switch year (only exemptions and standard deduction halve). Not wrong in RPM's terms, but a surviving filer sees joint-size brackets.
- **Q-T17. Move age 0 vs blank.** Rows 234-236 test `State_Move_Age=""`, rows 220-231 test `=0`. A typed 0 (not blank) uses state-2 brackets from year 1 but state-1 deductions/exemptions.
- **Q-T18. Tax-law change option is rates-only and the shipped change year (2025) is before the start year**, so turning the option on does nothing until a later year is entered.
- **Q-T19. NIIT SALT allocation** uses a fixed 10,000 cap (law: 40,000 for 2025-2029 under OBBBA, phasing back to 10,000) and the allocation applies only when itemizing. Minor.
- **Q-T20. Rounding of SS worksheet lines** (rows 152, 162, 164, 165) rounds to Round_To at each line, which is not in Pub. 915.

## Open questions

1. SPEC Q1 versus this report (Q-T1/T2): which exact configuration produced the married-deduction-after-death result in the oracle? I could not open the oracle.
2. Is the OBBB deduction expected to end after 2028 (law) or follow RPM's positional window (2029 for First_Year 2027)? SPEC section 8 says 2025-2028; RPM gives one more year (Q-T3). Decide whether this is a "known data difference" (like D1) or a quirk.
3. Should Retirement Flywheel keep the "first-year inputs plus escalation" model (rule 1, reference data per year in SPEC section 10 instead)? RPM's index of ordinary brackets uses a chained, rounded value; Retirement Flywheel should say how it indexes after the last published year (chained rounded vs closed-form), since parity depends on it.
4. State move: by age (RPM) or by year (SPEC)? Per-state vs global method (rule 20)?
5. Does the SPEC want itemized-vs-standard to be "larger of" (law) or "itemized if entered" (RPM, Q-T4)?
6. State escalation applies to the second state from year 1 (rule 23); confirm this is intended parity.
7. I did not trace the Roth-conversion account, SS benefit amounts, IRMAA, ACA or RMD logic (other topics). Row references to those are only where they feed tax rows. One related thing I noticed: with SS_NoTax set, ACA MAGI (Details row 285) adds back only the part of benefits that was never taxable (row 281 uses the pre-cutoff taxable amount), so MAGI is understated in those years. Belongs to the ACA topic.
