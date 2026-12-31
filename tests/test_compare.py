"""Scenario comparison (SPEC 9): baseline derivation, PV timing, heirs' tax, sign convention."""

import dataclasses
from decimal import ROUND_HALF_UP
from decimal import Decimal as D
from types import SimpleNamespace

import pytest
from test_golden_m4 import S as GOLDEN

from flywheel.engine import Account, Allocation, ClassReturns, Inherited, Mix, Person, Scenario, SSBenefit, Withdrawal, project
from flywheel.engine.compare import (
    Comparison,
    Settings,
    compare,
    derive_baseline,
    figures,
    heirs_projection,
    heirs_tax,
    present_value,
    summarize,
)
from flywheel.engine.conversions import Conversions, Schedule
from flywheel.engine.tax import year_data

r1 = lambda x: x.quantize(D(1), ROUND_HALF_UP)  # Round_To $1, halves away from zero

# Single, 73 in 2026, scheduled IRA withdrawal 1 and a conversion account with an opening balance.
PLAN = Scenario(
    start_year=2026,
    years=3,
    round_to=D(1),
    people=(Person(1953),),
    accounts=(
        Account("ira", "ira", D(500000), D("0.04"), withdrawals=(Withdrawal(D(20000), D("0.03"), 73),)),
        Account("conv", "roth", D(10000), D("0.05"), withdrawals=(Withdrawal(D(1000), D(0), 74),)),
    ),
    taxable_balance=D(100000),
    taxable_return=D("0.02"),
    qualified_share=D(0),
    living_expenses=D(30000),
    conversions=Conversions("ira", "conv", schedule=Schedule(D(40000), D("0.1"), 73), withdrawals=((2026, D(500)),)),
)


# --- baseline derivation (SPEC 9.1) ---------------------------------------------------------------------


def test_baseline_drops_conversions_keeps_the_conversion_account():
    b = derive_baseline(PLAN)
    assert b.conversions == Conversions("ira", "conv", withdrawals=((2026, D(500)),))  # none made; draws and target stay
    assert (b.accounts, b.ss, b.base_withdrawal_adjust) == (PLAN.accounts, (), ())
    rows = project(b).rows
    assert [r.conversion for r in rows] == [0, 0, 0]
    # opening 10,000 at 5%: entered draw 500 in 2026, the calculated draw 1,000 from age 74 (2027)
    # 2026: 5% x (10,000 + 9,500) / 2 = 487.5 -> 488; 2027: 5% x (9,988 + 8,988) / 2 = 474.4; 2028: 5% x (9,462 + 8,462) / 2 = 448.1
    assert [r.end["conv"] for r in rows] == [9988, 9462, 8910]
    assert [r.conversion for r in project(PLAN).rows] == [40000, 44000, 48400]  # the plan converts
    assert derive_baseline(dataclasses.replace(PLAN, conversions=None)).conversions is None


def test_baseline_is_the_plan_when_there_is_nothing_to_remove():
    s = dataclasses.replace(PLAN, conversions=None)
    c = compare(s)
    assert derive_baseline(s) == s
    assert all(getattr(c.diff, f) == 0 for f in c.diff.__dataclass_fields__)
    assert (c.years_above, c.years_below, c.heirs_benefit) == (0, 0, 0)
    assert all(d.figures.end == 0 and set(d.end.values()) == {0} for d in c.years)


def test_baseline_uses_the_primary_social_security_benefits():
    baseline_ss, plan_ss = (SSBenefit(0, D(30000), 65, cola=D(0)),), (SSBenefit(0, D(30000), 70, cola=D(0)),)
    young = dataclasses.replace(
        PLAN, people=(Person(1962),), conversions=None, accounts=(PLAN.accounts[0],), ss=baseline_ss, ss_alt=plan_ss, ss_case="alternate"
    )
    b = derive_baseline(young)
    assert (b.ss, b.ss_case) == (baseline_ss, "primary")
    assert derive_baseline(dataclasses.replace(young, ss_case="none")).ss == baseline_ss
    # born 1962 (age 64 in 2026, FRA 67): claiming at 70 pays nothing in the plan's years; claiming at 65 starts in
    # 2027 at 30,000 x (1 - 24 months x 5/9 of 1%) = 26,000
    c = compare(young)
    assert [d.figures.income for d in c.years] == [0, -26000, -26000]


