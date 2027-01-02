"""Stress: 300 seeded random scenarios, features combined at random, must run cleanly.

Not golden: checks invariants only (no crash, finite numbers, no negative IRA/Roth, ordered years,
end = start + flows + earnings - tax). Catches bookkeeping errors, not wrong rates.
"""

import random
from decimal import Decimal as D

import pytest

from flywheel.engine import Account, Person, Scenario, StateRules, Withdrawal, project
from flywheel.engine.conversions import Conversions, Fill, Schedule
from flywheel.engine.income import IncomeStream, SSBenefit
from flywheel.engine.inherited import Inherited
from flywheel.engine.medicare import AcaConfig, MedicareConfig


def ss_benefit(g, owner, birth, start):
    """Unclaimed: a claim age still ahead. Already claimed (70+ at the start): the current benefit."""
    if start - birth > 70:
        return SSBenefit(owner, current=D(g.randrange(10000, 50000, 100)))
    return SSBenefit(owner, D(g.randrange(0, 4000, 100)) * 12, g.randrange(max(62, start - birth), 71))


def random_scenario(seed: int) -> Scenario:
    """A synthetic scenario with features combined at random; values are invented."""
    g = random.Random(seed)
    pick = lambda *xs: g.choice(xs)
    money = lambda hi: D(g.randrange(0, hi, 100))
    rate = lambda: D(g.randrange(-30, 16)) / 100
    couple = g.random() < 0.5
    people = tuple(
        Person(b, death_age=pick(None, None, g.randrange(2027 - b, 100)))
        for b in [g.randrange(1945, 1990) for _ in range(2 if couple else 1)]
    )
    start = 2026
    accounts = [
        Account("ira", "ira", money(2_000_000), rate(), withdrawals=pick((), (Withdrawal(money(60000), D("0.03"), g.randrange(55, 80)),)))
    ]
    if g.random() < 0.7:
        accounts.append(Account("roth", "roth", money(500_000), rate(), withdrawals=pick((), (Withdrawal(money(30000)),))))
    if g.random() < 0.5:
        accounts.append(Account("conv", "roth", D(0), rate()))
    if g.random() < 0.3:
        accounts.append(
            Account("inh", "ira", money(300_000), rate(), inherited=Inherited(g.randrange(2018, start + 3), pick("ten_year", "stretch")))
        )
    if couple and g.random() < 0.5:
        accounts.append(Account("ira2", "ira", money(800_000), rate(), owner=1))
    names = {a.name for a in accounts}
    conversions = None
    if "conv" in names and g.random() < 0.8:
        conversions = Conversions(
            "ira",
            "conv",
            schedule=pick(None, Schedule(money(80000), D("0.02"), g.randrange(55, 70), g.randrange(70, 85))),
            fills=pick(
                (),
                (Fill("bracket", pick(D("0.12"), D("0.22"), D("0.24")), g.randrange(55, 70), g.randrange(70, 80)),),
                (Fill("agi", money(300000), 60, 75),),
            ),
        )
    flat = StateRules("Flatland", flat_rate=D("0.04"), flat_base="taxable", standard_deduction=D(5000))
    states = pick((), (flat,))
    return Scenario(
        start_year=start,
        years=g.randrange(1, 41),
        people=people,
        accounts=tuple(accounts),
        taxable_balance=money(1_000_000),
        taxable_return=rate(),
        qualified_share=D(g.randrange(0, 101)) / 100,
        taxable_basis=pick(None, money(500_000)),
        living_expenses=money(250_000),
        inflation=D(g.randrange(0, 10)) / 100,
        auto_withdrawals=g.random() < 0.6,
        taxable_minimum=money(50000),
        round_to=pick(D("0.01"), D(1), D(100)),
        parity=g.random() < 0.2,
        exclude_taxes=g.random() < 0.1,
        ss=tuple(ss_benefit(g, i, p.birth_year, start) for i, p in enumerate(people) if g.random() < 0.8),
        ss_spousal=couple and g.random() < 0.5,
        incomes=pick((), (IncomeStream(pick("pension", "other", "earned"), money(80000), D("0.02"), g.randrange(50, 75)),)),
        conversions=conversions,
        medicare=pick(None, MedicareConfig(base_premiums=True)),
        aca=pick(None, AcaConfig(tuple(money(20000) + 1000 for _ in people), D("0.05"), in_expenses=g.random() < 0.5)),
        states=states,
        itemized=pick(D(0), money(40000)),
    )


def check(s: Scenario):
    p = project(s)
    assert [r.year for r in p.rows] == list(range(s.start_year, s.start_year + len(p.rows)))
    for r in p.rows:
        for d in (r.start, r.end, r.earnings):
            for k, v in d.items():
                assert v.is_finite(), (r.year, k, v)
        for k, v in r.end.items():
            if k != "taxable":  # taxable may go negative when money runs out
                assert v >= 0, (r.year, k, v)
        assert r.tax.total.is_finite() and r.tax.total >= 0, (r.year, r.tax.total)
        assert r.rmd >= 0 and r.automatic >= 0 and r.conversion >= 0
        # end = start + flows + earnings, less tax and the expensed ACA premium from taxable (YearRow.flows, 4.1)
        aca = r.aca.premium if r.aca and s.aca and s.aca.in_expenses else 0
        for k, v in r.end.items():
            out = r.tax.total + aca if k == "taxable" else 0
            # the carried balance is rounded to Round_To (3.2) but tax is not
            assert abs(v - (r.start[k] + r.flows[k] + r.earnings[k] - out)) <= s.round_to / 2, (r.year, k)


@pytest.mark.parametrize("seed", range(300))
def test_random_scenario(seed):
    check(random_scenario(seed))
