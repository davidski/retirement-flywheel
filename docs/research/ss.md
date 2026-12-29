# RPM v27 behavior: Social Security, pensions, other income

Source: Retiree Portfolio Model v27.0.xlsm (read-only). Sheets used: Setup (inputs, hidden SS calc block AB123:AJ210), Details (plan), Base (baseline), Tax Tables (rows 19-22).
"You" = the Setup "Your age" person (E41). "Spouse" = E42. Dollar amounts are rounded to the Setup "round results to nearest" cell (I28, value 100) at almost every step.
Cell references are for checking only. Details and Base use the same layout. Each row has identical logic in every year column G..AS (I checked for rows 39-70 and 151-184). Column F (the first plan year) is a different formula on most rows.
Nothing was recalculated. Cached values quoted below are the ones stored in the file (example data, Auto spousal = n, alternative SS = n).

## Rules

### A. Social Security benefit at claiming

1. **What the user enters.** For each person: an annual benefit in today's dollars, an FRA of 66 or 67, a start (claiming) age, and months of benefit in the first year (Setup E127:J128).
   - The amount is the PIA, meaning the benefit at FRA in first-plan-year dollars. It is not the benefit at claiming.
   - Only FRA 66 and FRA 67 exist. Any value other than 66 uses the 67 factors. FRA months are not supported (Setup help M129:M131).
2. **Age-based factor.** RPM looks up a factor by whole start age (62 to 70) in a fixed table at Setup AB173:AG181. It is not a monthly formula.
   - FRA 66: 62 = .75, 63 = .80, 64 = .867, 65 = .933, 66 = 1, 67 = 1.08, 68 = 1.16, 69 = 1.24, 70 = 1.32.
   - FRA 67: 62 = .70, 63 = .75, 64 = .80, 65 = .867, 66 = .933, 67 = 1, 68 = 1.08, 69 = 1.16, 70 = 1.24.
   - The lookup matches down to the nearest listed age, so a fractional start age is floored.
   - Start age above 70 uses the age-70 factor. Start age below 62 gets no adjustment (factor 1). The only check for age above 70 is an error shown when "benefits started" is n (G135).
3. **COLA before claiming.** Starting benefit = PIA x (1 + SS COLA)^(start age - current age) x factor (Setup AC132/AC134/AC135 for You, AD for Spouse).
   - Current age is the age in the first plan year, so COLA is credited from the first plan year, not from age 62.
   - Check from the file: You has PIA 30,000, age 62, start 70, COLA 2%. That gives 30,000 x 1.02^8 x 1.32 = 46,397.7, shown as 46,400 (I127). Spouse has 20,000, age 61, start 66: 20,000 x 1.02^5 = 22,081.6, shown as 22,100 (I128).
4. **Benefits already started.** If "Benefits have started" = y (E130) and a person's start age equals their current age, the entered amount is used as is. No COLA exponent and no factor are applied.
   - The check is per person. A not-yet-started person still gets the normal calculation.
   - The error text (B129) only fires if neither person's start age equals their age.
5. **Additional benefits** (Setup E132:H133, "for benefits not in model"). Optional extra stream per person with an amount, start age, and end age.
   - The amount is in today's dollars and is COLA'd to the start age, with no early/late factor (AG135/AH135).
   - It pays from the start age through the end age inclusive, then stops. The end age is in that person's own age scale (Details rows 42 and 53).
   - It has no survivor logic and is not touched by the across-the-board cut.
6. **Annual path.** The first year is the starting benefit. Each later year is last year's rounded benefit x (1 + COLA). COLA applies for the full year from Jan 1. Each year is rounded to I28 before the next year is computed (Details rows 39 and 50, columns G onward).
7. **First-year months** (J127/J128, default 12). In the start year only, the sum of the benefit actually used plus the additional benefit is multiplied by months/12 (Details rows 43 and 54).
   - The following year grows from the full, unprorated annual amount.
   - The proration is keyed to the year the self benefit starts. Claiming month is otherwise not modeled: early and late factors use whole ages only.
