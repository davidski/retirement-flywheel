"""Early-withdrawal penalty and the early Roth warning (SPEC 8.4). Synthetic households; figures hand-checked from flywheel/data/2027.toml
(single: standard deduction 16,600; 10% bracket to 12,800 of taxable income)."""

import dataclasses
from decimal import Decimal as D

import pytest

from flywheel.app import views
from flywheel.engine import Account, Inherited, Person, Scenario, Withdrawal, compare, project
from flywheel.engine.conversions import Conversions, Qcd
from flywheel.engine.core import early_months

CENT = D("0.01")


def scen(accounts, birth=1968, **kw):
    base = dict(
        start_year=2027,
        years=3,
        people=(Person(birth, birth_month=7),),  # born in July: 59 1/2 is on Jan 1 of the age-60 year, so age 59 is all penalized
        accounts=accounts,
        taxable_balance=D(100000),
        taxable_return=D(0),
        qualified_share=D(0),
        living_expenses=D(30000),
        round_to=CENT,
    )
    return Scenario(**{**base, **kw})


def ira(**kw):
    return Account("ira", "ira", D(300000), D(0), **kw)


def roth(**kw):
    return Account("roth", "roth", D(100000), D(0), **kw)


W20 = Withdrawal(D(20000), start_age=50)


def test_penalty_stops_the_year_the_age_is_60():
    # born 1968: 59 in 2027 and 60 in 2028 (age is the age reached in the year; a half-year is met at 60, as for QCDs at 70 1/2)
    p = project(scen((ira(withdrawals=(W20,)),), years=2))
    assert [(r.age, r.tax.penalty, r.penalty) for r in p.rows] == [(59, D(2000), D(2000)), (60, 0, 0)]
    assert p.rows[0].tax.total == p.rows[0].tax.ordinary_tax + D(2000)  # inside the year's total, paid from taxable
    assert p.rows[0].end["taxable"] == D(100000) + 20000 - 30000 - p.rows[0].tax.total


def test_two_schedules_and_two_owners_each_by_own_age():
    a = Account("a", "ira", D(300000), D(0), withdrawals=(Withdrawal(D(10000)), Withdrawal(D(5000))))
    b = Account("b", "ira", D(300000), D(0), owner=1, withdrawals=(Withdrawal(D(8000)),))
    p = project(scen((a, b), people=(Person(1968, birth_month=7), Person(1960)), years=1))  # 59 and 67
    assert p.rows[0].tax.penalty == D(1500)  # only person 1's 15,000


def test_automatic_draw_is_penalized_and_sized_to_cover_it():
    s = scen((ira(),), years=1, taxable_balance=D(10000), living_expenses=D(40000), auto_withdrawals=True, taxable_minimum=D(5000))
    (r,) = project(s).rows
    assert r.automatic > 0 and abs(r.tax.penalty - r.automatic * D("0.10")) <= CENT / 2
    assert abs(r.end["taxable"] - 5000) <= 1  # the penalty is in the solve, so the minimum still holds
    (old,) = project(
        scen(
            (ira(),),
            birth=1960,
            years=1,
            taxable_balance=D(10000),
            living_expenses=D(40000),
            auto_withdrawals=True,
            taxable_minimum=D(5000),
        )
    ).rows
    assert old.tax.penalty == 0 and old.automatic < r.automatic  # same plan at 67 needs less


def test_automatic_draw_from_a_roth_is_not_penalized():
    s = scen((roth(),), years=1, taxable_balance=D(0), auto_withdrawals=True)
    (r,) = project(s).rows
    assert r.automatic > 0 and r.tax.penalty == 0


def test_inherited_ira_is_exempt():
    inh = Account("inh", "ira", D(200000), D(0), inherited=Inherited(2025, "stretch"), withdrawals=(Withdrawal(D(15000)),))
    p = project(scen((inh,), birth=1980, years=2))
    assert all(r.rmd > 0 and r.scheduled == 15000 and r.tax.penalty == 0 for r in p.rows)
    auto = project(scen((inh,), birth=1980, years=1, taxable_balance=D(0), auto_withdrawals=True))
    assert auto.rows[0].automatic > 0 and auto.rows[0].tax.penalty == 0


def test_roth_conversion_is_exempt():
    conv = Account("conv", "roth", D(0), D(0))
    c = Conversions("ira", "conv", entered=((2027, D(40000)),))
    p = project(scen((ira(), conv), years=1, conversions=c))
    assert p.rows[0].conversion == 40000 and p.rows[0].tax.agi == 40000 and p.rows[0].tax.penalty == 0


