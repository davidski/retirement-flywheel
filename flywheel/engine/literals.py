"""The engine's closed string sets, as Literal aliases: not Enums, so files, JSON and form values stay plain strings."""

from typing import Literal

AccountKind = Literal["ira", "roth"]  # Account.kind: tax-deferred or tax-free (the taxable account is joint, on Scenario)
FundingKind = Literal["taxable", "ira", "roth"]  # what pays a SPIA: the taxable account or an IRA or Roth
RebalKind = Literal["taxable", "roth", "conversion", "ira", "inherited"]  # an account's place in the 4.3 rebalancing orders
SSCase = Literal["primary", "alternate", "none"]  # which Social Security set the plan uses
FillKind = Literal["bracket", "irmaa", "aca", "agi"]  # what a fill-to-target conversion keeps under its limit (7.6.1)
IncomeKind = Literal["pension", "other", "earned"]
InheritedRule = Literal["ten_year", "stretch"]
AllocMethod = Literal["a", "c"]  # 4.2: the accounts' own rates, or class mixes
AllocMode = Literal["o", "t-r", "r-t"]  # 4.3: each account's mix, or rebalance to the target
StateBase = Literal["agi", "taxable"]  # what a flat state tax applies to
StateDeduction = Literal["standard", "itemized"]
HeirsPattern = Literal["even", "rmd"]  # the heirs' 10-year draw-down