8. **Across-the-board cut** (Setup E134 percent, F134 calendar year; file value 17% in 2035).
   - It applies to both people's self and spousal benefit rows.
   - In the cut year, that year's value (prior year x COLA, plus any newly starting amount) is multiplied by (1 - cut). Later years grow from the reduced base, so the cut is permanent.
   - The first-plan-year column has no cut term.
   - Percent = 0 or year = 0 means not used (G134).
   - Check from the file: You starts in 2035 (the cut year). The 46,400 start becomes 38,500. Spouse's 2034 value of 23,000 becomes 19,500 in 2035.
9. **Spousal benefits are optional** (Automatic spousal E131, default n). With n, only self benefits are used. Spousal rows are still computed but row 41 (You) and row 52 (Spouse) pick the self row.
   - With y, a person's spousal amount is half the other person's PIA, COLA'd to that person's start age.
   - If that person starts before their own FRA, the spousal amount is reduced to 65%-100% of the half-PIA. For FRA 66 the steps are 70%, 75%, 83.3%, 91.7%, 100% at ages 62-66. Spousal gets no delayed credits.
   - The spousal amount replaces the person's own benefit. It is not own plus excess.
   - Row 41/52 use the larger of the self and spousal rows, but only when that person's flag (L127 for You, L128 for Spouse) says "spousal". The flag is "self" when the own calculated benefit >= the spousal amount.
   - A separate flag (AF136) decides who is the spousal recipient. Spouse is the recipient if half of Your PIA > Spouse's PIA. You is the recipient if Your start year >= Spouse's start year and half of Spouse's PIA > Your PIA. Otherwise none.
   - That flag drives the "benefit at claiming" figures I127/I128, which feed the survivor logic (rule 11).
10. **Spousal timing.** The spousal row starts at the recipient's own start age. The model does not check that the worker has claimed. Setup G136 flags an Auto spousal start age under 62 as an error.

### B. Death and survivor benefits (SS)

11. **The smaller benefit stops, the larger continues.** Death ages are Setup F41 (You) and F42 (Spouse). Only one may be filled in (F43 error).
    - Each person has an end age (H127 for You, H128 for Spouse). It is "--", meaning no end, unless a death age is entered.
    - The two "benefit at claiming" amounts (I127 You, I128 Spouse) are compared. These are the starting benefit in the dollars of each person's own start year, with the spousal amount substituted if flagged (rule 9).
    - If You's death age is entered and Your amount >= Spouse's, Spouse's own benefit ends after Your death year. Your row keeps paying and is the survivor's benefit.
    - If Spouse's death age is entered and Spouse's amount >= Your amount, Your own benefit ends. Spouse's row keeps paying.
    - If the person who dies has the smaller amount, the survivor's own larger benefit simply continues and the deceased's stream ends.
    - Ties: the benefit of the person who dies is the one that continues, and the survivor's own stream ends.
    - Check from the file: You die at 85 and Your amount is larger. Spouse's own benefit stops after Your age 85 (year 2050). From 2051 only Your benefit is paid (row 61 shows 52,900 in 2051, which is Your benefit after the cut and COLA).
12. **End timing.** An end age is the last age paid, inclusive. The "You" row compares Spouse's age to its end age, and the "Spouse" row compares Your age. A death age is converted to the other person's age scale (H127/H128).
13. **Survivor amount.** The survivor receives the deceased's full benefit row as it would have run, including COLA and the cut. There is no widow(er) reduction and no separate survivor formula.
    - Single person (Spouse age blank): no death modeling. A death age with no spouse is an error (C41).
14. **Filing-status switch.** The year after the first death is when taxes switch to single (Setup E263 is derived from the death ages; override at E264). That switch also changes the SS taxation thresholds (rule 18).

### C. Alternative SS comparison

15. **How the comparison works.** "Use alternative SS benefits?" (E29, value n) swaps the Details plan (the "Full" case) to a second, independent set of SS inputs (Setup E138:J145).
    - Alternative inputs: PIA, start age, months, COLA, started flag, auto spousal, additional benefits, cut percent, and year.
    - FRA cells F138/F139 are formulas that copy the default FRAs, so they cannot differ.
    - Base always uses the default benefits (Base rows 49 and 60 point at the default totals). Details rows 49 and 60 switch to the alternative when E29 = y. So the comparison is "Base = default SS, Full = alternative SS", alongside the Roth conversion switch (E28).
    - Death ages and the "federal tax on SS ends" year (E146 simply shows E135) are shared with the default.
    - Alternative benefit rows are Details 44-48 and 55-59, with the same logic as rule 6 using the alternative inputs.

