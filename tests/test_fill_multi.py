"""Several conversion limits (SPEC 7.6.2). Synthetic household: one person, 64 in 2026, a traditional IRA and a conversion account."""

import dataclasses
import json
from decimal import Decimal as D

from flywheel.engine import Account, IncomeStream, MedicareConfig, Person, Scenario, project
from flywheel.engine.compare import Settings
from flywheel.engine.conversions import Conversions, Fill, fill_year
from flywheel.engine.serialize import dumps, loads

ACA_TO_64 = Fill("aca", D("2.5"), 0, 64)  # 2.5 x 15,650 = 39,125: 39,100 on the $100 grid
IRMAA0_FROM_63 = Fill("irmaa", D(0), 63)


def scen(*fills, years=4, **kw):
    base = dict(
        start_year=2026,
        years=years,
        people=(Person(1962),),
        accounts=(Account("ira", "ira", D(900000), D(0)), Account("conv", "roth", D(0), D(0))),
        taxable_balance=D(100000),
        taxable_return=D(0),
        qualified_share=D(0),
        medicare=MedicareConfig(),
        conversions=Conversions("ira", "conv", fills=fills),
    )
    return Scenario(**{**base, **kw})


def conv(s):
    return [r.conversion for r in project(s).rows]


def warnings(s, kind):
    return [w for w in project(s).warnings if getattr(w, "kind", None) == kind]


def test_overlapping_limits_convert_the_smaller_single_answer_and_each_alone_elsewhere():
    a, b = conv(scen(ACA_TO_64)), conv(scen(IRMAA0_FROM_63))
    assert a[0] == D(39100) and a[1:] == [0, 0, 0]  # the ACA limit ends at 64
    assert b[0] > a[0] and all(x > 0 for x in b)  # the IRMAA tier 0 limit is the looser one at 64
    both = conv(scen(ACA_TO_64, IRMAA0_FROM_63))
    assert both == [min(a[0], b[0]), *b[1:]]  # overlap: the smaller; from 65: IRMAA alone
    assert conv(scen(IRMAA0_FROM_63, ACA_TO_64)) == both  # slot order does not change the answer


def _drive(margins, step=D(100)):
    """Run fill_year against limits whose measure is `margins[i](conversion)` (held when it is 0 or more): (result, last trial, trials)."""
    g, trials = fill_year(step, len(margins)), []
    i, floor = next(g)
    try:
        while True:
            trials.append((i, floor))
            m = margins[i](floor) if i is not None else None
            i, floor = g.send(None if i is None else (m >= 0, floor, m))
    except StopIteration as e:
        return e.value, trials[-1][1], trials


def test_each_limit_is_searched_on_its_own_and_the_smallest_answer_is_the_last_trial():
    tight, loose = (lambda c: D(39100) - c), (lambda c: D(109000) - c)
    for order in ((tight, loose), (loose, tight)):
        result, last, trials = _drive(order)
        assert last == D(39100) and result == ([], False, order.index(tight)), order
    assert _drive((tight, loose))[2][-1] == (None, D(39100))  # the loose one ran last: a closing trial at the answer
    assert _drive((loose, tight))[2][-1][0] == 1  # the tight one ran last: it ended on its own answer


def test_a_measure_that_is_not_monotone_gives_the_same_answer_in_either_order():
    """Review finding: bounded by the looser answer, a search on a measure that rises, falls and rises again found 2,200
    where the limit alone gives 1,500."""
    loose = lambda c: D(2400) - c
    wavy = lambda c: D(1500) - c if c <= 1500 else D(2200) - c if 1900 <= c <= 2200 else D(-1)  # holds up to 1,500 and from 1,900 to 2,200
    for order in ((loose, wavy), (wavy, loose)):
        assert _drive(order)[1] == _drive((wavy,))[1] == D(1500)


AUTO = dict(auto_withdrawals=True, taxable_balance=D(0), taxable_minimum=D(0), living_expenses=D(2000), round_to=D(1))


