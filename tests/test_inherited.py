import dataclasses
from decimal import Decimal as D

import pytest

from flywheel.engine import Account, Inherited, Person, Scenario, Withdrawal, compare, project, year_data
from flywheel.engine import inherited as inh
from flywheel.engine.conversions import Qcd

CENTS = D("0.01")


def scen(*accts, start=2026, years=1, **kw):
    return Scenario(
        start_year=start,
        years=years,
        people=(Person(1980),),
        accounts=accts,
        taxable_balance=D(0),
        taxable_return=D(0),
        qualified_share=D(0),
        round_to=CENTS,
        **kw,
    )


def h(name="h", balance=120000, rate=0, year=2020, rule="ten_year", **kw):
    wd = kw.pop("withdrawals", ())
    return Account(name, "ira", D(balance), D(rate), withdrawals=wd, inherited=Inherited(year, rule, **kw))


def ends(s, name="h"):
    return {r.year: r.end[name] for r in project(s).rows}


def test_single_life_table_data():
    sl = year_data(2026)["inherited"]["single_life"]
    assert len(sl) == 121 and sl["0"] == D("84.6") and sl["73"] == D("16.4") and sl["120"] == D("1.0")
    assert year_data(2027)["inherited"] == year_data(2026)["inherited"]


def test_stretch_factor_drops_one_a_year_and_pays_all_below_one():
    d, r = year_data(2026), lambda x: x.quantize(CENTS)
    a = h(rule="stretch", first_rmd_age=119, year=2024)  # Single Life 119 = 1.1, then 0.1
    assert inh.rmd(a, 2026, 1907, D(1100), d, r) == 1000  # age 119: 1,100 / 1.1
    assert inh.rmd(a, 2027, 1907, D(55), d, r) == 55  # age 120: factor 0.1 < 1, whole balance
    assert inh.rmd(a, 2025, 1907, D(55), d, r) == 0  # age 118: before the first RMD age
    assert inh.rmd(a, 2026, 1907, D(0), d, r) == 0
    # ages past the table use its last factor (1.0 at 120+): the whole balance
    assert inh.rmd(h(rule="stretch", first_rmd_age=130, year=2024), 2026, 1890, D(50), d, r) == 50


def test_stretch_default_first_age_is_age_in_year_after_inheritance():
    # born 1980, inherited 2026 (arrives at year end): first RMD 2027 at age 47 (Single Life 39.0), then 38.0
    s = scen(h(balance=78000, year=2026, rule="stretch"), years=3)
    assert [r.rmd for r in project(s).rows] == [0, D(2000), D(2000)]  # 78,000 / 39.0; 76,000 / 38.0


def test_ten_year_default_schedule_empties_by_deadline():
    s = scen(h(year=2020), start=2026, years=6)  # entries 6..10 are 1/5 ... 1/1; 2031 is past the deadline
    e = ends(s)
    assert [e[y] for y in range(2026, 2032)] == [D(96000), D(72000), D(48000), D(24000), 0, 0]
    assert project(s).warnings == []


def test_deadline_warning_once():
    s = scen(h(year=2020, schedule=(D("0.05"),) * 10), start=2026, years=6)
    w = project(s).warnings
    assert len(w) == 1 and w[0].startswith("2030:") and "10-year deadline" in w[0]
    # deadline already passed before the plan: reported in plan year 1
    w = project(scen(h(year=2010, schedule=(D("0.05"),) * 10), years=3)).warnings
    assert len(w) == 1 and w[0].startswith("2026:")


def test_arrival_year_no_rmd_no_earnings_but_withdrawable():
    s = scen(h(balance=100000, rate="0.05", year=2026, withdrawals=(Withdrawal(D(30000)),)), years=2)
    r1, r2 = project(s).rows
    assert (r1.start["h"], r1.rmd, r1.earnings["h"], r1.scheduled, r1.end["h"]) == (0, 0, 0, 30000, 70000)
    assert r2.inherited_rmd == D(7000)  # entry 1 (1/10) on the 70,000 start balance


def test_withdrawal_in_arrival_year_capped_at_arrived_balance():
    s = scen(h(balance=1000, year=2026, withdrawals=(Withdrawal(D(5000)),)))
    p = project(s)
    assert p.rows[0].scheduled == 1000 and p.rows[0].end["h"] == 0 and "capped" in p.warnings[0]