def test_qcd_is_exempt():
    p = project(scen((ira(),), birth=1950, years=1, qcds=(Qcd("ira", 77, D(5000), 1),)))
    assert p.rows[0].qcd == 5000 and p.rows[0].tax.penalty == 0
    young = project(scen((ira(),), years=1, qcds=(Qcd("ira", 50, D(5000), 1),)))  # before 70 1/2: none paid
    assert young.rows[0].qcd == 0 and young.rows[0].tax.penalty == 0


def test_rmd_owner_is_never_under_59():
    p = project(scen((ira(),), birth=1952, years=1))
    assert p.rows[0].rmd > 0 and p.rows[0].tax.penalty == 0


def test_survivor_under_59_keeps_owner_penalty_base():
    # person 1 (67) dies after 2027; person 2 (born 1970, 58 in 2028) takes the IRA, and its scheduled draw is judged on their age
    p = project(scen((ira(withdrawals=(W20,)),), birth=1960, people=(Person(1960, death_age=67), Person(1970)), years=2))
    assert [r.tax.penalty for r in p.rows] == [0, D(2000)]


# --- birth month: 59 1/2 falls on the 1st of month m + 6 (SPEC 8.4) ---------------------------------------------

# born 1968: age 59 in 2027, 60 in 2028. Penalized months: age 59 -> m + 5 (at most 12); age 60 -> m - 7 (at least 0).
# The draw is 20,000 a year, so the penalty is 10% x 20,000 x months / 12.
MONTHS = [
    (1, D("1000"), D("0")),  # 6/12 in 2027
    (6, D("1833.33"), D("0")),  # 11/12 in 2027: 59 1/2 is Dec 1
    (7, D("2000"), D("0")),  # all of 2027; 59 1/2 is Jan 1 2028, so none of 2028
    (12, D("2000"), D("833.33")),  # all of 2027; 5/12 of 2028: 59 1/2 is Jun 1
]


@pytest.mark.parametrize("m, pen59, pen60", MONTHS)
def test_penalty_is_pro_rata_to_the_months_before_59_and_a_half(m, pen59, pen60):
    p = project(scen((ira(withdrawals=(W20,)),), people=(Person(1968, birth_month=m),), years=2))
    assert [r.tax.penalty for r in p.rows] == [pen59, pen60] and [r.penalty for r in p.rows] == [pen59, pen60]
    assert [r.tax.total - r.tax.ordinary_tax for r in p.rows] == [pen59, pen60]  # the penalty is inside the total


def test_penalty_months_run_from_zero_to_twelve_around_59_and_a_half():
    ew = dict(age=D("59.5"))
    assert [early_months(ew, 58, m) for m in (1, 12)] == [12, 12]
    assert [early_months(ew, 59, m) for m in range(1, 13)] == [6, 7, 8, 9, 10, 11, 12, 12, 12, 12, 12, 12]
    assert [early_months(ew, 60, m) for m in range(1, 13)] == [0, 0, 0, 0, 0, 0, 0, 1, 2, 3, 4, 5]
    assert early_months(ew, 61, 12) == 0


def test_a_blank_birth_month_is_january():
    assert project(scen((ira(withdrawals=(W20,)),), people=(Person(1968),), years=1)).rows[0].tax.penalty == D(1000)


def test_survivor_is_judged_on_their_own_birth_month():
    # person 1 (born 1960, month 1) dies after 2027; person 2 (born 1969, month 12) is 59 in 2028 and 60 in 2029
    people = (Person(1960, death_age=67), Person(1969, birth_month=12))
    p = project(scen((ira(withdrawals=(W20,)),), people=people, years=3))
    assert [r.tax.penalty for r in p.rows] == [0, D(2000), D("833.33")]


def test_automatic_draw_penalty_is_pro_rata_inside_the_solve():
    # born 1967, month 12: age 60 in 2027, and 5/12 of the year is before 59 1/2 (the golden example, B2)
    s = scen((ira(),), people=(Person(1967, birth_month=12),), years=1, taxable_balance=D(10000), living_expenses=D(40000), round_to=D(100))
    s = dataclasses.replace(s, auto_withdrawals=True)
    (r,) = project(s).rows
    assert (r.automatic, r.tax.penalty, r.end["taxable"], r.iterations) == (D(33100), D(1400), 0, 4)
    # born in January at 59 (6/12): the draw is larger than with no penalty and smaller than with all of it
    (h,) = project(dataclasses.replace(s, people=(Person(1968, birth_month=1),))).rows
    assert (h.automatic, h.tax.penalty, h.end["taxable"]) == (D(33500), D(1700), 0)
    (full,) = project(dataclasses.replace(s, people=(Person(1968, birth_month=7),))).rows
    (none,) = project(dataclasses.replace(s, people=(Person(1960),))).rows
    assert none.automatic < r.automatic < h.automatic < full.automatic


