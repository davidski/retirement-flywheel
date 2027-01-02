"""Fill-to-target Roth conversions (SPEC 7.6.1). Synthetic households; figures hand-checked from flywheel.data/2026.toml."""

import dataclasses
from decimal import Decimal as D

import pytest

from flywheel.engine import Account, IncomeStream, MedicareConfig, Person, Scenario, SSBenefit, Withdrawal, derive_baseline, project
from flywheel.engine.conversions import Contribution, Conversions, Fill, Schedule, fill_search
from flywheel.engine.medicare import AcaConfig
from flywheel.engine.serialize import dumps, loads

STEP = D(100)


def scen(fill=None, ira=600000, born=1960, years=1, conv=None, **kw):
    """One person, 66 in 2026 by default, a traditional IRA and a conversion account, no taxable return."""
    base = dict(
        start_year=2026,
        years=years,
        people=(Person(born),),
        accounts=(Account("ira", "ira", D(ira), D(0)), Account("conv", "roth", D(0), D(0))),
        taxable_balance=D(100000),
        taxable_return=D(0),
        qualified_share=D(0),
        conversions=Conversions("ira", "conv", fills=(fill,) if fill else (), **(conv or {})),
    )
    return Scenario(**{**base, **kw})


def conv(s):
    return [r.conversion for r in project(s).rows]


def test_bracket_top_of_12_percent():
    # 65+ filer, no other income: deduction 16,100 + 2,050 + senior 6,000 = 24,150, rounded to 24,200 (3.2); the senior
    # amount is whole under its $75,000 phase-out. AGI 74,600 gives taxable 50,400, the top of the 12% bracket.
    p = project(scen(Fill("bracket", D("0.12"))))
    assert [r.conversion for r in p.rows] == [D(74600)] and p.rows[0].tax.ordinary_taxable == D(50400)
    assert p.warnings == []


def test_bracket_top_of_22_percent_through_the_senior_phase_out():
    # AGI 126,700: senior deduction 6,000 - 6% x 51,700 = 2,898; deduction 18,150 + 2,898 rounds to 21,000; taxable 105,700.
    # One more step (126,800) gives 105,800, over the top of the 22% bracket (105,700).
    p = project(scen(Fill("bracket", D("0.22"))))
    assert p.rows[0].conversion == D(126700) and p.rows[0].tax.ordinary_taxable == D(105700)
    assert conv(scen(conv=dict(entered=((2026, D(126800)),))))[0] == D(126800)
    assert project(scen(conv=dict(entered=((2026, D(126800)),)))).rows[0].tax.ordinary_taxable == D(105800)


def test_irmaa_tiers_equal_stays_below_and_top_tier_starts_at_its_own():
    med = dict(medicare=MedicareConfig())
    assert conv(scen(Fill("irmaa", D(0)), **med)) == [D(109000)]  # MAGI = AGI, no surcharge up to and including 109,000
    p = project(scen(Fill("irmaa", D(1)), **med))
    assert p.rows[0].conversion == D(137000)
    assert conv(scen(Fill("irmaa", D(4)), **med)) == [D(499900)]  # tier 5 starts AT 500,000: one step below
    assert project(scen(Fill("irmaa", D(4)), **med)).rows[0].medicare.magi == D(499900)


def test_irmaa_uses_the_years_own_joint_thresholds():
    s = scen(Fill("irmaa", D(0)), medicare=MedicareConfig(), people=(Person(1960), Person(1960)))
    assert conv(s) == [D(218000)]  # MFJ tier-0 threshold


def test_aca_limit_is_a_share_of_the_poverty_guideline():
    s = scen(Fill("aca", D("2.5")), born=1965, medicare=MedicareConfig())  # 61: under 65
    assert conv(s) == [D(39100)]  # 2.5 x 15,650 = 39,125, down to Round_To
    p = project(dataclasses.replace(s, conversions=Conversions("ira", "conv", fills=(Fill("aca", D(4)),))))
    assert p.rows[0].conversion == D(62600) and p.rows[0].aca_eligible == (False,)  # exactly 400% is not "below" it