### D. Federal tax on Social Security

16. **The calculation** follows the Pub. 915 / Form 1040 worksheet in Details rows 151-165 (same in Base).
    - Line 1 is total SS (row 61). Line 2 is half of it. Line 3 is the income before taxable SS (row 182) plus tax-exempt interest from the taxable account (row 170 is negative, and it is subtracted to add it back).
    - The worksheet's separate tax-exempt interest line is therefore folded into line 3. Line 5 is line 2 + line 3.
    - Line 8 is the base amount (32,000 married, 25,000 single). Line 10 is the additional amount (12,000 married, 9,000 single).
    - Then the standard worksheet: the 50% tier is capped at half of the lesser of (line 5 - base) and the additional amount. The 85% tier applies to the excess. The result is capped at 85% of total SS.
    - Rounding: lines 2, 15, 17, and 18 are rounded to I28. The others are not.
    - Check from the file: in 2032 SS is 22,100, line 3 is 72,800, line 5 is 83,900, and the taxable amount is 18,800 (the 85% cap).
17. **Thresholds are not indexed.** Base and additional amounts are constants at Tax Tables C20:D21. Rows 155 and 157 refer to those fixed cells, so they never escalate. This matches the law.
18. **Married vs single thresholds.** The married thresholds apply while Filing status = m and the year is before the single-rate start year (or there is no start year). Otherwise the single thresholds apply. Years past the plan horizon get a zero base amount (row 278 flag).
19. **Year federal tax on SS ends** (Setup E135 "Year Federal taxes on SS are 0%", blank). If a year is entered, taxable SS is zero in that year and every later year (Details row 183).
    - The row 165 calculation still runs, so the "percent of SS benefits taxed" row 166 does not show the zero.
    - Row 183 feeds AGI (row 184) and the state SS base. It does not change the SS cash received.
20. **State.** State taxation of SS is a y/n per state (E286, and G286 for the post-move state). It uses the federal taxable SS from row 183 (Details row 220).
    - Only Pension 1 can be partly excluded from state tax (E287/G287, 0%-100%). Pension 2 and the two other-income lines are fully in state AGI (Details rows 219 and 221).

### E. Pensions and other income

21. **Four streams.** Setup rows 119-122: Pension 1, Pension 2, Other income 1, Other income 2. Each has an annual amount, a yearly change, a start age, and an end age, all in Your age (columns E, F, G, H).
    - The model treats all four identically, except for the state exclusion that exists for Pension 1 only (rule 20).
    - There is no earned-income input separate from "Other income". Setup M119 says wages and similar income go in these lines.
22. **Start and amount.** In the start year the stream pays exactly the entered amount, with no escalation from today to the start age. If the start age is at or before Your current age, the stream pays the entered amount in the first plan year.
    - A start age is required for Pension 1 and Other income 1 (G123 error).
    - Leaving start blank on Pension 2 or Other income 2 means pay from year 1.
23. **Later years.** Each year is last year's rounded amount x (1 + yearly change). The change can be negative.
    - Check from the file: Pension 1 starts at 8,000 with 3%. The path is 8,000, 8,200, 8,400, 8,700, 9,000. Rounding to 100 each year makes this drift from a true compound path.
24. **End.** The stream pays through the end age inclusive. Blank end = runs to the model end. Once a stream reaches 0 (for example because it rounds to 0), it stays 0, because the formula continues only when last year's amount is positive.
25. **Death does not affect these streams.** They depend on Your age only and end only at their own end age or the model end (the model-end age, G41, not the death age H41). There is no survivor percentage and no spouse-age option.
    - The spec's "survivor percentage" does not exist in RPM v27. A user would have to shorten the end age and add a second stream by hand.
26. **Tax and cash treatment.**
    - All four streams are 100% ordinary federal income (Details row 172, from row 70). They also enter provisional income for SS taxation (rule 16).
    - They flow into the taxable account as cash (row 139) and are inside the half-year earnings average (row 319).
    - Not modeled: payroll tax, the SS earnings test, contribution eligibility, non-taxable income streams (use the user AGI adjustment row 181 instead).

## Inputs (Setup cell, value in the file)