def test_parity_leaves_the_penalty_out():
    p = project(scen((ira(withdrawals=(W20,)),), years=1, parity=True))
    assert p.rows[0].tax.penalty == 0
    assert p.rows[0].tax.total == p.rows[0].tax.ordinary_tax


def test_excluded_taxes_exclude_the_penalty():
    p = project(scen((ira(withdrawals=(W20,)),), years=1, exclude_taxes=True))
    assert p.rows[0].tax.penalty == 0 and p.rows[0].tax.total == 0


def test_summary_counts_the_penalty_in_taxes_and_present_value():
    s = scen((ira(withdrawals=(W20,)),), years=2)
    c = compare(s)
    p = c.plan_summary
    assert p.penalty == D(2000) and p.federal_tax == D(340 + 340) + 2000 and p.taxes == p.federal_tax + p.state_tax
    assert p.taxes_pv > D(340 + 340)
    assert c.baseline_summary.penalty == D(2000)  # the baseline has the same draws


def test_no_penalty_outputs_are_unchanged():
    # nothing under 59 1/2: no column, no detail line, no warning
    s = scen((ira(withdrawals=(W20,)),), birth=1960, years=2)
    c = compare(s)
    plan = views.figs(s, c.plan.rows, _nominal(s))
    assert all(f["penalty"] == 0 for f in plan)
    assert "penalty" not in [k for _, cs in views.column_sets(s, plan).values() for k, _, _ in cs]
    assert not any("Early-withdrawal" in a for a, _ in views.detail(s, c.plan.rows, plan, 0, _nominal(s))["tax_lines"])
    assert not [w for w in c.plan.warnings if getattr(w, "kind", "") == "roth_early"]


def _nominal(s):
    return views.Dollars(True, s.inflation)


def test_penalty_shows_as_a_column_csv_column_and_detail_line():
    s = scen((ira(withdrawals=(W20,)),), years=2)
    c = compare(s)
    dol = _nominal(s)
    plan, base = views.figs(s, c.plan.rows, dol), views.figs(s, c.baseline.rows, dol)
    assert [f["penalty"] for f in plan] == [2000, 0]
    assert "Early-withdrawal penalty" in [h for _, h, _ in views.column_sets(s, plan)["taxes"][1]]
    assert "Early-withdrawal penalty" in views.csv_text(s, plan, base, dol).splitlines()[0]
    lines = dict(views.detail(s, c.plan.rows, plan, 0, dol)["tax_lines"])
    assert lines["Early-withdrawal penalty (10%)"] == 2000 and lines["Federal tax"] == 2340
    assert "Early-withdrawal penalty (10%)" not in dict(views.detail(s, c.plan.rows, plan, 1, dol)["tax_lines"])


# --- Roth warning ---------------------------------------------------------------------------------------------


def kinds(p, kind):
    return [w for w in p.warnings if getattr(w, "kind", None) == kind]


def test_roth_warning_scheduled_once_a_year_per_run():
    p = project(scen((roth(withdrawals=(Withdrawal(D(5000), start_age=50),)),), years=3))  # 59, 60, 61
    (w,) = kinds(p, "roth_early")
    assert (w.year, w.data) == (2027, dict(accounts=("roth",), amount=D(5000)))
    assert "tax on Roth earnings is not modeled" in w and str(w).startswith("2027:")
    assert p.rows[0].tax.penalty == 0  # no penalty is modeled on a Roth


def test_roth_warning_automatic_draw_and_conversion_account():
    conv = Account("conv", "roth", D(50000), D(0))
    c = Conversions("ira", "conv", withdrawals=((2027, D(7000)),))
    assert not kinds(project(scen((ira(), conv), years=1, conversions=c)), "roth_early")  # inside the opening layer (SPEC 8.4.1)
    auto = project(scen((roth(),), years=1, taxable_balance=D(0), auto_withdrawals=True))
    (w,) = kinds(auto, "roth_early")
    assert w.data["accounts"] == ("roth",) and w.data["amount"] == auto.rows[0].automatic


def test_roth_warning_survivor_under_59_draws_the_deceased_owners_roth():
    # person 1 (born 1960) owns the Roth and dies after 2027; person 2 (born 1970, 58 in 2028) takes it over
    r = roth(withdrawals=(Withdrawal(D(5000), start_age=50),))
    p = project(scen((r,), people=(Person(1960, death_age=67), Person(1970)), years=2))
    (w,) = kinds(p, "roth_early")
    assert (w.year, w.data) == (2028, dict(accounts=("roth",), amount=D(5000)))