def test_aca_fill_needs_no_medicare_model():
    s = scen(Fill("aca", D("2.5")), born=1965)  # no Medicare inputs, no ACA block
    assert s.medicare is None and conv(s) == [D(39100)]
    assert conv(dataclasses.replace(s, medicare=MedicareConfig())) == [D(39100)]  # the same with the Medicare model on
    s2 = scen(Fill("aca", D(4)), born=1965, aca=AcaConfig((D(9000),)))  # with the credit: the target and the credit share the MAGI
    r = project(s2).rows[0]
    assert r.conversion == D(62600) and r.aca.magi == D(62600) and r.aca.credit > 0


def test_aca_magi_counts_nontaxable_social_security():
    s = scen(Fill("aca", D(4)), born=1960, medicare=MedicareConfig(), ss=(SSBenefit(0, current=D(24000)),))
    r = project(s).rows[0]
    nontaxable = D(24000) - r.household.ss_taxable
    assert r.medicare.magi + nontaxable <= D(4) * D(15650)
    r2 = project(dataclasses.replace(s, conversions=Conversions("ira", "conv", entered=((2026, r.conversion + STEP),)))).rows[0]
    assert r2.medicare.magi + D(24000) - r2.household.ss_taxable > D(4) * D(15650)


def test_fixed_agi_target_not_indexed_and_indexed():
    pension = (IncomeStream("pension", D(20000)),)
    assert conv(scen(Fill("agi", D(80000)), years=2, incomes=pension)) == [D(60000), D(60000)]
    assert conv(scen(Fill("agi", D(80000), change=D("0.1")), years=2, incomes=pension)) == [D(60000), D(68000)]


def test_cap_binds_at_what_the_ira_holds():
    p = project(scen(Fill("bracket", D("0.22")), ira=30000))
    assert p.rows[0].conversion == D(30000) and p.rows[0].end["ira"] == 0
    assert any("fill limited to 30000" in w for w in p.warnings)
    # the 7.6 cap is balance + contributions - RMD - SPIA - scheduled withdrawal 1
    s = scen(Fill("bracket", D("0.22")), ira=40000)
    s = dataclasses.replace(s, accounts=(dataclasses.replace(s.accounts[0], withdrawals=(Withdrawal(D(5000)),)), s.accounts[1]))
    assert conv(s) == [D(35000)]


def test_target_already_exceeded_warns_and_converts_nothing():
    p = project(scen(Fill("bracket", D("0.12")), incomes=(IncomeStream("pension", D(90000)),)))
    assert p.rows[0].conversion == 0 and any("fill target already exceeded" in w for w in p.warnings)


def test_entered_and_calculated_amounts_are_a_floor():
    f = Fill("bracket", D("0.12"))
    assert conv(scen(f, conv=dict(entered=((2026, D(10000)),)))) == [D(74600)]  # fill tops up
    p = project(scen(f, conv=dict(entered=((2026, D(90000)),))))  # entered already over the target: kept, warned
    assert p.rows[0].conversion == D(90000) and any("already exceeded" in w for w in p.warnings)
    # a calculated series grows from its own uncapped amounts, not from what the fill converted
    s = scen(Fill("agi", D(80000)), years=3, conv=dict(schedule=Schedule(D(70000), D("0.5"))))
    assert conv(s) == [D(80000), D(105000), D(157500)]  # 70,000 < 80,000 -> 80,000; floors 105,000 and 157,500 exceed the target


def test_age_range():
    s = scen(Fill("agi", D(80000), start_age=67, end_age=67), years=3)
    assert conv(s) == [0, D(80000), 0]  # person is 66, 67, 68


def test_circular_case_with_automatic_withdrawals_and_social_security():
    """Conversion tax is paid from a small taxable account, so automatic withdrawals grow with it, which adds IRA income
    and taxable-account earnings: the target must hold after that loop settles, and one more step must break it."""
    fill = Fill("bracket", D("0.22"))
    s = scen(
        fill,
        born=1958,
        taxable_balance=D(20000),
        taxable_return=D("0.05"),
        auto_withdrawals=True,
        taxable_minimum=D(20000),
        living_expenses=D(30000),
        ss=(SSBenefit(0, current=D(30000)),),
        years=2,
    )
    p = project(s)
    top = D(105700)
    r = p.rows[0]
    assert r.automatic > 0 and r.iterations > 1  # the loop ran inside the search
    assert r.tax.ordinary_taxable <= top
    over = project(
        dataclasses.replace(s, conversions=Conversions("ira", "conv", entered=tuple((x.year, x.conversion + STEP) for x in p.rows)))
    )
    assert over.rows[0].tax.ordinary_taxable > top
    # the same conversion entered by hand settles to the same year
    hand = project(dataclasses.replace(s, conversions=Conversions("ira", "conv", entered=tuple((x.year, x.conversion) for x in p.rows))))
    assert [x.tax for x in hand.rows] == [x.tax for x in p.rows] and [x.end for x in hand.rows] == [x.end for x in p.rows]