def test_two_close_agi_limits_with_automatic_withdrawals_give_the_tighter_alone_in_both_orders():
    acct = (Account("ira", "ira", D(5000), D(0)), Account("conv", "roth", D(0), D(0)))
    one = lambda *x: conv(scen(*(Fill("agi", D(v)) for v in x), years=1, accounts=acct, **AUTO))[0]
    tight = one(2900)
    assert one(2900, 3000) == one(3000, 2900) == tight < one(3000)


def test_a_limit_above_the_cap_does_not_move_the_answer_on_a_dollar_grid():
    """Review finding: the IRA cap ($10,000.50) is off a $1 grid; AGI limits of $20,000 then $10,000 must equal $10,000 alone."""
    acct = (Account("ira", "ira", D("10000.50"), D(0)), Account("conv", "roth", D(0), D(0)))
    one = lambda *x: conv(scen(*(Fill("agi", D(v)) for v in x), years=1, accounts=acct, round_to=D(1)))[0]
    assert one(20000) > one(10000) == D(10000)  # alone, the looser limit converts all the IRA holds (rounded to the grid)
    assert one(20000, 10000) == one(10000, 20000) == one(10000)


def test_a_repeated_kind_works_with_its_own_level_and_ages():
    s = scen(Fill("bracket", D("0.12"), 0, 64), Fill("bracket", D("0.22"), 65))
    twelve, twenty_two = conv(scen(Fill("bracket", D("0.12")))), conv(scen(Fill("bracket", D("0.22"))))
    got = conv(s)
    assert got == [twelve[0], *twenty_two[1:]]
    assert got[0] < got[1]


def test_no_active_limit_is_no_fill():
    s = scen(Fill("bracket", D("0.22"), 66, 66))  # active only in 2028
    assert conv(s) == [0, 0, D(conv(scen(Fill("bracket", D("0.22"))))[2]), 0]


def test_the_floor_and_the_cap_are_unchanged():
    entered = dataclasses.replace(scen(ACA_TO_64, IRMAA0_FROM_63).conversions, entered=((2026, D(50000)),))
    assert conv(dataclasses.replace(scen(), conversions=entered))[0] == D(50000)  # above the smaller limit: the floor stays
    small = scen(ACA_TO_64, IRMAA0_FROM_63, years=1, accounts=(Account("ira", "ira", D(10000), D(0)), Account("conv", "roth", D(0), D(0))))
    p = project(small)
    assert p.rows[0].conversion == D(10000)
    capped = [w for w in p.warnings if getattr(w, "kind", None) == "fill_capped"]
    assert len(capped) == 1 and capped[0].data["slots"] == (0, 1)  # the cap is below every active answer: both named


def test_the_cap_warning_is_not_given_when_a_limit_binds_below_it():
    s = scen(ACA_TO_64, Fill("agi", D(900000000), 0, 64), years=1)  # the AGI limit cannot bind, the ACA limit does
    assert conv(s) == [D(39100)] and warnings(s, "fill_capped") == []


def test_exceeded_with_no_fill_names_the_failing_limits_only():
    pension = (IncomeStream("pension", D(90000)),)
    # the 22% bracket has room; the 12% one and the ACA limit are already over with the pension alone
    s = scen(Fill("bracket", D("0.22")), Fill("bracket", D("0.12")), Fill("aca", D(2)), years=1, incomes=pension)
    assert conv(s) == [0]
    over = warnings(s, "fill_over")
    assert [(w.data["slot"], w.data["kind"], w.data["level"]) for w in over] == [(1, "bracket", D("0.12")), (2, "aca", D(2))]
    assert "target 2 (12% bracket)" in over[0] and "target 3 (ACA 200%)" in over[1]
    assert warnings(scen(Fill("bracket", D("0.22")), Fill("bracket", D("0.12")), years=1, incomes=pension), "fill_capped") == []


def test_a_limit_failing_first_still_lets_the_others_be_checked():
    pension = (IncomeStream("pension", D(90000)),)
    s = scen(Fill("bracket", D("0.12")), Fill("aca", D(2)), years=1, incomes=pension)  # both over: both named
    assert [w.data["slot"] for w in warnings(s, "fill_over")] == [0, 1]