def test_no_roth_warning_from_60_or_without_a_draw():
    assert not kinds(project(scen((roth(withdrawals=(Withdrawal(D(5000), start_age=50),)),), birth=1960)), "roth_early")
    assert not kinds(project(scen((roth(),))), "roth_early")  # nothing withdrawn
    assert not kinds(project(scen((ira(withdrawals=(W20,)),))), "roth_early")  # a traditional IRA is the penalty's


@pytest.mark.parametrize("parity", [False, True])
def test_roth_warning_is_the_same_under_parity(parity):
    p = project(scen((roth(withdrawals=(Withdrawal(D(5000), start_age=50),)),), years=1, parity=parity))
    assert len(kinds(p, "roth_early")) == 1


@pytest.mark.parametrize("m, years", [(1, [2027]), (6, [2027]), (7, [2027]), (12, [2027, 2028])])
def test_roth_warning_fires_while_any_of_the_year_is_before_59_and_a_half(m, years):
    # born 1968 (59 in 2027, 60 in 2028): at age 60 only month 12 has days before the 59 1/2 date (Jun 1)
    r = roth(withdrawals=(Withdrawal(D(5000), start_age=50),))
    p = project(scen((r,), people=(Person(1968, birth_month=m),), years=2))
    assert [w.year for w in kinds(p, "roth_early")] == years
    assert all(w.data["amount"] == 5000 for w in kinds(p, "roth_early"))  # the whole draw, not a pro-rata share


# --- Conversion five-year rule (SPEC 8.4.1) -------------------------------------------------------------------
# Person 1 born July 1977: 50 in 2027 and before 59 1/2 in all six years. Accounts earn nothing, so every figure is a
# draw times 10%. The entered conversions are 20,000 in 2027 and in 2028.


def ladder(draw, opening=D(0), **kw):
    conv = Account("conv", "roth", opening, D(0))
    c = Conversions("ira", "conv", entered=((2027, D(20000)), (2028, D(20000))), withdrawals=draw)
    return scen((ira(), conv), birth=1977, years=6, taxable_balance=D(1000000), conversions=c, **kw)


def pens(s):
    return [r.penalty for r in project(s).rows]


def test_ladder_draw_inside_five_years_is_penalized_and_after_is_not():
    # layers: 2027 (20,000, early through 2031) and 2028 (20,000, early through 2032)
    assert pens(ladder(((2030, D(20000)),))) == [0, 0, 0, D(2000), 0, 0]  # age 53: the 2027 layer is early: 10% of 20,000
    assert pens(ladder(((2032, D(20000)),))) == [0] * 6  # 2032 is 2027 + 5: that layer is clear


def test_ladder_draw_takes_the_oldest_layer_first():
    # 2032: 20,000 from the clear 2027 layer, then 10,000 from the early 2028 layer
    assert pens(ladder(((2032, D(30000)),))) == [0, 0, 0, 0, 0, D(1000)]
    # 2031: both layers early: 30,000 x 10%
    assert pens(ladder(((2031, D(30000)),))) == [0, 0, 0, 0, D(3000), 0]


def test_ladder_draw_uses_the_opening_layer_before_any_conversion():
    assert pens(ladder(((2028, D(45000)),), opening=D(10000))) == [
        0,
        D(3500),
        0,
        0,
        0,
        0,
    ]  # 10,000 opening + 20,000 (2027) + 15,000 (2028): 35,000 early


def test_ladder_draw_before_any_conversion_and_layers_carry_across_years():
    # 2027 draw of 5,000 takes the year's own conversion (7.6); the rest of that layer is drawn in 2029
    assert pens(ladder(((2027, D(5000)), (2029, D(15000))))) == [D(500), 0, D(1500), 0, 0, 0]
    # a later draw starts from what earlier draws left: 5,000 of the 2027 layer after 2027's 15,000
    assert pens(ladder(((2027, D(15000)), (2032, D(10000))))) == [D(1500), 0, 0, 0, 0, D(500)]  # 2032: 5,000 clear + 5,000 of 2028


def test_ladder_draw_is_not_penalized_from_60_or_under_parity():
    assert pens(dataclasses.replace(ladder(((2030, D(20000)),)), people=(Person(1970, birth_month=7),))) == [0] * 6  # age 60 in 2030
    assert pens(ladder(((2030, D(20000)),), parity=True)) == [0] * 6  # P19
    assert pens(ladder(((2030, D(20000)),))) == [0, 0, 0, D(2000), 0, 0]  # the same scenario without parity