def test_trials_leave_no_state_behind():
    """Contributions and scheduled withdrawals grow year to year: re-running the year must not grow them twice."""
    acct = Account(
        "ira", "ira", D(600000), D(0), withdrawals=(Withdrawal(D(1000), D("0.1")),), contribution=Contribution(D(2000), D("0.1"))
    )
    plain = scen(None, years=4)
    plain = dataclasses.replace(plain, accounts=(acct, plain.accounts[1]), conversions=None)
    filled = dataclasses.replace(plain, conversions=Conversions("ira", "conv", fills=(Fill("bracket", D("0.12")),)))
    a, b = project(plain).rows, project(filled).rows
    assert [r.contributions for r in a] == [r.contributions for r in b] and [r.scheduled for r in a] == [r.scheduled for r in b]
    assert [w for w in project(filled).warnings if "capped" in w] == []


def test_no_fill_changes_nothing_and_the_baseline_has_none():
    base = scen(None, conv=dict(entered=((2026, D(5000)),)), years=3)
    off = dataclasses.replace(
        base, conversions=dataclasses.replace(base.conversions, fills=(Fill("agi", D(1), start_age=99),))
    )  # never active
    a, b = project(base), project(off)
    assert a.rows == b.rows and a.warnings == b.warnings
    plan = scen(Fill("bracket", D("0.12")), years=2)
    assert conv(derive_baseline(plan)) == [0, 0] and derive_baseline(plan).conversions.fills == ()


@pytest.mark.parametrize(
    "fill",
    [
        lambda: Fill("nope", D(1)),
        lambda: Fill("bracket", D("1.2")),
        lambda: Fill("irmaa", D(5)),
        lambda: Fill("irmaa", D("1.5")),
        lambda: Fill("aca", D(0)),
        lambda: Fill("agi", D(1), start_age=70, end_age=60),
    ],
)
def test_invalid_fills(fill):
    with pytest.raises(ValueError):
        fill()


def test_scenario_rejects_unusable_fills():
    for f in (
        Fill("bracket", D("0.37")),
        Fill("bracket", D("0.2")),
        Fill("irmaa", D(1)),
    ):  # top rate; no such rate; no Medicare inputs
        with pytest.raises(ValueError):
            scen(f)


def test_fill_round_trips_through_json():
    s = scen(Fill("agi", D(80000), 65, 75, D("0.02")))
    assert loads(dumps(s))[0] == s


def run_search(measure, cap=D(800000)):
    """Drive fill_search against a rising `measure(conversion)` with target 0; returns (conversion, outcome, trials)."""
    g, trials, floor = fill_search(STEP), 0, None
    floor = next(g)
    while True:
        trials += 1
        c = min(floor, cap)
        try:
            floor = g.send((measure(c) <= 0, c, -measure(c)))
        except StopIteration as e:
            return c, e.value, trials


