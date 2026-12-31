import copy
import dataclasses
from decimal import Decimal as D

import pytest

from flywheel.engine import Account, Expense, Person, Scenario, Withdrawal, federal_tax, load_year, project, rnd, year_data
from tests.test_golden_m2_core import S as GOLDEN

BASE = Scenario(
    start_year=2026,
    years=3,
    people=(Person(1966),),
    accounts=(),
    taxable_balance=D(0),
    taxable_return=D(0),
    qualified_share=D(0),
    round_to=D("0.01"),
)


def test_rounding_halves_away_from_zero():
    assert rnd(D(150), D(100)) == 200 and rnd(D(-150), D(100)) == -200
    assert rnd(D("149.99"), D(100)) == 100
    assert rnd(D("2.5"), D(1)) == 3 and rnd(D("-2.5"), D(1)) == -3
    assert rnd(D("1.005"), D("0.01")) == D("1.01")
    assert rnd(D("3410.66"), D("0.01")) == D("3410.66")


def test_round_to_is_cumulative():
    # each year's earnings round to 10 and the next year grows from the rounded balance;
    # unrounded 5% growth would give 105, 110.25, 115.76
    s = dataclasses.replace(BASE, taxable_balance=D(100), taxable_return=D("0.05"), round_to=D(10))
    assert [r.end["taxable"] for r in project(s).rows] == [D(110), D(120), D(130)]


@pytest.mark.parametrize("round_to", [D("0.01"), D(1), D(100)])
def test_solver_converges_to_minimum(round_to):
    p = project(dataclasses.replace(GOLDEN, round_to=round_to))
    assert p.warnings == []
    solved = [r for r in p.rows if r.automatic > 0]
    assert len(solved) == 2
    for r in solved:
        assert 1 < r.iterations < 50
        assert abs(r.end["taxable"] - 5000) <= max(D(1), round_to)  # within a rounding unit of the minimum


def test_solver_non_convergence_warns(monkeypatch):
    monkeypatch.setattr("flywheel.engine.core.MAX_ITER", 2)
    p = project(GOLDEN)
    assert any("did not converge" in w and w.startswith("2028") for w in p.warnings)
    assert not any(w.startswith("2026") for w in p.warnings)


def test_parity_sizes_with_prior_year_tax():
    p = project(dataclasses.replace(GOLDEN, parity=True))
    r27, r28 = p.rows[1:]
    # 2027 sizes with 2026's tax (0), and (P13) without the 300 the funded balance earns: W = 5,000 + 9,200
    assert r27.automatic == D(14200) and r27.tax.total == D(900)
    assert r27.end["taxable"] == D(4400)
    assert any(w.startswith("2027") and "below its minimum" in w for w in p.warnings)
    assert r28.automatic < D(66600)  # sized with 2027's tax of 900, not 2028's own


def test_indexing_after_last_data_year():
    d = year_data(2028, D("0.03"), D(100))["federal"]
    assert d["standard_deduction"]["single"] == 17100 and d["additional_65"]["unmarried"] == 2150
    assert d["brackets"]["single"][1][0] == 13200 and d["brackets"]["single"][2][0] == 53600
    assert d["qdcg"]["single"]["zero_top"] == 52600
    assert year_data(2027)["federal"] == year_data(2027, D("0.5"))["federal"]  # file years are never indexed
    # a rate of 0 freezes the figures (bracket tops still round to Round_To, capped at 100)
    z = year_data(2029, D(0), D(100))["federal"]
    assert z["standard_deduction"]["single"] == 16600 and z["brackets"]["single"][2][0] == 52000
    assert year_data(2029, D(0), D("0.01"))["federal"]["brackets"]["single"][2][0] == 52025


def test_indexed_mfj_standard_deduction_is_twice_single():
    """IRC 63(c)(2)(A), SPEC 13c D6: rounding each status to $50 separately drifts (3.2%: 17,150 single against 34,250
    joint in 2028); the joint amount is twice the indexed single one in every year."""
    for rate in (D("0.032"), D("0.037")):
        for year in range(2028, 2041):
            sd = year_data(year, rate, D(100))["federal"]["standard_deduction"]
            assert sd["mfj"] == 2 * sd["single"], (rate, year)
    assert year_data(2028, D("0.032"), D(100))["federal"]["standard_deduction"] == {"single": 17150, "mfj": 34300}