def test_base_withdrawal_adjustment():
    simple = dataclasses.replace(PLAN, accounts=(PLAN.accounts[0],), conversions=None)
    s = dataclasses.replace(simple, base_withdrawal_adjust=(("ira", 0, D(-5000)),))
    b = derive_baseline(s)
    assert b.accounts[0].withdrawals == (Withdrawal(D(15000), D("0.03"), 73),)  # same ages and growth
    assert [r.scheduled for r in project(b).rows] == [15000, 15450, 15914]  # 15,450 x 1.03 = 15,913.5
    assert [r.scheduled for r in project(s).rows] == [20000, 20600, 21218]  # the plan keeps its own
    # 2026 IRA end: plan 500,000 - 18,868 (RMD) - 20,000 = 461,132, + 19,225 = 480,357; baseline withdraws 5,000 less:
    # 466,132 + 19,325 = 485,457, so plan minus baseline is -5,100
    assert compare(s).years[0].end["ira"] == -5100
    # never below nothing; an increase adds
    assert (
        derive_baseline(dataclasses.replace(simple, base_withdrawal_adjust=(("ira", 0, D(-99999)),))).accounts[0].withdrawals[0].amount == 0
    )
    assert (
        derive_baseline(dataclasses.replace(simple, base_withdrawal_adjust=(("ira", 0, D(5000)),))).accounts[0].withdrawals[0].amount
        == 25000
    )
    assert simple.accounts[0].withdrawals[0].amount == 20000


@pytest.mark.parametrize(
    "adj",
    [
        (("nope", 0, D(1)),),
        (("conv", 0, D(1)),),
        (("ira", 1, D(1)),),
        (("ira", -1, D(1)),),
        (("ira", 0, D(1)), ("ira", 0, D(2))),
        (("ira", 0, 1),),
    ],
)
def test_base_withdrawal_adjust_is_validated(adj):
    with pytest.raises(ValueError):
        dataclasses.replace(PLAN, base_withdrawal_adjust=adj)


def test_base_withdrawal_adjust_rejects_inherited_iras():
    inh = Account("inh", "ira", D(10000), D(0), inherited=Inherited(2020, "stretch"), withdrawals=(Withdrawal(D(100)),))
    with pytest.raises(ValueError):
        dataclasses.replace(PLAN, accounts=PLAN.accounts + (inh,), base_withdrawal_adjust=(("inh", 0, D(1)),))


# --- present value (SPEC 9.2, parity P3) ------------------------------------------------------------------


def test_present_value_timing_is_end_of_year():
    assert present_value([D(110)], D("1.1"), D(1)) == 100  # the first plan year is one period away, not none
    assert present_value([D(0), D(121)], D("1.1"), D(1)) == 100  # the second is two
    assert present_value([D(100), D(100)], D("1.1"), D(1)) == 174  # 90.909 + 82.645 = 173.554
    assert present_value([D("0.4")] * 3, D(1), D(1)) == 1  # one rounding of the sum (1.2), not 3 of 0.4


def test_present_value_factor_is_inflation_times_real():
    s = dataclasses.replace(GOLDEN, inflation=D(0))
    flat = compare(s, settings=Settings(discount_rate=D(0))).plan_summary
    assert (flat.ending_pv, flat.taxes_pv, flat.after_tax_income_pv) == (flat.ending, flat.taxes, flat.after_tax_income)
    p = compare(s, settings=Settings(discount_rate=D("0.03"))).plan_summary  # no inflation: 1.03^t, ending at t = N = 3
    assert p.ending_pv == r1(p.ending / D("1.03") ** 3)
    both = compare(GOLDEN, settings=Settings(discount_rate=D("0.03"))).plan_summary  # 1.02 x 1.03 = 1.0506 (golden-m4)
    assert both.ending_pv == r1(both.ending / D("1.0506") ** 3) == 1027704