def test_a_single_limit_warns_as_before_with_no_slot_in_its_figures():
    s = scen(Fill("bracket", D("0.12")), years=1, incomes=(IncomeStream("pension", D(90000)),))
    (w,) = warnings(s, "fill_over")
    assert set(w.data) == {"kind", "level", "measure", "limit"} and "fill target already exceeded" in w


def test_a_file_saved_with_one_fill_loads_as_one_limit_and_three_round_trip():
    three = scen(ACA_TO_64, IRMAA0_FROM_63, Fill("agi", D(90000), 70, 75, D("0.02")))
    assert loads(dumps(three, Settings())) == (three, Settings())
    for fills in ((), (ACA_TO_64,)):  # the layout before 7.6.2: conversions.fill, a fill or null
        doc = json.loads(dumps(scen(*fills), Settings()))
        c = doc["scenario"]["conversions"]
        c["fill"] = (c.pop("fills") or [None])[0]
        assert loads(json.dumps(doc)) == (scen(*fills), Settings())


def test_the_sweeps_fill_warning_count_is_years_not_warnings():
    from flywheel.engine.sweep import fill_warnings

    pension = (IncomeStream("pension", D(90000)),)
    s = scen(Fill("bracket", D("0.12")), Fill("aca", D(2)), years=2, incomes=pension)  # both limits fail in both years
    assert len(warnings(s, "fill_over")) == 4 and fill_warnings(project(s)) == 2


def test_several_limits_are_named_by_slot_and_level_in_the_warnings_and_the_notes():
    from flywheel.app import notes

    pension = (IncomeStream("pension", D(90000)),)
    s = scen(Fill("bracket", D("0.22")), Fill("agi", D(30000)), years=1, incomes=pension)
    (w,) = warnings(s, "fill_over")
    assert "target 2 (AGI $30,000)" in w
    lines, by_year = notes.notes(s, project(s).warnings)
    assert "target 2 (AGI $30,000)" in by_year[2026][0] and "target 2 (AGI $30,000)" in lines[0]["text"]
    small = scen(
        Fill("bracket", D("0.22")),
        Fill("agi", D(900000)),
        years=1,
        accounts=(Account("ira", "ira", D(10000), D(0)), Account("conv", "roth", D(0), D(0))),
    )
    (cap,) = warnings(small, "fill_capped")
    assert "target 1 (22% bracket) and target 2 (AGI $900,000) have room left" in cap
    assert "Target 1 (22% bracket) and target 2 (AGI $900,000) still have room" in notes.notes(small, project(small).warnings)[1][2026][0]


def by(s):
    return [r.fill_by for r in project(s).rows]


def test_each_year_says_what_set_its_conversion():
    # the binding limit: ACA in the overlap year, then the IRMAA tier alone
    assert by(scen(ACA_TO_64, IRMAA0_FROM_63)) == [("limit", "ACA 250%")] + [("limit", "IRMAA tier 0")] * 3
    assert by(scen(IRMAA0_FROM_63, ACA_TO_64))[0] == ("limit", "ACA 250%")  # slot order does not change it
    pension = (IncomeStream("pension", D(20000)),)
    assert by(scen(Fill("bracket", D("0.22")), Fill("agi", D(90000)), years=1, incomes=pension)) == [("limit", "AGI $90,000")]
    # no active limit, or nothing converted: blank
    assert by(scen(ACA_TO_64, years=2))[1] is None
    assert by(scen(Fill("bracket", D("0.12")), years=1, incomes=(IncomeStream("pension", D(90000)),))) == [None]
    # the step 1 amount is more than the limits allow: Minimum (the amount is kept, as a floor)
    entered = dataclasses.replace(scen(ACA_TO_64, IRMAA0_FROM_63, years=1).conversions, entered=((2026, D(200000)),))
    s = dataclasses.replace(scen(), years=1, conversions=entered)
    assert by(s) == [("minimum", "")] and conv(s) == [D(200000)]
    # the IRA stops below every limit
    small = scen(ACA_TO_64, IRMAA0_FROM_63, years=1, accounts=(Account("ira", "ira", D(10000), D(0)), Account("conv", "roth", D(0), D(0))))
    assert by(small) == [("all", "ira")]