def test_senior_deduction_phase_out_and_expiry():
    d27 = year_data(2027)
    on = federal_tax(d27, 75, D(80000), D(0), D(0), D("0.01"))
    rpm = copy.deepcopy(d27)
    rpm["federal"]["senior_deduction"]["phase_out_rate"] = D(0)  # D2: RPM's rate input is 0
    off = federal_tax(rpm, 75, D(80000), D(0), D(0), D("0.01"))
    assert on.deduction == D(16600 + 2100) + D(6000) - D("0.06") * D(5000)
    assert off.deduction == D(16600 + 2100 + 6000)
    assert federal_tax(d27, 75, D(200000), D(0), D(0), D("0.01")).deduction == D(16600 + 2100)  # fully phased out
    assert federal_tax(year_data(2029), 75, D(10000), D(0), D(0), D("0.01")).deduction == D(16600 + 2100)
    assert federal_tax(d27, 64, D(10000), D(0), D(0), D("0.01")).deduction == D(16600)


def test_rmd_start_age_by_birth_year():
    a = (Account("ira", "ira", D(1000000), D(0)),)
    for person, start, first in [
        (Person(1953), 2026, 73),
        (Person(1960), 2033, 75),
        (Person(1953, rmd_start_age=75), 2026, 75),
    ]:
        p = project(dataclasses.replace(BASE, start_year=start, years=4, people=(person,), accounts=a))
        assert [r.age for r in p.rows if r.rmd > 0][0] == first, person


def test_scheduled_withdrawals_cap_and_grow_from_uncapped():
    s = dataclasses.replace(
        BASE,
        accounts=(Account("ira", "ira", D(20000), D(0), withdrawals=(Withdrawal(D(8000), D("0.5"), 60, 61),)),),
        years=3,
    )
    p = project(s)
    assert [r.scheduled for r in p.rows] == [D(8000), D(12000), D(0)]  # age 62 is past end_age
    s = dataclasses.replace(s, accounts=(Account("ira", "ira", D(15000), D(0), withdrawals=(Withdrawal(D(8000), D("0.5"), 60),)),))
    p = project(s)
    assert [r.scheduled for r in p.rows] == [D(8000), D(7000), D(0)]  # y2 wants 12,000, y3 wants 18,000
    assert [r.end["ira"] for r in p.rows] == [D(7000), D(0), D(0)]
    assert sum("capped" in w for w in p.warnings) == 2


def test_expenses_inflation_step_temporary_and_negative_warning():
    s = dataclasses.replace(
        BASE,
        living_expenses=D(10000),
        inflation=D("0.1"),
        steps=((61, D("0.05")),),
        temporary_expenses=(Expense(D(1000), 2027, 2027),),
        taxable_balance=D(30000),
    )
    p = project(s)
    assert [r.living_expenses for r in p.rows] == [D(10000), D(11550), D(12705)]
    assert [r.temporary_expenses for r in p.rows] == [D(0), D(1000), D(0)]
    assert [r.end["taxable"] for r in p.rows] == [D(20000), D(7450), D(-5255)]
    assert p.warnings == ["2028: taxable ended negative (-5255.00)"]


def test_roth_and_ira_order_in_automatic_withdrawals():
    s = dataclasses.replace(
        BASE,
        accounts=(Account("ira", "ira", D(2000), D(0)), Account("roth", "roth", D(50000), D(0))),
        living_expenses=D(10000),
        years=1,
        auto_withdrawals=True,
    )
    r = project(s).rows[0]
    assert r.automatic == D(10000) + r.tax.total  # IRA drained first, then Roth makes up the rest
    assert r.end["ira"] == 0 and r.end["roth"] == D(50000) - (r.automatic - D(2000))


def test_drain_includes_same_year_earnings():
    # IRA 2,000 at 5%: T solves 2,000 - T + 5% x (2,000 + 2,000 - T) / 2 = 0, T = 2,100 / 1.025 = 2,048.78
    s = dataclasses.replace(
        BASE,
        years=1,
        living_expenses=D(10000),
        auto_withdrawals=True,
        accounts=(Account("ira", "ira", D(2000), D("0.05")), Account("roth", "roth", D(50000), D(0))),
    )
    r = project(s).rows[0]
    assert r.end["ira"] == 0 and r.earnings["ira"] == D("48.78")
    assert r.tax.total == 0 and r.automatic == D(10000)
    assert r.end["roth"] == D(50000) - (D(10000) - D("2048.78"))
    assert project(s).warnings == []


def test_drain_cap_with_round_to_and_negative_rate():
    s = dataclasses.replace(
        BASE,
        years=1,
        living_expenses=D(10000),
        auto_withdrawals=True,
        round_to=D(100),
        accounts=(Account("ira", "ira", D(2000), D("-0.10")), Account("roth", "roth", D(50000), D(0))),
    )
    r = project(s).rows[0]  # T = (2,000 - 0.1 x 4,000 / 2) / 0.95 = 1,894.74 -> 1,900
    assert r.end["ira"] == 0 and r.earnings["ira"] == D(-100)