def test_parity_p3_discounting():
    s = dataclasses.replace(GOLDEN, parity=True, medicare=None)
    c = compare(s, settings=Settings(discount_rate=D("0.03")))
    p = c.plan_summary
    assert p.ending_pv == r1(p.ending / D("1.02") ** 3)  # the ending portfolio: inflation alone
    assert p.taxes_pv == r1(sum(f.taxes / D("1.03") ** t for t, f in enumerate(map(figures, c.plan.rows), 1)))
    assert c.diff.ending_pv == p.ending_pv - c.baseline_summary.ending_pv  # RPM has no baseline PV; we deflate it the same way
    assert c.diff.taxes_pv == p.taxes_pv - c.baseline_summary.taxes_pv
    two = compare(s, s, Settings(discount_rate=D("0.03")))  # a second scenario is a full plan: it keeps its PV
    assert two.baseline_summary.ending_pv == p.ending_pv and two.diff.ending_pv == 0


# --- heirs' tax (SPEC 9.3) -------------------------------------------------------------------------------

HEIRS = dataclasses.replace(
    PLAN,
    conversions=None,
    qualified_share=D("0.25"),
    taxable_return=D("0.03"),
    round_to=D(1),
    accounts=PLAN.accounts + (Account("roth", "roth", D(1), D(0)), Account("inh", "ira", D(1), D(0), inherited=Inherited(2020, "stretch"))),
)


def last(**end):
    return SimpleNamespace(age=80, end={"taxable": D(0), "ira": D(0), "conv": D(0), "roth": D(0), "inh": D(0)} | end)


def test_heirs_tax_steps_round_each_time():
    h = heirs_tax(HEIRS, last(taxable=D(123457), ira=D(200000), inh=D(50001), roth=D(900000), conv=D(77777)), Settings())
    # taxable: 123,457 x 3% = 3,703.71 -> 3,704; x (1 - 0.25) x 20% = 555.6 -> 556
    assert (h.taxable_earnings, h.taxable_tax) == (3704, 556)
    # the IRA and the inherited IRA are one pool: 250,001 / 14.8 = 16,891.96 -> 16,892; x 20% = 3,378.4 -> 3,378
    assert (h.ira_balance, h.ira_rmd, h.ira_tax) == (250001, 16892, 3378)
    assert h.total == 556 + 3378  # Roth and the conversion account: no tax


def test_heirs_tax_inputs():
    st = Settings(heirs_rate=D("0.30"), heirs_divisor=D(20), heirs_returns=(("taxable", D("0.10")), ("ira", D("0.5"))))
    h = heirs_tax(HEIRS, last(taxable=D(100000), ira=D(100000)), st)
    assert (h.taxable_return, h.taxable_earnings, h.taxable_tax) == (D("0.10"), 10000, 2250)  # 10,000 x 0.75 x 30%
    assert (h.ira_rmd, h.ira_tax) == (5000, 1500)  # the IRA's own heirs' return feeds no tax
    # default: the account's final-year rate; the allocation's class mix when there is one (here after the change age)
    assert heirs_tax(HEIRS, last(taxable=D(100000)), Settings()).taxable_return == D("0.03")
    mixes = {n: Mix(D("1")) for n in ("taxable", "ira", "conv", "roth", "inh")}
    al = Allocation(
        "c",
        "o",
        ClassReturns(D("0.10"), D("0.04"), D("0.03"), D("0.01")),
        mixes,
        change_age=75,
        mixes_after={**mixes, "taxable": Mix(D("0.5"), D("0.5"))},
    )
    s = dataclasses.replace(HEIRS, allocation=al)
    assert heirs_tax(s, last(taxable=D(100000)), Settings()).taxable_return == D("0.07")  # 0.5 x 10% + 0.5 x 4%
    assert heirs_tax(s, SimpleNamespace(age=70, end=last(taxable=D(100000)).end), Settings()).taxable_return == D("0.10")