| Input                                                                  | Cell             | In file                                                                            |
| ---------------------------------------------------------------------- | ---------------- | ---------------------------------------------------------------------------------- |
| First plan year / years                                                | E39 / E40        | 2027 / 30                                                                          |
| Your age / Spouse age                                                  | E41 / E42        | 62 / 61                                                                            |
| Your / Spouse death age                                                | F41 / F42        | 85 / blank                                                                         |
| Round results to                                                       | I28              | 100                                                                                |
| Use alternative SS                                                     | E29              | n                                                                                  |
| PIA You / Spouse                                                       | E127 / E128      | 30,000 / 20,000                                                                    |
| FRA You / Spouse                                                       | F127 / F128      | 66 / 66                                                                            |
| Start age You / Spouse                                                 | G127 / G128      | 70 / 66                                                                            |
| First-year months                                                      | J127 / J128      | 12 / 12                                                                            |
| SS COLA                                                                | E129             | 2%                                                                                 |
| Benefits have started                                                  | E130             | n                                                                                  |
| Automatic spousal                                                      | E131             | n                                                                                  |
| Additional benefits amount (You / Spouse), start, end                  | E132:H133        | blank                                                                              |
| Reduction of future benefits (percent, year)                           | E134, F134       | 17%, 2035                                                                          |
| Year federal tax on SS is 0%                                           | E135             | blank                                                                              |
| Alternative: PIA, FRA, start, months, COLA, started, auto spousal, cut | E138:J145        | 30,000 / 20,000; 66 / 66 (copies); 62 / 62; 12 / 12; 2%; n; n; 21% in 2033         |
| Alternative additional benefit (You)                                   | E143, G143, H143 | 5,000, ages 62-69                                                                  |
| Pension 1 / 2, Other 1 / 2: amount, change, start, end                 | E119:H122        | 8,000, 3%, 50, blank / 2,000, 0%, 50, 85 / 10,000, 4%, 50, 70 / 15,000, 0%, 63, 63 |
| State taxes SS (current, future)                                       | E286, G286       | n, y                                                                               |
| Pension 1 state inclusion (current, future)                            | E287, G287       | 100%, 50%                                                                          |
| Override single-rate start year                                        | E264             | blank                                                                              |

Notes: the values are the workbook's example data, not hard defaults. Fixed constants: Tax Tables C20:D21 (32,000 / 25,000 base; 12,000 / 9,000 additional).

## Order of operations (per plan year)

1. Ages are Your age (Details row 4, first year = E41) and Spouse age (row 5).
2. SS rows come from inputs only, with no dependence on balances or taxes.
   - For each person: self benefit (row 39 / 50), spousal (40 / 51), "using" (41 / 52), additional (42 / 53), then the first-year months factor (43 / 54). Person totals are rows 49 and 60, and the total is row 61.
   - Within a year: previous value x COLA (if still within the end age and the previous value was positive), plus a newly starting amount, then the cut multiplier, then rounding.
3. Pensions and other income (rows 66-70) also come from inputs only.
4. Income before taxable SS (row 182) is built from taxable-account earnings (which depend on balances, so on circular taxes), SPIA, other income, IRA flows, QCDs, conversions, and user adjustments.
5. The Pub. 915 worksheet (rows 151-165) uses rows 61 and 182 and the filing status. Taxable SS is zeroed from the "tax ends" year (row 183). AGI is row 182 + row 183.
6. Deductions, ordinary brackets, LTCG, and NIIT follow (other topics). State tax uses rows 219-226.
7. Cash: SS, SPIA and other income go into the taxable account (row 139), net of living expenses and income taxes.
8. SS and other-income cash is inside the half-year average used for taxable-account earnings (row 319), so it earns half a year of return.

## Candidate quirks (RPM vs law / first principles)

