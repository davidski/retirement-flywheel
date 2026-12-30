import dataclasses
from decimal import Decimal as D

import pytest

from flywheel.engine import Account, Inherited, Person, Scenario, Withdrawal, project, year_data
from flywheel.engine import inherited as inh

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
    assert inh.rmd(a, 2026, 1907, D(1100), d, r, False) == 1000  # age 119: 1,100 / 1.1
    assert inh.rmd(a, 2027, 1907, D(55), d, r, False) == 55  # age 120: factor 0.1 < 1, whole balance
    assert inh.rmd(a, 2025, 1907, D(55), d, r, False) == 0  # age 118: before the first RMD age
    assert inh.rmd(a, 2026, 1907, D(0), d, r, False) == 0
    # ages past the table use its last factor (1.0 at 120+): the whole balance
    assert inh.rmd(h(rule="stretch", first_rmd_age=130, year=2024), 2026, 1890, D(50), d, r, False) == 50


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


def test_p4_arriving_in_plan_skips_entry_one_and_empties_a_year_early():
    s = scen(h(balance=90000, year=2027), years=12)
    e = ends(s)
    assert e[2037] == 0 and e[2036] == D(9000)  # default: entry 10 in 2037 = year inherited + 10
    par = ends(dataclasses.replace(s, parity=True))
    assert par[2036] == 0 and par[2035] > 0  # P4: the arrival year is year 1, entry 10 lands in 2036
    assert par[2027] == 90000 and par[2028] == D(80000)  # entry 2 (1/9) in 2028; nothing in 2027


def test_p4_inherited_in_plan_year_one_opens_with_balance():
    s = scen(h(balance=100000, rate="0.05", year=2026), years=2)
    r = project(s).rows[0]
    assert (r.start["h"], r.rmd, r.earnings["h"]) == (0, 0, 0)
    r = project(dataclasses.replace(s, parity=True)).rows[0]
    assert r.start["h"] == 100000 and r.inherited_rmd == 10000  # entry 1 (1/10), full-year-1 earnings run
    assert r.earnings["h"] == D("0.05") * (100000 + 90000) / 2


def test_p4_before_plan_counts_inheritance_year_as_year_one():
    s = scen(h(balance=100000, year=2025), years=1)  # default: 2026 is year 1 after the inheritance
    assert project(s).rows[0].inherited_rmd == 10000
    assert project(dataclasses.replace(s, parity=True)).rows[0].inherited_rmd == D("11111.11")  # entry 2 (1/9)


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