def test_heirs_tax_ignores_negative_balances():
    h = heirs_tax(HEIRS, last(taxable=D(-5000), ira=D(-1), inh=D(14800)), Settings())
    assert (h.taxable_balance, h.taxable_tax, h.ira_balance, h.ira_rmd) == (0, 0, 14800, 1000)


def test_heirs_benefit_sign_and_settings_checks():
    c = compare(GOLDEN)
    assert c.heirs_benefit == c.baseline_heirs.total - c.plan_heirs.total == -c.diff.heirs_tax > 0
    with pytest.raises(ValueError, match="unknown accounts"):
        compare(GOLDEN, settings=Settings(heirs_returns=(("nope", D("0.1")),)))
    for bad in (
        dict(heirs_rate=D("1.5")),
        dict(heirs_divisor=D(0)),
        dict(discount_rate=D(-1)),
        dict(heirs_returns=(("a", D(0)), ("a", D(0)))),
        dict(heirs_rate=0.2),
        dict(heirs_returns=(("a", 0.1),)),
        dict(heirs_pattern="fast"),
        dict(heirs_discount=D(-1)),
        dict(heirs_discount=0.02),
        dict(heirs_age=121),
    ):
        with pytest.raises(ValueError):
            Settings(**bad)


# --- heirs' tax under the 10-year rule (SPEC 9.3) --------------------------------------------------------

NO_GROWTH = (("taxable", D(0)), ("ira", D(0)), ("inh", D(0)))
SINGLE_LIFE = year_data(2026)["inherited"]["single_life"]
H10 = dataclasses.replace(HEIRS, inflation=D("0.02"))  # Round_To $1


def test_heirs_even_draw_down_and_discounting():
    # 100,000 + 50,000 inherited, no growth: 15,000 a year for 10 years, tax 20% = 3,000 a year, empty after year 10
    st = Settings(heirs_returns=NO_GROWTH, heirs_discount=D("0.05"))
    h = heirs_projection(H10, last(ira=D(100000), inh=D(50000)), st)
    assert [(y.n, y.start, y.draw, y.tax) for y in h.years][:2] == [(1, 150000, 15000, 3000), (2, 135000, 15000, 3000)]
    assert h.years[-1].draw == h.years[-1].start == 15000 and sum(y.draw for y in h.years) == 150000
    # discounted to the plan's end: 3,000 x (1/1.05 + ... + 1/1.05^10) = 3,000 x 7.7217349 = 23,165.2
    assert (h.ira_balance, h.ira_rmd, h.ira_tax, h.total) == (150000, 15000, 23165, 23165)
    # the default discount rate is the scenario's inflation (2%): 3,000 x 8.9825851 = 26,947.8
    assert heirs_projection(H10, last(ira=D(100000), inh=D(50000)), Settings(heirs_returns=NO_GROWTH)).ira_tax == 26948
    assert (
        heirs_projection(H10, last(ira=D(100000), inh=D(50000)), Settings(heirs_returns=NO_GROWTH, heirs_discount=D("0.02"))).ira_tax
        == 26948
    )
    # a discount of 0 sums the tax
    assert heirs_projection(H10, last(ira=D(100000), inh=D(50000)), Settings(heirs_returns=NO_GROWTH, heirs_discount=D(0))).ira_tax == 30000