def test_automatic_withdrawal_draws_arriving_balance_without_earnings():
    s = scen(h(balance=10000, rate="0.05", year=2026), auto_withdrawals=True, taxable_minimum=D(4000), living_expenses=D(0))
    r = project(s).rows[0]
    assert r.automatic == 4000 and r.earnings["h"] == 0 and r.end["h"] == 6000


def test_arriving_in_plan_follows_the_deadline_in_parity_too():  # RPM's V48 is not reproduced
    s = scen(h(balance=90000, year=2027), years=12)
    for parity in (False, True):
        e = ends(dataclasses.replace(s, parity=parity))
        assert e[2037] == 0 and e[2036] == D(9000)  # entry 10 in 2037 = year inherited + 10 (RPM: 2036)


def test_inherited_in_plan_year_one_arrives_at_year_end_in_parity_too():  # RPM opens it with its balance (V48)
    s = scen(h(balance=100000, rate="0.05", year=2026), years=2)
    for parity in (False, True):
        r = project(dataclasses.replace(s, parity=parity)).rows[0]
        assert (r.start["h"], r.rmd, r.earnings["h"]) == (0, 0, 0)


def test_before_plan_counts_entry_one_in_the_year_after_inheritance_in_parity_too():  # RPM: entry 2 (V48)
    s = scen(h(balance=100000, year=2025), years=1)
    for parity in (False, True):
        assert project(dataclasses.replace(s, parity=parity)).rows[0].inherited_rmd == 10000


@pytest.mark.parametrize(
    "bad",
    [
        lambda: scen(h("a"), h("b"), h("c")),  # at most two
        lambda: scen(Account("r", "roth", D(1), D(0), inherited=Inherited(2020))),  # must be an IRA
        lambda: scen(h(withdrawals=(Withdrawal(D(1)), Withdrawal(D(1))))),  # one schedule each
        lambda: scen(h(year=1979)),  # before birth
        lambda: Inherited(2020, schedule=(D("0.1"),) * 9),
        lambda: Inherited(2020, schedule=(D(2),) + (D(0),) * 9),
        lambda: Inherited(2020, rule="rollover"),
        lambda: Inherited(2020, "stretch", first_rmd_age=-1),
    ],
)
def test_validation(bad):
    with pytest.raises(ValueError):
        bad()


def test_a_switched_off_inherited_ira_leaves_no_trace_in_the_comparison():
    def plan(*accts, order):
        return Scenario(
            start_year=2026,
            years=5,
            people=(Person(1980),),
            accounts=accts,
            taxable_balance=D(50000),
            taxable_return=D("0.03"),
            qualified_share=D("0.5"),
            living_expenses=D(30000),
            auto_withdrawals=True,
            withdrawal_order=order,
            round_to=CENTS,
        )

    own = Account("IRA 1", "ira", D(200000), D("0.04"))
    on = dataclasses.replace(h("Inherited 1", balance=90000, rate="0.05", year=2020), withdrawals=(Withdrawal(D(5000)),))
    off = dataclasses.replace(on, include=False)
    both = ("IRA 1", "Inherited 1")
    assert compare(plan(own, off, order=both)) == compare(plan(own, order=("IRA 1",)))
    assert compare(plan(own, off, order=both)) != compare(plan(own, on, order=both))
    assert "Inherited 1" not in project(plan(own, off, order=both)).rows[0].end


def test_a_switched_off_account_cannot_be_a_qcd_source():
    with pytest.raises(ValueError):
        scen(dataclasses.replace(h("Inherited 1"), include=False), qcds=(Qcd("Inherited 1", 70, D(1000), 1),))


def test_a_baseline_withdrawal_adjustment_cannot_name_a_switched_off_ira():
    ira = Account("IRA 1", "ira", D(100000), D(0), withdrawals=(Withdrawal(D(1000)),))
    kw = dict(base_withdrawal_adjust=(("IRA 1", 0, D(500)),))
    scen(ira, **kw)
    with pytest.raises(ValueError):
        scen(dataclasses.replace(ira, include=False), **kw)