@pytest.mark.parametrize("room", [-1, 0, 1, 99, 100, 1234, 777700, 10**6])
@pytest.mark.parametrize("slope", [D(1), D("1.85"), D("0.4")])
def test_search_finds_the_largest_multiple_that_holds(room, slope):
    c, outcome, trials = run_search(lambda c: slope * c - room)  # measure = slope x conversion, target `room`
    cap = D(800000)
    want = D(0) if room < 0 else min(cap, (D(room) / slope) // STEP * STEP)
    assert c == want and trials <= 20
    assert outcome == ("over" if room < 0 else "capped" if slope * cap <= room else "ok")


def test_search_handles_kinks_and_a_deduction_zone():
    """Piecewise-linear measures (brackets, taxable Social Security, a deduction absorbing the first dollars)."""
    zone = lambda c: max(D(0), c - 24200) * D("1.85") if c < 60000 else (60000 - 24200) * D("1.85") + (c - 60000) * D("1.06") - 100000
    for target in (30000, 70000, 120000):
        f = lambda c, target=target: zone(c) - target
        c, outcome, trials = run_search(f)
        assert f(c) <= 0 < f(c + STEP) and outcome == "ok" and trials <= 20, (target, c, trials)


def test_search_trial_counts_stay_small_on_a_straight_measure():
    assert run_search(lambda c: c - 74600)[2] <= 5
    assert run_search(lambda c: D("1.06") * c - 126745)[2] <= 8


def test_aca_target_and_credit_share_magi_and_guideline():
    """Fill to 400%: the credit still applies there and is lost one step higher (6.2); the net premium, paid from
    taxable, is part of every trial (here through automatic withdrawals)."""
    s = scen(
        Fill("aca", D(4)),
        born=1965,
        aca=AcaConfig((D(9000),), in_expenses=True),
        auto_withdrawals=True,
        taxable_balance=D(5000),
        taxable_minimum=D(5000),
    )
    r = project(s).rows[0]
    limit = D(4) * D(15650)
    assert r.automatic > 0 and r.aca.magi <= limit and r.aca.credit > 0  # automatic withdrawals add IRA income: the fill is below 62,600
    over = project(dataclasses.replace(s, conversions=Conversions("ira", "conv", entered=((2026, r.conversion + STEP),)))).rows[0]
    assert over.aca.magi > limit and over.aca.credit == 0


def test_no_cap_warning_when_the_ira_is_empty():
    s = scen(Fill("agi", D(80000)), ira=30000, years=2)
    assert [w for w in project(s).warnings if "fill limited" in w] == [
        "2026: fill limited to 30000, all the ira can convert; the target has room left"
    ]


def test_fill_search_candidates_stay_on_the_grid_above_an_off_grid_floor():
    """Review finding: an existing 0.50 conversion with a $1 grid and room for 2.00 must give 2.00, not 1.50."""
    from decimal import Decimal as D

    from flywheel.engine.conversions import fill_search

    limit = D(2)
    g = fill_search(D(1))
    x = next(g)
    try:
        while True:
            c = max(x, D("0.5"))  # the conversion is never below the entered amount
            x = g.send((c <= limit, c, limit - c))
    except StopIteration as e:
        assert e.value == "ok"
    assert max(x, D("0.5")) == D(2)


def test_trials_do_not_compound_living_expenses():
    """Review finding: each fill trial re-applied inflation to the year's living expenses."""
    plain = scen(None, years=4, living_expenses=D(40000), inflation=D("0.03"), conversions=None)
    filled = scen(Fill("bracket", D("0.12")), years=4, living_expenses=D(40000), inflation=D("0.03"))
    assert [r.living_expenses for r in project(filled).rows] == [r.living_expenses for r in project(plain).rows]


def test_a_bracket_fill_needs_a_top_in_every_plan_year_under_a_law_change():
    from flywheel.engine import LawChange

    sunset = LawChange(2028, rates=tuple(D(r) for r in ("0.10", "0.15", "0.25", "0.28", "0.33", "0.35", "0.396")))
    ok = scen(Fill("bracket", D("0.10")), years=4, law_change=sunset)  # 10% has a top before and after
    assert len(project(ok).rows) == 4
    for rate in ("0.12", "0.22"):  # gone from 2028: refused up front, not a crash in that year
        with pytest.raises(ValueError):
            scen(Fill("bracket", D(rate)), years=4, law_change=sunset)
    with pytest.raises(ValueError):  # a change after the plan's last year is refused by its own rule
        scen(Fill("bracket", D("0.22")), years=2, law_change=sunset)


def test_a_fill_year_matches_the_same_plan_with_its_conversions_entered():
    """Trials share nothing: a growing withdrawal, a step change and inflation come out as if the found amounts were entered."""
    kw = dict(years=4, living_expenses=D(40000), inflation=D("0.03"), steps=((67, D("-0.1")),))
    wd = (Withdrawal(D(5000), D("0.05")),)
    ira = Account("ira", "ira", D(600000), D(0), withdrawals=wd)
    accts = (ira, Account("conv", "roth", D(0), D(0)))
    filled = project(scen(Fill("bracket", D("0.12")), accounts=accts, **kw))
    entered = tuple((r.year, r.conversion) for r in filled.rows)
    assert all(c for _, c in entered)  # every year converts, so every year runs trials
    fixed = project(scen(None, accounts=accts, conv=dict(entered=entered), **kw))
    assert [dataclasses.replace(r, fill_by=None) for r in filled.rows] == fixed.rows  # what set each amount is the one difference