def test_heirs_balances_grow_at_each_accounts_heirs_return():
    # IRA 100,000 at 10%, the inherited IRA 0. Year 1: draw 10,000; earns 10% x (100,000 + 90,000) / 2 = 9,500 (4.1);
    # 99,500. Year 2: draw 99,500 / 9 = 11,055.6 -> 11,056; earns 10% x (99,500 + 88,444) / 2 = 9,397.2 -> 9,397; 97,841.
    st = Settings(heirs_returns=(("ira", D("0.10")), ("inh", D(0))), heirs_discount=D(0))
    h = heirs_projection(H10, last(ira=D(100000)), st)
    assert [(y.start, y.draw, y.tax) for y in h.years[:3]] == [(100000, 10000, 2000), (99500, 11056, 2211), (97841, 12230, 2446)]
    assert h.years[-1].draw == h.years[-1].start  # year 10 empties every account
    # each account has its own return: the inherited 10,000 at 20% draws 1,000, earns 20% x (10,000 + 9,000) / 2 = 1,900, so 10,900
    st2 = Settings(heirs_returns=(("ira", D("0.10")), ("inh", D("0.20"))), heirs_discount=D(0))
    assert heirs_projection(H10, last(ira=D(100000), inh=D(10000)), st2).years[1].start == 99500 + 10900


def test_heirs_rmd_pattern_uses_single_life_then_the_rest_in_year_10():
    # age 50 in the first year after the plan: factor 36.2, then 35.2, ...; no growth, 100,000
    st = Settings(heirs_returns=NO_GROWTH, heirs_pattern="rmd", heirs_age=50, heirs_discount=D(0))
    h = heirs_projection(H10, last(ira=D(100000)), st, SINGLE_LIFE)
    # 100,000 / 36.2 = 2,762.4 -> 2,762; 97,238 / 35.2 = 2,762.4 -> 2,762; 94,476 / 34.2 = 2,762.5 -> 2,762
    assert [y.draw for y in h.years[:3]] == [2762, 2762, 2762]
    assert h.years[-1].draw == h.years[-1].start > h.years[-2].draw * 20  # the rest is left for year 10
    assert sum(y.draw for y in h.years) == 100000
    # a younger heir draws less early; an even draw would be 10,000
    young = heirs_projection(H10, last(ira=D(100000)), Settings(heirs_returns=NO_GROWTH, heirs_pattern="rmd", heirs_age=20), SINGLE_LIFE)
    assert young.years[0].draw == 1538  # 100,000 / 65.0
    # past the table's end (120, factor 1.0) the whole balance goes in year 1
    old = heirs_projection(H10, last(ira=D(100000)), Settings(heirs_returns=NO_GROWTH, heirs_pattern="rmd", heirs_age=120), SINGLE_LIFE)
    assert (old.years[0].draw, old.years[1].draw) == (100000, 0)


def test_heirs_taxable_account_is_stepped_up_and_roth_bears_no_tax():
    h = heirs_projection(H10, last(taxable=D(900000), roth=D(900000), conv=D(900000)), Settings())
    assert (h.taxable_balance, h.taxable_tax, h.ira_balance, h.ira_tax, h.total) == (900000, 0, 0, 0, 0)
    assert all(y.tax == 0 for y in h.years)
    # a negative IRA balance counts as 0
    assert heirs_projection(H10, last(ira=D(-5000), inh=D(1000)), Settings(heirs_returns=NO_GROWTH)).ira_balance == 1000


def test_summarize_projects_unless_parity_and_rmd_reads_the_table():
    p = project(GOLDEN)
    ten, h10 = summarize(GOLDEN, p, Settings(heirs_pattern="even"), parity=False)
    one, h1 = summarize(GOLDEN, p, Settings(), parity=True)
    assert one.heirs_tax == h1.total == 10062 and not h1.years  # RPM's one-year estimate, unchanged
    # worked in docs/examples/golden-m4.md: 635,610 / 10 = 63,561 in year 1; 20% = 12,712 tax
    assert (ten.heirs_tax, h10.total, h10.taxable_tax) == (145819, 145819, 0) and h10.years[0].tax == 12712
    _, hr = summarize(GOLDEN, p, Settings(heirs_pattern="rmd"), parity=False)  # table via the default data
    assert (hr.ira_rmd, hr.total) == (17558, 157402)  # 635,610 / 36.2 at age 50


