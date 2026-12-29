# RPM v27: Roth conversions, RMDs, QCDs, inherited IRAs, contributions

Source: `Retiree Portfolio Model v27.0.xlsm`, read-only. "Details" is the plan case and "Base" is the baseline. Row numbers are the same on both sheets unless noted. Columns F..AS are years 1..40. Row 4 is Your age, row 5 is Spouse age (blank with no spouse), row 7 is the calendar year, and row 278 is the in-horizon flag (1 inside the forecast, else 0). "Age" always means the age attained in that calendar year.

I traced the formulas in column F (first year) and column G (second year). I spot-checked later columns and cached values with the shipped example household.

## Rules

### A. Global conventions

1. **Everything rounds to the nearest `Round_To`** (Setup I28, shipped 100). Rounding is applied to each line item and to each year's opening balance (Details rows 8-18). Conversion amounts, RMDs, contributions, and withdrawals are rounded. Each balance is rounded again when carried to the next year, so rounding compounds. Retirement Flywheel parity needs the same rounding at the same points.
2. **Account balances roll forward in rows 9, 10, 12, 13, 15, 16, and 18 (opening) and 262-272 (closing).**
   - Opening balance of year N is the closing balance of year N-1, rounded.
   - Year 1 opens with the Setup balances: E65 IRA 1, E66 IRA 2, E67 Roth 1, E68 Roth 2.
   - After the last model year the columns zero out.
3. **Taxes are paid from the Taxable account** (row 145 federal+state, then row 148).
   - There is no per-account tax source. Conversion tax is not withheld from the converted amount.
   - With Setup I30 ("Use auto withdrawals?") = `y`, a shortfall below the Taxable minimum (Setup I29, shipped 10,000) is topped up from these accounts, in this order:
     1. IRA 1 (row 95)
     2. IRA 2 (row 103)
     3. Inherited IRA 1 (row 116)
     4. Inherited IRA 2 (row 117)
     5. Roth 1 (row 126)
     6. Roth conversion account (row 135)
   - The shortfall estimate is built from year-before taxes. Year 1 ignores taxes entirely (rows 334-335). See quirk 22.
   - Roth 2 has no auto-withdrawal row.

### B. Roth conversions (Setup section 10, rows 327-383)

4. **The feature is off unless Setup E28 ("Include Roth conversions?") = `y`.** Shipped value is `n`.
   - Off: row 133 is 0 in the plan case, so plan = baseline for conversions.
   - Base never has conversion rows (Base rows 128-135 are empty). Base shares all RMD, QCD, contribution, and inherited-IRA logic.
   - The entry tables below still compute with the switch off, but are not applied.
5. **Two methods, picked by Setup E329:** `e` = entered yearly amounts (shipped), `c` = calculated. Row 133 takes row 128 (entered) or row 130 (calculated). Withdrawals from the conversion account (row 134) switch the same way, between row 129 and row 131.
6. **Only IRA 1 can convert.** IRA 2 has no conversion line (rows 10, 264 do not subtract conversions). The Readme says so too.
   - The IRA 1 owner (Setup F46, y/s) is irrelevant to the conversion.
   - Entry ages are always "Your age".
   - `e` mode stops only after the model's last age (Your_Age_End is the model-end age at Setup G41, not the death age). `c` mode stops only at its own end age.
   - Conversions therefore do NOT stop when "You" die.
7. **Entered method (`e`).**
   - Table: Setup C344:C383 (conversions) and D344:D383 (withdrawals from the conversion account), one row per model year, row 344 = year 1. Details rows 417/418 mirror them.
   - Each year converts the entered amount, capped at the IRA 1 amount available that year (row 345). Setup col A shows `A` where the entry exceeds what is available.
   - The cap is NOT applied in year 1 (F128 pays the entered amount whenever available > 0).
   - Setup col F ("Storage") is scratch, unused by the model.