def test_withdrawal_order_duplicates_rejected_subsets_warn_once():
    ira = Account("ira", "ira", D(2000), D(0))
    roth = Account("roth", "roth", D(50000), D(0))
    with pytest.raises(ValueError):
        dataclasses.replace(BASE, accounts=(ira, roth), withdrawal_order=("ira", "ira"))
    s = dataclasses.replace(
        BASE,
        accounts=(ira, roth),
        withdrawal_order=("ira",),
        living_expenses=D(10000),
        auto_withdrawals=True,
    )
    p = project(s)
    assert [r.end["roth"] for r in p.rows] == [D(50000)] * 3
    assert sum("not in the withdrawal order" in w for w in p.warnings) == 1
    assert [w for w in p.warnings if "not in the withdrawal order" in w][0].startswith("2026: roth")


@pytest.mark.parametrize(
    "make",
    [
        lambda: Withdrawal(D(-1)),
        lambda: Withdrawal(D(1), change=D(-1)),
        lambda: Withdrawal(D(1), start_age=-1),
        lambda: Withdrawal(D(1), start_age=70, end_age=69),
        lambda: Expense(D(-1), 2026, 2026),
        lambda: Expense(D(1), 2027, 2026),
        lambda: dataclasses.replace(BASE, years=0),
        lambda: dataclasses.replace(BASE, years=41),
        lambda: dataclasses.replace(BASE, living_expenses=D(-1)),
        lambda: dataclasses.replace(BASE, taxable_minimum=D(-1)),
        lambda: dataclasses.replace(BASE, inflation=D(-1)),
        lambda: dataclasses.replace(BASE, federal_index=D(-1)),
        lambda: dataclasses.replace(BASE, steps=((70, D(-1)),)),
        lambda: dataclasses.replace(BASE, accounts=(Account("a", "ira", D(1), D(0), owner=1),)),
        lambda: dataclasses.replace(BASE, accounts=(Account("a", "ira", D(1), D(0)), Account("a", "roth", D(1), D(0)))),
        lambda: dataclasses.replace(BASE, accounts=(Account("a", "401k", D(1), D(0)),)),
        lambda: dataclasses.replace(BASE, people=(Person(1966, rmd_start_age=70),)),
    ],
)
def test_invalid_inputs_rejected(make):
    with pytest.raises(ValueError):
        make()


def test_review_round2_boundaries():
    ira = Account("ira", "ira", D(10000), D(0))
    with pytest.raises(ValueError):
        dataclasses.replace(BASE, accounts=(Account("taxable", "ira", D(1), D(0)),))
    w = Withdrawal(D(1000), D(0), 0, 120)
    with pytest.raises(ValueError):
        dataclasses.replace(BASE, accounts=(Account("ira", "ira", D(1), D(0), withdrawals=(w, w, w)),))
    s = dataclasses.replace(BASE, accounts=(ira,), withdrawal_order=(), auto_withdrawals=True, living_expenses=D(5000))
    assert all(row.automatic == 0 for row in project(s).rows)  # empty order draws nothing


def test_p13_parity_sizes_in_one_pass_without_the_withdrawal_or_ira_contributions():
    # taxable 10,000 at 10%, living 9,000, an IRA contribution of 1,000, minimum 1,000; taxes off
    from flywheel.engine.conversions import Contribution

    s = dataclasses.replace(
        BASE,
        years=1,
        taxable_balance=D(10000),
        taxable_return=D("0.10"),
        taxable_minimum=D(1000),
        living_expenses=D(9000),
        exclude_taxes=True,
        auto_withdrawals=True,
        accounts=(Account("ira", "ira", D(50000), D(0), contribution=Contribution(D(1000))),),
    )
    off = project(s).rows[0]
    assert off.automatic == D("476.19")  # fixed point: W = 1,000 - 5% x (10,000 + W)
    # one pass: the contribution is left out of the average, so it is 5% x (10,000 + 1,000) = 550; W = 1,000 - 550
    on = project(dataclasses.replace(s, parity=True)).rows[0]
    assert (on.automatic, on.iterations) == (D(450), 1)
    assert on.earnings["taxable"] == D("522.50") and on.end["taxable"] == D("972.50")  # the funded balance still earns


def test_year_data_indexing_does_not_leak_into_later_calls():
    first = year_data(2030, D("0.05"))["federal"]["standard_deduction"]
    assert year_data(2030, D("0.05"))["federal"]["standard_deduction"] == first
    assert year_data(2027)["federal"] == load_year(2027)["federal"]


def test_loss_never_exceeds_balance():
    # SPEC 4.1: 1,140 less a 1,000 withdrawal leaves 140; -30% on the (1,140 + 140) / 2 average would be -192
    roth = Account("roth", "roth", D(1140), D("-0.30"), withdrawals=(Withdrawal(D(1000)),))
    p = project(dataclasses.replace(BASE, years=1, accounts=(roth,)))
    assert p.rows[0].earnings["roth"] == D(-140) and p.rows[0].end["roth"] == 0