def test_earnings_draw_warns_and_a_layer_draw_does_not():
    assert not kinds(project(ladder(((2030, D(20000)),))), "roth_early")  # a penalized layer draw is not a warning
    conv = Account("conv", "roth", D(10000), D("0.1"))  # 2027 ends at 11,000: 10,000 opening and 1,000 earnings
    c = Conversions("ira", "conv", withdrawals=((2028, D(10500)),))
    p = project(scen((ira(), conv), birth=1977, years=2, conversions=c))
    (w,) = kinds(p, "roth_early")
    assert (w.year, w.data) == (2028, dict(accounts=("conv",), amount=D(10500)))
    assert p.rows[1].penalty == 0  # earnings carry no penalty here (not modeled)
    c = Conversions("ira", "conv", withdrawals=((2028, D(10000)),))
    assert not kinds(project(scen((ira(), conv), birth=1977, years=2, conversions=c)), "roth_early")  # the opening layer only


def test_automatic_draw_is_sized_to_cover_the_layer_penalty():
    # 50,000 opening + the 2027 conversion of 10,000 (under the standard deduction: no tax). The draw W covers 54,500 of living
    # plus 10% of the part over the opening layer: W = 54,500 + 0.1 (W - 50,000), so W = 55,000 and the penalty is 500.
    conv = Account("conv", "roth", D(50000), D(0))
    c = Conversions("ira", "conv", entered=((2027, D(10000)),))
    s = scen((ira(), conv), birth=1977, years=1, taxable_balance=D(0), living_expenses=D(54500), conversions=c, auto_withdrawals=True)
    (r,) = project(dataclasses.replace(s, withdrawal_order=("conv",))).rows
    assert abs(r.automatic - 55000) <= 1  # the solve stops within 1 (8.3)
    assert abs(r.penalty - 500) <= CENT and r.end["conv"] == 60000 - r.automatic  # 10% of the 5,000 over the opening layer
    assert abs(r.end["taxable"]) <= 1  # the penalty is in the solve


def test_tax_return_splits_taxable_earnings_as_on_a_1099():
    from flywheel.engine.allocation import Allocation

    def lines(s, i=0, dol=None):
        dol, rows = dol or _nominal(s), project(s).rows
        det = views.detail(s, rows, views.figs(s, rows, dol), i, dol)
        return dict(det["tax_lines"]), dict(det["in"]), rows[i], [a for a, _ in det["tax_lines"]], det

    s = scen((ira(),), years=2, taxable_balance=D(1000000), taxable_return=D("0.05"), qualified_share=D("0.5"))
    s = dataclasses.replace(s, allocation=Allocation("a", tax_exempt_share=D("0.1"), undistributed_share=D("0.2")))
    tax, inn, r, names, det = lines(s)
    assert r.interest > 0 and r.qualified_dividends > 0 and r.tax_exempt > 0 and r.undistributed > 0
    assert tax["Ordinary dividends and interest"] == r.interest + r.qualified_dividends
    assert tax["Qualified dividends (included above)"] == r.qualified_dividends
    assert tax["Tax-exempt interest"] == r.tax_exempt and "Earnings not taxed this year" not in tax  # the undistributed share is a note
    assert names[: names.index("Adjusted gross income")] == [  # Form 1040 order
        "Tax-exempt interest",
        "Ordinary dividends and interest",
        "Qualified dividends (included above)",
        "Roth conversion",
        "Social Security received",
        "Taxable part of Social Security",
    ]
    assert det["undistributed"] == r.undistributed
    assert det["total_in"] == sum(inn.values())  # the note is not a line of Money in
    # other shares: the tax lines move (and zero ones vanish), the Money in line does not
    other = dataclasses.replace(s, qualified_share=D("0.2"), allocation=Allocation("a", tax_exempt_share=D(0), undistributed_share=D(0)))
    tax2, inn2, _, _, det2 = lines(other)
    assert det2["undistributed"] == 0
    assert tax2["Qualified dividends (included above)"] != tax["Qualified dividends (included above)"]
    assert "Tax-exempt interest" not in tax2 and "Earnings not taxed this year" not in tax2
    money = "Interest and dividends (taxable account earnings)"
    assert inn2[money] == inn[money]
    # today's dollars deflate the lines
    today = lines(s, 1, views.Dollars(False, D("0.03")))[0]
    assert today["Qualified dividends (included above)"] == lines(s, 1)[0]["Qualified dividends (included above)"] / D("1.03")