8. **Calculated method (`c`).** Inputs, "Your age" for ages: start amount Setup E332 (shipped 15,000), annual change E333 (shipped 9.5%, may be negative), start age E334 (62), end age E335 (70).
   - The amount in year 1 or the start year is the start amount, not capped by the balance.
   - Each later year = last year's rounded amount x (1 + change), capped at availability.
   - It stops after the end age. If the end age is 0 or blank, only the start year converts (see quirk 4).
   - Once a year comes out 0 (cap reached), the series cannot restart.
   - A start age before the first model age converts in year 1 at the unescalated start amount. Year 1 ignores the end age.
9. **What can be converted (row 345):** IRA 1 opening balance + this year's IRA 1 contribution, minus the RMD, minus any SPIA purchase from IRA 1, minus ad-hoc IRA 1 withdrawal #1.
   - The RMD cannot be converted; it is taken first.
   - Earnings of the year are never available.
   - Ad-hoc withdrawal #2 (row 89) and auto-withdrawals come after the conversion (rows 347, 351).
   - The Setup H-column "IRA 1 balance" shown beside the entry table is the end-of-year IRA 1 balance (row 353).
10. **Tax treatment.**
    - The conversion is added to AGI (row 180 into 182), so it also raises provisional income for Social Security (row 153 is row 182 minus tax-exempt interest) and MAGI (rows 280/284).
    - State: converted dollars join the "IRA withdrawals and net QCD" line (row 223) and are taxed at the state IRA-withdrawal rate. The rest of state AGI excludes them (row 219) to avoid double counting.
    - There is no 5-year rule, no penalty, no pro-rata or basis. IRA basis is not modeled (Readme limitation).
11. **Conversion (Roth) account** (rows 18, 38, 272, 408-415).
    - Opening balance is always 0 in year 1 (F18 is a hard-coded 0). The Setup E69 "Roth Conversion" balance input is ignored; nothing reads it (quirk 1).
    - Each year it receives the conversion (row 410), pays the year's withdrawals (row 412), and receives/loses earnings at its own return (Setup E86 / I86 / J86, row 27).
    - Earnings = rate x average of opening balance and (opening + conversion + withdrawals). The conversion is treated as arriving mid-year.
    - Withdrawals go to the Taxable account, untaxed (row 139). Auto-withdrawals from it are last in the auto order.
12. **Withdrawals from the conversion account.**
    - Calculated (Setup F332 amount shipped 10,000, F333 change shipped 50%, F334 start 75, F335 end 76): amount escalates, stops after the end age, and is skipped if the opening balance is smaller than the next amount, in which case the remaining balance is swept.
    - Entered: Setup D344:D383, capped by a formula that mis-sums (quirk 5).
13. **Heirs** (Results L199) is outside this topic.

### C. RMDs on IRA 1 and IRA 2 (Setup rows 45-51, Details rows 92-102 and 559-583)

