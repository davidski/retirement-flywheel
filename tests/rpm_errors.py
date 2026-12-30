"""Test-only emulation of the RPM v27 errors the engine does not reproduce (SPEC 13b), for the M6 golden runs.

RPM's stored figures include these errors, so the harness runs the engine on a scenario that has them put back and
compares year by year again. Nothing here is in flywheel/. Only the errors the four cases reach are emulated:

- V21 (IRA contributions never deducted): the contributions are added back as AGI adjustments, which are taxable
  income that is not cash.
- V48 (the inheritance year counts as year 1 of the 10-year schedule): an inheritance that arrives in the plan takes
  each entry a year early, which is the schedule shifted one place with a final 0. RPM's plan-year-1 case (a
  ten-year IRA inherited at the current age pays entry 1 that year) is not emulated: no M6 case has one. A stretch IRA
  at the current age is input mapping (the import holds it from the start, 7.4), not an error.
- V53 (an inherited IRA held from plan year 1 is counted twice in the rebalancing) and V54 (an inherited IRA arriving
  in the plan is counted in the rebalancing total in its arrival year): the rebalancing's start and end balances are
  changed on the way in.

V47, V49, V50, V51, V52 and V32's omissions move none of the four cases (checked by switching each on in the old
engine), so they are not emulated; the unit tests for them assert the engine's behavior directly.
"""

import dataclasses
from decimal import Decimal as D

from flywheel.engine import Allocation, project, rnd

ZERO = D(0)
ENGINE_EARNINGS = Allocation.earnings  # the real method, whatever an earlier case has patched in


def rpm_errors(s, mp):
    """`s` with the errors put back. `mp` is a pytest MonkeyPatch, used for the rebalancing changes (V53, V54)."""
    assert all(a.kind != "roth" or a.contribution is None for a in s.accounts), "V21 emulation covers IRA contributions only"
    if any(a.contribution for a in s.accounts):  # V21
        rows = project(s).rows
        s = dataclasses.replace(s, agi_adjustments=s.agi_adjustments + tuple((r.year, r.contributions) for r in rows if r.contributions))
    accounts = []
    arrivals = {}  # name -> (person 1's age in the arrival year, arriving balance)
    for a in s.accounts:
        i = a.inherited
        if i and i.year >= s.start_year:
            arrivals[a.name] = (i.year - s.people[0].birth_year, rnd(a.balance, s.round_to))
            if i.rule == "ten_year":  # V48
                a = dataclasses.replace(a, inherited=dataclasses.replace(i, schedule=i.schedule[1:] + (ZERO,)))
        assert not (i and i.rule == "ten_year" and i.year < s.start_year - 1), "V48 emulation covers arriving accounts only"
        accounts.append(a)
    s = dataclasses.replace(s, accounts=tuple(accounts))
    if s.allocation:  # V53, V54
        first_age = s.start_year - s.people[0].birth_year

        def earnings(self, age, start, end_before, kinds, parity, r, base, keep=()):
            start, end_before = dict(start), dict(end_before)
            if age == first_age:
                for nm, kind in kinds.items():
                    if kind == "inherited" and start[nm] > 0:  # V53: counted as the balance and again as an inflow
                        end_before[nm] += start[nm]
                        start[nm] *= 2
            for nm, (arrival_age, amount) in arrivals.items():
                if age == arrival_age:  # V54: counted at its arriving amount, with no flow
                    start[nm] = end_before[nm] = amount
            return ENGINE_EARNINGS(self, age, start, end_before, kinds, parity, r, base, keep)

        mp.setattr(Allocation, "earnings", earnings)
    return s
