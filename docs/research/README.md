# RPM v27 research reports

Plain-language reads of RPM v27 behavior, written 2026-12-28 from the workbook
(read-only) as input to SPEC.md draft 0.2. Cell references are to the RPM v27
workbook. Dollar figures are the workbook's shipped example household, not real
data.

SPEC section 14 cites these as `<report> <item>`: R = rule, other IDs
(Q, S, C, E, F, Q-T) = the report's candidate quirk. Mentions of SPEC sections
and quirk IDs (Q1-Q5) inside the reports refer to SPEC draft 0.1.

| Report                  | Topic                                                       |
| ----------------------- | ----------------------------------------------------------- |
| [loop](loop.md)         | Year loop, circularity, withdrawals, expenses, end of plan  |
| [ss](ss.md)             | Social Security, pensions, other income                     |
| [tax](tax.md)           | Federal indexing, deductions, filing switch, state tax      |
| [conv](conv.md)         | Roth conversions, RMDs, QCDs, inherited IRAs, contributions |
| [medicare](medicare.md) | IRMAA, ACA, SPIA, events, allocation, taxable split         |
| [outputs](outputs.md)   | Outputs, baseline, PV, heirs, warnings                      |
| [rebal](rebal.md)       | Asset-class returns and rebalancing                         |
| [editor](editor.md)     | Inputs the web editor lacks (SPEC milestone 9)              |
