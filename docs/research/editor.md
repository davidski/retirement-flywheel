# RPM v27: inputs the editor lacks (milestone 9)

Written 2026-12-29 from the other reports and the Setup sheet's layout, as input to SPEC milestone 9.
The engine already models every input below. Only the editor lacks fields for them, so an
imported RPM workbook that uses any of them opens read-only (SPEC 11.1).

| Input              | RPM Setup cells                                            | Engine field                                                               |
| ------------------ | ---------------------------------------------------------- | -------------------------------------------------------------------------- |
| Contributions      | E199:H201 (IRA 1, IRA 2, Roth 1)                           | `Account.contribution`                                                     |
| Expense step       | G173 (age), H173 (percent)                                 | `Scenario.steps`                                                           |
| Temporary expense  | E177 (amount), F177:G177 (ages)                            | `Scenario.temporary_expenses`                                              |
| State brackets     | E281 = `bracket`, E299:F301 (state 1), G299:H301 (state 2) | `StateRules.brackets`, `brackets_mfj`                                      |
| Itemized deduction | E267 (year 1), E268 (change), E269 (end age); E295 = `i`   | `itemized`, `itemized_change`, `itemized_end_year`; `StateRules.deduction` |

## How RPM handles them

1. **Contributions.** Three lines: IRA 1, IRA 2, Roth 1 (no Roth 2). Amount, yearly change, start and
   end age, all keyed to Your age. Paid from Taxable; earn half a year. Never deducted from AGI and no
   basis (V21, parity P15). A start age before the plan never starts (V22). [conv R28-R30, Q6]
2. **Expense step.** One step: in the single year Your age equals G173 (an age despite the label), the
   inflated living expense is multiplied by 1 + H173. Permanent. [loop R26]
3. **Temporary expense.** One line: a flat amount for Your ages F177..G177 inclusive. Not inflated, not
   stepped, added after rounding. [loop R27]
4. **State brackets.** E281 picks percent or bracket for both states. Three brackets per state: rates in E,
   limits for brackets 1 and 2 in F (bracket 3 open). One table for both filing statuses (V19). Bracket
   tops escalate at E291, rounded. [tax R19-R23]
5. **Itemized deduction.** A first-year amount, its own yearly change (not the tax-factor index) and an
   end age (Your age; blank = horizon). Used outright whenever > 0, even when smaller than standard (V9);
   after the end age, standard plus 65+ additions. State `i` uses the federal itemized amount, then the
   state standard deduction after the end age (V10). [tax R9, Q-T4, Q-T5]

## Where the engine is more general

Make the editor fields as general as the engine, not as narrow as RPM. An RPM import fills only the
first row of each.

- Contributions: every traditional IRA and Roth, not the conversion account (SPEC 7.1).
- Steps: any number of (age, percent) pairs.
- Temporary expenses: any number, by year rather than age (the importer converts Your age to a year).
- State brackets: up to N, with an optional married table (8.2).
- Itemized: the larger of itemized and standard outside parity (V9).

## The account layout (done)

RPM has fixed accounts IRA 1, IRA 2, Roth 1, Roth 2, and a separate Roth Conversion account, and any IRA
can belong to either person (F46:F47). The editor now has the same four slots, each with an owner, and
an optional Conversion Roth as the conversion target. The importer maps RPM's accounts one to one, so
results are unchanged (P5-P7 rebalancing and IRA 1-only conversions keep working under parity).

## Other gaps found by importing the milestone 6 cases

With the account layout in place, these still keep each case read-only:

- State tax: the base (`a` = state AGI, else taxable income), deduction, exemption, escalation, and the
  income shares (Setup E286:E292, E295:E297). The editor has only a flat rate on state AGI.
- Social Security: RPM's one COLA (E129) apart from inflation, and the first-year months (J127:J128).
  The editor uses inflation as the COLA.
- The federal indexing rate (Tax Tables!D10, 3.2% in v27). The editor uses the engine default.
- Inherited IRAs: RPM's typed first RMD age when it differs from the default (E48:E49) and RPM's
  rounded 10-year schedule (Setup O241:O250).