def test_compare_heirs_benefit_under_the_projection():
    c = compare(GOLDEN)
    assert c.plan_heirs.total == 145819 and c.baseline_heirs.total == 212617
    assert c.heirs_benefit == 66798 == -c.diff.heirs_tax
    assert compare(dataclasses.replace(GOLDEN, parity=True)).plan_heirs.years == ()  # parity: the one-year estimate


# --- summary and comparison ---------------------------------------------------------------------------


def test_summary_lifetimes_are_sums_of_the_years():
    inh = Account("inh", "ira", D(100000), D(0), inherited=Inherited(2020, "stretch"))
    s = dataclasses.replace(PLAN, accounts=PLAN.accounts + (inh,), people=(Person(1950),), conversions=None)
    p = project(s)
    sm, _ = summarize(s, p)
    f = [figures(r) for r in p.rows]
    assert sm.inherited_rmds == sum(r.inherited_rmd for r in p.rows) > 0
    assert sm.rmds == sum(r.rmd for r in p.rows) - sm.inherited_rmds > 0  # owners and inherited kept apart
    assert sm.ending == sum(p.rows[-1].end.values()) == f[-1].end
    assert sm.federal_tax + sm.state_tax == sum(r.tax.total for r in p.rows)


def test_diff_is_plan_minus_baseline_everywhere():
    c = compare(GOLDEN)
    for name in c.diff.__dataclass_fields__:
        assert getattr(c.diff, name) == getattr(c.plan_summary, name) - getattr(c.baseline_summary, name), name
    for d, pr, br in zip(c.years, c.plan.rows, c.baseline.rows):
        assert d.figures.after_tax == figures(pr).after_tax - figures(br).after_tax
        assert d.figures.taxes == figures(pr).taxes - figures(br).taxes
        assert d.end == {k: pr.end[k] - br.end[k] for k in pr.end}


def test_two_arbitrary_scenarios():
    a = GOLDEN
    b = dataclasses.replace(GOLDEN, conversions=Conversions("ira", "conv", entered=((2026, D(100000)),)), living_expenses=D(70000))
    ab, ba = compare(a, b), compare(b, a)
    assert ab.baseline.rows == project(b).rows  # b is used as given, not re-derived
    for name in ab.diff.__dataclass_fields__:
        assert getattr(ab.diff, name) == -getattr(ba.diff, name), name
    assert (ab.years_above, ab.years_below) == (ba.years_below, ba.years_above)
    assert ab.heirs_benefit == -ba.heirs_benefit
    assert (ab.first_year, ab.last_year, ab.narrowed) == (2026, 2028, False)


def _trimmed_matches_own_projection(c, plan, other, first, last):
    """The comparison equals one run on projections cut to [first, last], and its tables cover that window."""
    assert (c.first_year, c.last_year, c.narrowed) == (first, last, True)
    for got, s in ((c.plan, plan), (c.baseline, other)):
        assert [r.year for r in got.rows] == list(range(first, last + 1))
        assert got.rows == [r for r in project(s).rows if first <= r.year <= last]
    assert [d.year for d in c.years] == list(range(first, last + 1))
    assert c.plan_summary == summarize(plan, c.plan, Settings(), plan.parity)[0]
    assert c.plan_summary.ending == sum(c.plan.rows[-1].end.values())  # the last shared year, not the plan's own last
    for name in c.diff.__dataclass_fields__:
        assert getattr(c.diff, name) == getattr(c.plan_summary, name) - getattr(c.baseline_summary, name), name


def test_different_start_years_compare_over_the_shared_years():
    later = dataclasses.replace(GOLDEN, start_year=2027, conversions=None)  # runs 2027 to 2029 against 2026 to 2028
    c = compare(GOLDEN, later)
    _trimmed_matches_own_projection(c, GOLDEN, later, 2027, 2028)