14. **Start age is a typed number**, not derived from birth year: Setup E46 (IRA 1), E47 (IRA 2), shipped 73 for both. Blank/0 disables RMDs for that IRA.
    - There is no birth-year logic. The user keeps the number current with SECURE 2.0 (73 for births 1951-59, 75 for 1960+). The Readme history confirms the age used to be 72 and was changed by hand.
    - The ULT table has no rows below 72 (rows hold `-`), so a start age below 72 breaks (#VALUE!).
15. **Whose age.** Owner y / s (Setup F46 / F47) selects Your age (row 4) or Spouse age (row 5).
16. **Formula.** RMD = opening balance (the prior closing balance, as in rule 2) / Uniform Lifetime factor at the owner's age that year. Year 1 uses the Setup balance.
    - It does NOT depend on this year's contributions, conversions, or withdrawals.
    - It is paid when age >= start age. There is no April-1 deferral and no double RMD year.
    - The owner must be alive that year: age <= end age (Setup H41 / H42; the typed end age at F41 / F42, else the model-end age).
    - The RMD is zero if last year's (opening + ad-hoc withdrawals + RMD) <= 0.
    - Result is rounded to Round_To. It is a positive outflow on the IRA (negative number on rows 92-102).
17. **Table.** `'Tax Tables'!C317:D396` is the 2022 Uniform Lifetime table: 72 -> 27.4, 73 -> 26.5, 75 -> 24.6, 90 -> 12.2, 100 -> 6.4, 109 -> 3.7.
    - Lookup is "largest age not above", so any age over 109 uses 3.7 (IRS goes to 2.0 at 120+).
    - Year-1 lookups use a shorter range that stops at age 90.
18. **Joint Life (Table II) is a manual override, not automatic.** `'Tax Tables'!C314` (`d` default / `o`) selects it.
    - The override columns (E = spouse age, F = factor) hold one example for a single age gap: the shipped example is 12 years.
    - The user must overwrite them with the factors for their own two ages.
    - Alerts only (Setup A42, D44, D51) fire when |age gap| > 10.
    - Lookup keys: owner `y` -> Your age in col C; owner `s` -> Spouse age in col E.
    - Formula ranges stop at row 377 (owner age 90 / spouse age 78), so older ages reuse the last factor.
19. **Owner dies, other person lives (ownership transfer).** It happens automatically; there is no switch. The Setup text promises "new RMD calculations", but it really continues on the dead owner's schedule.
    - Details rows 93 and 101 use the same IRA balance and the same table, with the DECEASED owner's notional age (still counting up) as the lookup age.
    - Setup G46 (`d` default / `a` alternative) picks the table: `d` = the owner's table (Uniform, or Table II when `o`); `a` = Single Life Table I (`'Tax Tables'` col I). Under `a` the lookup age is still the deceased's notional age, not the survivor's.
    - G46 controls both IRAs; Setup G47 is never read (quirk 8).
    - It runs through the survivor's end age.
    - If nobody is left alive (or there is no spouse), RMDs stop and the IRA balance just keeps growing to the horizon.
    - The beneficiary RMD on IRA 1 requires the notional age to be at or past the start age; the IRA 2 copy omits that test (quirk 9).
20. **Interaction with other rows.** The RMD reduces IRA balance, is added to the Taxable account (row 139) and to AGI (row 176). IRA earnings use the average of opening balance and (opening + contribution + ad-hoc withdrawal + RMD + SPIA purchase - conversion); earnings are 0 if that end figure is <= 0 (row 29).
    - Ad-hoc withdrawals (Setup E205/E206/E208) are "in addition to" the RMD and limited to the balance remaining after the RMD.

### D. QCDs (Setup rows 248-256, Details row 137)

21. **Two QCD streams.** Inputs per stream: first age E251 / F251 (Your age, shipped 74 / 75), yearly amount E253 / F253, number of years E254 / F254, source IRA E250 / F250 (`i1`, `i2`, `h1`, `h2` = IRA 1, IRA 2, inherited 1, inherited 2; shipped `i2`, `h2`). The master switch is Setup D249 (`y`).
    - Each stream pays its flat amount (no inflation) for exactly N years from the first age. The two streams add, then round.
22. **A QCD never reduces any IRA balance.**
    - The IRA still pays out its full RMD/withdrawals to Taxable.
    - The QCD is then paid out of the Taxable account (row 139, via row 137), and AGI is reduced by the QCD (row 179 into 182).
    - Net cash and tax effect matches a real QCD when the QCD <= distributions from that IRA that year.
    - The source choice only drives a funds check (Details rows 533-545 and Setup H255:I256), which flags a year where RMD + ad-hoc withdrawals from the chosen IRA fall short of the donation. It flags only; it never limits the AGI reduction.
    - There is no annual dollar cap, no age check, and QCDs are not tied to the owner's age.
    - State: the negative QCD flows through row 223 with the IRA-withdrawal rate.
    - The same row exists in Base, so baseline and plan both donate.

### E. Inherited IRAs (Setup rows 241-246, 48-50, 216-217; Details rows 12-13, 105-118, 366-382, 550-556)

23. **Two inherited IRAs** (columns E and F).
    - Setup row 241 = include y/n, 243 = balance, 244 = age of the inheritor when received, 245 = `s` stretch / `t` ten-year (shipped IRA 1 = `s`, IRA 2 = `t`).
    - Who inherits: Setup F48 / F49 (y/s). The age in row 244 is that person's age.
    - iIRA_RMD_Age (Setup E48 / E49, shipped 77 / 72) is the inheritor's age when RMDs begin.
24. **Arrival-year treatment.** The balance enters at the END of the inheritance year: Details row 105 adds it to the closing balance (rows 266-267). Row 12 / 13 opening balance is 0 that year. So the arrival year has no RMD and no earnings, but ad-hoc withdrawals (Setup E216:H217) can use the full balance that year.
    - Exception: if the inheritance age is year 1, the balance opens year 1 (F12 / F13) and RMDs and earnings run in year 1 (Readme 25.1 / "RMDs can occur in year one").
25. **Stretch (`s`) RMD.** RMD = opening balance / factor.
    - In the year the inheritor's age equals iIRA_RMD_Age, factor = Single Life Table I at that age. Each following year the factor drops by 1. Before that year the factor is 0, so there is no RMD. At a factor below 1 the whole balance goes out; at 0 nothing remains.
    - The user is told to enter the age in the YEAR AFTER inheritance. Entering the arrival-year age (as the shipped example does) wastes one decrement: the first paid RMD uses the factor for age X minus 1, not Table I at age X+1.
26. **Ten-year (`t`) RMD.** A user schedule of percentages (Setup O241:O250 = `TenYear1..10`; shipped 10, 11, 12, 14, 17, 20, 25, 33, 50, 100%) is applied to the opening balance each year.
    - Year k of the schedule is the k-th year counted from the inheritance age (Inherit_Age = year 1).
    - Because the arrival year pays nothing (rule 24), the 10% entry is skipped. The 11% entry applies in the first year after arrival. The 100% entry (clears the account) lands in arrival year + 9, one year earlier than the legal deadline (arrival + 10).
    - One schedule serves both inherited IRAs (the IRA 2 copy is in `'Tax Tables'` rows 330-339).
27. **Other inherited-IRA behavior.**
    - The factor for IRA 1 / IRA 2 comes from rows 552 / 553 (stretch) or 555 / 556 (ten-year) into rows 108 / 109.
    - Ad-hoc inherited withdrawals (rows 113 / 114) run in addition to RMDs, escalate off last year's rounded amount, and are capped at balance after RMD.
    - Earnings use IRA 1's / IRA 2's rate (rows 23 / 24) on (opening + RMD)/2 only; ad-hoc and auto withdrawals are ignored in the average.
    - The inherited IRA keeps paying after the inheritor's end age; nothing checks it. Setup D246 prints only a warning for ten-year payouts that run past the end age.
    - Inherited RMDs are taxable ordinary income (row 178), with no spouse-rollover or own-IRA treatment.

### F. Contributions (Setup rows 197-201, Details rows 74-77, 87, 98, 120)

28. **Three contribution lines:** IRA 1 (Setup E199 amount, F199 yearly change, G199 start age, H199 end age), IRA 2 (row 200, shipped 6,500 at ages 62-70), Roth 1 (row 201, shipped 1,000, +10%/yr, ages 62-65). There is no Roth 2 contribution line. Ages are Your age.
29. **Timing and amount.** The first contribution is in the year Your age equals the start age. After that it is last year's rounded amount x (1 + change) while the year is within the end age (blank end = through the horizon). Amounts are not capped (no IRS limit, no catch-up, no earned-income or MAGI test).
30. **Cash source is Taxable** (row 77 subtracts the contribution there). The contribution joins the IRA and earns half a year (it is inside the average). It is NOT deducted from AGI and it does NOT create basis, so later withdrawals are taxed in full. This is a different assumption from the Spec's "all contributions assumed deductible" (quirk 6; the Readme only says no non-deductible basis is tracked).

## Inputs (Setup cell, shipped value)

| Input                                                           | Cell                                  | Shipped                                                     | Notes                                     |
| --------------------------------------------------------------- | ------------------------------------- | ----------------------------------------------------------- | ----------------------------------------- |
| Include Roth conversions                                        | E28                                   | `n`                                                         | `y` applies conversions in the plan case  |
| Conversion method                                               | E329                                  | `e`                                                         | `e` entered, `c` calculated               |
| Conversion start amount / annual change / start age / end age   | E332 / E333 / E334 / E335             | 15,000 / 9.5% / 62 / 70                                     | "Your age"; blank end = single year       |
| Withdrawals from conversion acct: amount / change / start / end | F332 / F333 / F334 / F335             | 10,000 / 50% / 75 / 76                                      |                                           |
| Entered conversion table                                        | C344:C383                             | 45k, 30k, 45k, 45k, 50k, 30k, 35k                           | row 344 = year 1                          |
| Entered conversion-account withdrawals                          | D344:D383                             | 10k at row 357, 15k at row 358                              |                                           |
| Conversion account beginning balance                            | E69                                   | 0                                                           | ignored by the model                      |
| Conversion account return                                       | E86 (rate) / I86, J86 (used)          | 5% / 6.3%, 5.3%                                             | `Use_Class` decides which feeds I86       |
| Rounding unit                                                   | I28                                   | 100                                                         | global                                    |
| Taxable minimum / auto withdrawals                              | I29 / I30                             | 10,000 / `n`                                                |                                           |
| RMD start age IRA 1 / IRA 2                                     | E46 / E47                             | 73 / 73                                                     | typed                                     |
| RMD owner IRA 1 / IRA 2                                         | F46 / F47                             | `y` / `s`                                                   |                                           |
| RMD method after death                                          | G46 (G47 ignored)                     | `d`                                                         | `d` owner's table, `a` Single Life        |
| Table choice (Uniform vs Table II)                              | `'Tax Tables'!C314`                   | `d`                                                         | override table is `'Tax Tables'` E/F 317+ |
| Your end age / Spouse end age                                   | F41 / F42                             | 85 / blank                                                  | blank = model end                         |
| IRA 1 / IRA 2 / Roth 1 contributions                            | E199:H201                             | 0 / 6,500 / 1,000                                           |                                           |
| IRA 1 ad-hoc withdrawals #1, #2                                 | E205:H206                             | 40k, 10k                                                    | before / after conversion                 |
| QCD switch / source / age / amount / years                      | D249 / E250 / E251 / E253 / E254      | `y` / `i2` / 74 / 15,000 / 5 (stream 2: `h2`, 75, 5,000, 5) |                                           |
| Inherited IRA include / amount / age / term                     | E241 / E243 / E244 / E245 (F = IRA 2) | `y` / 40k / 77 / `s` (F: `y`, 60k, 72, `t`)                 |                                           |
| Inheritor and RMD start age                                     | F48 / F49 and E48 / E49               | `y`, `s` and 77, 72                                         |                                           |
| Ten-year schedule                                               | O241:O250                             | 10, 11, 12, 14, 17, 20, 25, 33, 50, 100%                    |                                           |
| Inherited ad-hoc withdrawals                                    | E216:H217                             | 4,000 (ages 77-79), 1,000 +10% (78-80)                      |                                           |

## Order of operations within a year (column G, from Details)

1. Opening balances: rows 8-18, each last year's closing balance, rounded and zeroed after the horizon.
2. Contributions: rows 87 / 98 / 120. Cash comes out of Taxable (rows 74-77).
3. Owner and beneficiary RMDs on the opening balance: rows 92-94, 100-102 (via rows 562-583), and inherited RMDs, rows 110-112.
4. SPIA purchase from IRA 1 (row 96), then ad-hoc IRA 1 withdrawal #1 (row 88).
5. Availability for conversion (row 345) = opening + contribution + RMD + SPIA + withdrawal #1.
6. Conversion (row 133) and conversion-account withdrawal (row 134).
7. IRA 1 withdrawal #2 (row 89), IRA 2 withdrawal (row 99), inherited withdrawals (rows 113 / 114), Roth withdrawals (rows 121 / 122 / 124).
8. QCD (row 137).
9. Earnings on each account, from rows 22-38. Each account earns on the average of its opening balance and its balance before earnings.
10. Taxable account earnings use the pre-tax net flow (row 504, which includes contributions, RMDs, QCD and living expenses but not taxes).
11. AGI (rows 169-184): the income lines in rows 175-180 (IRA withdrawals, RMDs, inherited, QCD, conversion) feed AGI; taxable Social Security (row 183) is computed from row 182 minus tax-exempt interest; then deductions, brackets, state tax.
12. Auto-withdrawals, if switched on: sized from the Taxable shortfall using last year's taxes (rows 95, 103, 116, 117, 126, 135).
13. Taxes paid from Taxable (rows 145, 148). Closing balances: rows 262-272.

## Candidate quirks (RPM v27 versus law or first principles)

1. **Conversion-account opening balance is dead.** Setup E69 is never read; Details F18 is a literal 0 (Base F18 is blank). A user who types a starting balance sees no effect.
2. **IRA 1 only.** IRA 2 cannot convert. Conversions continue after the IRA 1 owner dies (limit is the end of the model).
3. **Year-1 conversion is uncapped.** F128 / F130 pay the entered/start amount whenever the IRA 1 balance after RMD is positive, even if it exceeds that balance; later years are capped. `c` mode also pays the full start amount in its start year, uncapped (that year can drive IRA 1 negative).
4. **Calculated method with a blank end age converts only the start year** (the "unlimited" end that row 345 supports is not honored by row 130). Year 1 also ignores the end age, and a start age earlier than the first model age converts in year 1 without escalating for elapsed years.
5. **Entered withdrawals from the conversion account (row 129).** The "not enough balance" branch sums the opening balance with an empty cell instead of the year's conversion, and the test uses the entered conversion rather than what was actually converted. It can over- or under-withdraw.
6. **IRA contributions are not deducted from AGI.** The Spec (section 4) says "assumed deductible". RPM leaves AGI untouched on contribution (only the user-input adjustment row 181 can change it), and also does not track basis. The Spec statement matches the Readme's "all IRAs assumed deductible when funded" only for later withdrawals. Also: contributions occur only if the start age >= the first-year age; a start age already passed means they never start; no limits.
7. **RMD factor above 109 / start age below 72.** Ages over 109 reuse 3.7 (IRS table goes to 2.0 at 120+). A start age below 72 produces #VALUE!. Year-1 lookups cap at age 90 (factor 12.2).
8. **After a death, the RMD runs on the dead owner's notional age** (and for `a`, Table I at that same age), not the survivor's age. Spec section 3 says RMDs are "recalculated on the survivor's age"; RPM does not do that. Setup G47 (IRA 2 method) is never read; G46 drives both.
9. **Row asymmetries in beneficiary rows.** IRA 1's beneficiary RMD requires owner notional age >= start age; the IRA 2 copy (row 569, owner `y`) lacks that test, so a death before age 72 asks the table for an age with no factor (#VALUE!). In Table II mode, the "alternative" rows 576 (IRA 1) and 581 (IRA 2) copy the wrong IRA balance (IRA 2 and IRA 1 + IRA 2 respectively), a copy-paste error.
10. **Table II is one fixed gap.** The user must paste factors; ranges truncate at owner 90 / spouse 78; and while Table II is on, the age list used by the inherited stretch lookup (`'Tax Tables'` col G) switches to the spouse-age column, so inherited Table I factors are looked up against the wrong age list. The Spec's "joint life when spouse > 10 years younger" does not match RPM's manual switch.
11. **Inherited arrival year.** No RMD or earnings in the arrival year, so the first 10-year step (10%) is wasted and the account empties at arrival + 9, a year early versus law. Yet the first model year behaves differently (balance counted, RMD allowed). Row 12 / 13 year-1 balance ignores the include switch and tests either person's age instead of the inheritor's.
12. **Stretch first factor depends on a typed age**, and typing the arrival-year age (the shipped example) consumes a year of the countdown.
13. **Inherited stretch has no eligibility test.** It applies to anyone, also after the inheritor's death, and uses Table I for all cases.
14. **QCD is a deduction plus a cash gift, not an IRA payment.** The IRA balance is unchanged; the donation is paid from Taxable; AGI falls by the full donation even when it exceeds the chosen IRA's distributions (only a flag appears). No annual limit; no age-70½ test; QCD age is Your age even when the donor IRA belongs to the spouse; stream amounts do not inflate.
15. **Earnings = 0 when the pre-earnings balance is <= 0**, even if the opening balance was positive.
16. **IRA 1 earnings ignore auto-withdrawals and IRA SPIA income** (row 29), and inherited-IRA earnings ignore ad-hoc and auto withdrawals (row 32).
17. **RMD zero-test ignores conversions.** The guard uses opening + withdrawals + RMD, not conversions. Low impact, because a fully converted IRA's next opening balance is ~0.
18. **Ad-hoc withdrawal escalation ratchets down.** Each year escalates off the previous capped amount, so a cap in one year lowers all later years.
19. **Auto-withdrawals use last year's taxes and skip year-1 taxes** (row 334), so the Taxable account can end under its minimum.
20. **Global $100 rounding** also compounds through balances (rule 1). This matches Spec Q4/Q5 style rounding but affects every line in this topic.
21. **Include switch off still computes everything**, so cached Details values for rows 128-131 show conversion amounts that were not applied (row 133 = 0).

## Open questions

1. SECURE 2.0 start age by birth year: RPM has none (typed). Retirement Flywheel should derive 73 / 75 from the birth year per the Spec. Is a typed override still wanted for parity?
2. Joint Life table: RPM requires manual data. Should Retirement Flywheel compute Table II exactly from both ages and apply it automatically only when the spouse is the sole beneficiary and more than ten years younger? The Spec says so; the parity test would differ from RPM in that case.
3. Owner change on death: should Retirement Flywheel follow the Spec ("survivor's age") or reproduce RPM's notional-deceased-age behavior behind a `parity` switch? Recommend the second, plus a test.
4. Contributions: deductible or not? The Spec says deductible; RPM never deducts. Pick one and note it as a parity switch.
5. Inherited-IRA arrival year: should Retirement Flywheel reproduce "no RMD or earnings in the arrival year" or follow law (balance at start of year, deadline arrival + 10)?
6. Quirk 1 (dead E69 input), quirk 5 (entered withdrawal cap) and quirk 9 (copy-paste rows) look like real bugs; confirm whether to reproduce, or fix and document as divergences.
7. QCD source: RPM treats it as funding-check only. Does Retirement Flywheel want the source IRA reduced (law) while keeping RPM parity behind a switch?
8. Conversions after the IRA 1 owner dies: RPM keeps converting; should Retirement Flywheel stop or move the account to the survivor?
9. Roth 5-year rule, penalty, and IRA basis are not modeled; Spec already lists these as out of scope.