- **S1. Cut misses later starters.** The cut multiplies the running benefit in the cut year only. A benefit that starts after the cut year is never reduced. The cut is also not applied to the first plan year column or to "additional" benefits. Law: all benefits are cut.
- **S2. FRA-67 dollar table is wrong but unused.** The displayed dollar table (Setup AC173:AE181 and AC200:AE208) applies the age factor on top of a value that is already reduced, at ages 62-65 with FRA 67. In the alternative block, the Spouse column also uses You's factor column (AD200:AD204), and AD204 uses a spousal factor. I found no formula that reads these dollar cells. The model reads the factor columns directly, so there is no effect on results.
- **S3. Rounded factors.** The table uses .867 and .933 (and spousal .417 and .458) instead of 86.67% and 93.33%. The error is up to about 0.04%.
- **S4. Start age outside 62-70.** A start age under 62 gets no reduction (treated like FRA). A start age over 70 gets the age-70 factor only. Fractions are floored.
- **S5. Spousal benefit replaces own benefit.** Law is own benefit (reduced) plus excess spousal (reduced). RPM uses half the other person's PIA x the spousal factor as the total. With own PIA positive and early claiming, RPM understates. Example: own PIA 10k, other 30k, FRA 66, claim at 62. Law: 10k x .75 + 5k x .70 = 11,000. RPM: 15k x .70 = 10,500.
- **S6. Inconsistent spousal flags.** The "benefit at claiming" used by the survivor rule (I127/I128) follows the PIA-based flag AF136. The "using" choice follows a comparison of the computed amounts (L127/L128). They can disagree, for example when delayed credits make own > spousal. The survivor test then uses the smaller spousal figure while the plan pays the larger own figure.
- **S7. Asymmetric spousal rule.** The "You" recipient requires Your start year >= Spouse's start year. The "Spouse" recipient has no such check. The warning for this (F130) compares a calendar year to an age (FRA), so it can never fire.
- **S8. Mixed FRA in spousal early-claim reduction.** For Spouse (AF133), the test uses Your FRA and the value uses Spouse's FRA. It matters only when the two FRAs differ.
- **S9. Survivor comparison across different dollar years.** The "which is larger" test compares starting amounts in each person's own start-year dollars, not in a common year. It also ignores the cut. A later claimer's amount carries more COLA, which can flip close cases.
- **S10. Survivor can take a benefit that never started.** If the larger earner dies before their start age, their row still starts at the entered start age and the survivor receives it, with delayed credits earned after death.
- **S11. Smaller benefit can pay one year after death.** A benefit's start-year amount is not gated by the end age. If the smaller benefit's start age is after the other person's death, it still pays for the start year, then stops.
- **S12. Months factor also scales the additional benefit** when the self benefit starts that year, even if the additional benefit starts at another time.
- **S13. Alternative additional benefits use the default COLA** (rows 47 and 58, and AG146/AH146, use SS COLA, not the alternative COLA E140).
- **S14. Alternative section mixes default and alternative FRA** in a few conditions (AC204, AD204, AC205). Equal today because the alternative FRA cells copy the default.
- **S15. Tax-ends year and ACA MAGI.** ACA MAGI (row 285) adds back "non-taxable SS" computed as total SS minus the computed taxable amount (row 165), not the zeroed row 183. After the tax-ends year, the SS made non-taxable is missing from ACA MAGI. It matters only for pre-65 years.
- **S16. Pensions and other income ignore death.** They continue at 100% after either death (rule 25).
- **S17. Pension first-year column ignores the end age.** A stream whose end age is before Your current age still pays in the first plan year, then stops. An end age typed as 0 (not blank) stops the stream from year 2.
- **S18. Rounding compounds.** Rounding each year before the next COLA or change makes SS and income paths deviate from a true compound path. This matters for parity.
- **S19. Cross-topic: IRA contributions are not deducted.** Nothing in Details rows 151-184 subtracts traditional IRA contributions from AGI. The spec (section 4) says contributions are assumed deductible. In RPM they only reduce the taxable account (row 77) and add to the IRA. Only the user adjustment row 181 can offset them. Please confirm with whoever has the contributions topic.

## Open questions

1. Should the survivor rule cover a deceased who had not yet claimed (S10)? RPM v27 pays it as if they had lived.
2. Does Retirement Flywheel add a pension survivor percentage and an earned-income input? The spec lists them (section 5), but RPM v27 has neither (only four generic streams). That would be new behavior, not parity.
3. S5 and S6 only matter with Automatic spousal = y. Reproduce behind a parity switch, or fix?
4. Is the alternative-SS comparison best kept as "alternative replaces default in the plan case, Base keeps default", or replaced by a general scenario compare (spec section 9)?
5. Spousal and alternative paths are read from formulas only. The cached example has Auto spousal = n and alternative SS = n, so the cached spousal rows exist but are not used by the plan.
6. The side calculators on Setup (Q126:Y141 SS calculator, Q259:Z300 federal tax calculator) look standalone. I found nothing in the plan reading them.