def test_different_lengths_compare_over_the_shorter_one():
    shorter = dataclasses.replace(GOLDEN, years=2, conversions=None)
    c = compare(GOLDEN, shorter)
    _trimmed_matches_own_projection(c, GOLDEN, shorter, 2026, 2027)


def test_death_that_shortens_one_horizon_compares_over_the_shorter_one():
    died = dataclasses.replace(GOLDEN, people=(Person(1953, death_age=74),), conversions=None)  # ends after 2027
    assert len(project(died).rows) == 2 != len(project(GOLDEN).rows)
    assert died.years == GOLDEN.years
    _trimmed_matches_own_projection(compare(GOLDEN, died), GOLDEN, died, 2026, 2027)
    c = compare(died)  # a derived baseline shares the death age, so the window is the whole projection
    assert not c.narrowed and [d.year for d in c.years] == [2026, 2027]
    assert c.plan_summary.ending == c.baseline_summary.ending + c.diff.ending


def test_scenarios_with_no_shared_year_are_refused():
    with pytest.raises(ValueError, match="share no year"):
        compare(GOLDEN, dataclasses.replace(GOLDEN, start_year=2040, conversions=None))


def test_accounts_missing_from_one_case_count_as_zero():
    a = dataclasses.replace(GOLDEN, conversions=None, accounts=(GOLDEN.accounts[0],))
    c = compare(GOLDEN, a)
    assert list(c.years[0].end) == ["taxable", "ira", "conv"]
    assert c.years[0].end["conv"] == c.plan.rows[0].end["conv"]


# --- one-off expense and AGI adjustments (SPEC 6, 8 step 1, 9.1) ----------------------------------------


def test_expense_adjustment_hits_its_year_only_and_leaves_the_living_base_alone():
    plain = project(PLAN).rows
    adj = project(dataclasses.replace(PLAN, expense_adjustments=((2027, D(5000)),))).rows
    assert [r.living_expenses for r in adj] == [r.living_expenses for r in plain]  # not carried into the next year's base
    assert [r.temporary_expenses - p.temporary_expenses for r, p in zip(adj, plain)] == [0, 5000, 0]
    assert adj[0].end == plain[0].end
    assert adj[1].start == plain[1].start and adj[1].end["taxable"] < plain[1].end["taxable"] - 4900  # paid from taxable


def test_expense_adjustment_inflates_nothing_and_may_be_negative():
    s = dataclasses.replace(PLAN, inflation=D("0.1"), expense_adjustments=((2026, D(-2000)), (2027, D("1234.4"))))
    rows, plain = project(s).rows, project(dataclasses.replace(s, expense_adjustments=())).rows
    assert [r.temporary_expenses for r in rows] == [-2000, 1234, 0]  # rounded to Round_To ($1 here), never inflated
    assert [r.living_expenses for r in rows] == [r.living_expenses for r in plain]


def test_agi_adjustment_moves_agi_and_is_not_cash():
    plain = project(PLAN).rows
    rows = project(dataclasses.replace(PLAN, agi_adjustments=((2028, D(7000)),))).rows  # last year: no later year feels the extra tax
    assert [r.tax.agi - p.tax.agi for r, p in zip(rows, plain)] == [0, 0, 7000]
    assert rows[2].tax.total > plain[2].tax.total
    assert rows[2].flows["ira"] == plain[2].flows["ira"]  # no cash moved but the tax
    assert rows[2].start == plain[2].start


def test_agi_adjustment_feeds_taxable_ss_and_medicare_magi():
    from flywheel.engine import MedicareConfig

    empty = (Account("ira", "ira", D(0), D(0)),)  # no RMD: provisional income starts below the SS base amount
    base = dataclasses.replace(
        PLAN, accounts=empty, ss=(SSBenefit(0, D(30000), 66, current=D(30000)),), conversions=None, medicare=MedicareConfig()
    )
    ss = lambda s: [r.household.ss_taxable for r in project(s).rows]
    assert ss(dataclasses.replace(base, agi_adjustments=((2026, D(20000)),)))[0] > ss(base)[0]
    a = project(base).rows[0].medicare.magi
    b = project(dataclasses.replace(base, agi_adjustments=((2026, D(20000)),))).rows[0].medicare.magi
    assert b - a >= 20000


def test_adjustment_years_must_be_unique():
    for f in ("expense_adjustments", "agi_adjustments"):
        with pytest.raises(ValueError):
            dataclasses.replace(PLAN, **{f: ((2027, D(1)), (2027, D(2)))})


def test_baseline_keeps_both_adjustments():
    s = dataclasses.replace(PLAN, expense_adjustments=((2027, D(5000)),), agi_adjustments=((2028, D(900)),))
    b = derive_baseline(s)
    assert b.expense_adjustments == s.expense_adjustments and b.agi_adjustments == s.agi_adjustments
    rows = project(b).rows
    assert (
        rows[1].temporary_expenses == 5000
        and rows[2].tax.agi - project(derive_baseline(dataclasses.replace(s, agi_adjustments=()))).rows[2].tax.agi == 900
    )


# --- break-even (SPEC 9.2) ----------------------------------------------------------------------------------


def _steps(*diffs, first=2030):
    years = [SimpleNamespace(year=first + i) for i in range(len(diffs))]
    return SimpleNamespace(years=years, value_diff=[D(x) for x in diffs])


def test_break_even_is_the_first_year_of_the_final_run_ahead():
    be = lambda *d: Comparison.break_even.fget(_steps(*d))
    assert be(-5, -1, 3, 8) == 2032  # ahead from the third year on
    assert be(2, -1, 3, 8) == 2032  # ahead early, behind in 2031: the break-even is where it stays ahead
    assert be(1, 2, 3) == 2030  # ahead from the first year
    assert be(-5, 4, 0) is None  # level in the last year is not ahead
    assert be(-5, -4, -3) is None and be(0, 0, 0) is None


def test_break_even_year_of_a_conversion_plan():
    # GOLDEN's 900k IRA (5%), 200k converted in 2026, 12 years: behind on value (portfolio less heirs' tax) through 2035, ahead from 2036.
    s = dataclasses.replace(GOLDEN, years=12, conversions=Conversions("ira", "conv", entered=((2026, D(200000)),)))
    c = compare(s)
    assert [d > 0 for d in c.value_diff] == [False] * 10 + [True] * 2 and c.break_even == 2036
    assert c.value_diff[-1] == c.diff.ending + c.heirs_benefit  # the last year is the summary's net
    assert compare(dataclasses.replace(s, years=3)).break_even is None  # the plan ends before it pays back: never
    assert compare(dataclasses.replace(s, conversions=None)).value_diff == [0] * 12  # nothing to compare


def test_break_even_value_uses_younger_heirs_for_an_earlier_year():
    # "rmd" pattern, heirs' age 50 in the year after the plan: in 2026, two years before the last (2028), they are 48.
    from flywheel.engine.compare import _heirs

    st = Settings(heirs_pattern="rmd", heirs_age=50)
    s = dataclasses.replace(GOLDEN, conversions=Conversions("ira", "conv", entered=((2026, D(200000)),)))
    c = compare(s, settings=st)

    def gap(age):  # plan minus baseline value in the first year, the heirs' age as given
        at = dataclasses.replace(st, heirs_age=age)
        p, b = c.plan.rows[0], c.baseline.rows[0]
        return (sum(p.end.values(), D(0)) - _heirs(s, p, at, False).total) - (
            sum(b.end.values(), D(0)) - _heirs(derive_baseline(s), b, at, False).total
        )

    assert c.value_diff[0] == gap(48) != gap(50)
    assert c.value_diff[-1] == c.diff.ending + c.heirs_benefit  # the last year uses the setting as is
