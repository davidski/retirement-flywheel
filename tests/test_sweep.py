"""Conversion sweep (SPEC 9.5). Synthetic households; the 12% case is hand-checked from flywheel.data/2026.toml (see test_fill.py)."""

import dataclasses
from decimal import Decimal as D

import pytest

from flywheel.engine import Account, IncomeStream, MedicareConfig, Person, Scenario, derive_baseline, project
from flywheel.engine.compare import Settings
from flywheel.engine.conversions import Conversions, Fill, Schedule
from flywheel.engine.medicare import AcaConfig
from flywheel.engine.sweep import (
    ACA_TARGETS,
    BRACKET_TARGETS,
    DEFAULT_TARGETS,
    IRMAA_TARGETS,
    NO_FILL,
    LimitCompare,
    Outcome,
    Sweep,
    SweepRow,
    compare_limit,
    default_ages,
    limit_targets,
    outcome,
    sweep,
    targets_for,
)


def scen(years=1, born=1960, ira=600000, conv=None, **kw):
    """One person, 66 in 2026 by default, a traditional IRA and a conversion account, no returns, no spending."""
    base = dict(
        start_year=2026,
        years=years,
        people=(Person(born),),
        accounts=(Account("ira", "ira", D(ira), D(0)), Account("conv", "roth", D(0), D(0))),
        taxable_balance=D(100000),
        taxable_return=D(0),
        qualified_share=D(0),
        conversions=Conversions("ira", "conv", **(conv or {})),
    )
    return Scenario(**{**base, **kw})


def row(sw, kind, value):
    return next(r for r in sw.rows if r.target == (kind, D(value)))


def test_default_targets():
    assert DEFAULT_TARGETS == (NO_FILL, *BRACKET_TARGETS)
    assert [v for _, v in BRACKET_TARGETS] == [D("0.10"), D("0.12"), D("0.22"), D("0.24"), D("0.32"), D("0.35")]
    assert [v for _, v in IRMAA_TARGETS] == [0, 1, 2, 3, 4]


def test_hand_checked_12_percent_row():
    # Fill to 12%: converts 74,600 (taxable 50,400, the top of the 12% bracket). Federal tax 10% x 12,400 + 12% x 38,000 = 5,800.
    # One year at 3% real discount, no inflation: PV = x / 1.03, rounded to 100.
    sw = sweep(scen(), targets=(NO_FILL, ("bracket", D("0.12"))))
    base = sw.baseline
    assert (base.ending, base.taxes, base.irmaa_years, base.aca_years) == (D(679600), D(0), 0, 0)  # 700,000 / 1.03 = 679,611.65
    assert base.heirs_tax == D(116500)  # IRA 600,000 drawn 60,000 a year at 20%, year-10 sum 120,000, /1.03
    r = row(sw, "bracket", "0.12")
    assert r.plan.ending == D(674000)  # (700,000 - 5,800) / 1.03 = 673,980.58
    assert r.plan.taxes == D(5600) and r.diff.taxes == D(5600)  # 5,800 / 1.03 = 5,631.07
    assert r.diff.ending == D(-5600)
    assert r.plan.heirs_tax < base.heirs_tax and r.diff.net == r.diff.ending - r.diff.heirs_tax  # the IRA left to the heirs shrank
    assert r.plan.net == r.plan.ending - r.plan.heirs_tax
    assert row(sw, None, 0).diff == Outcome(*[0] * 6)  # no fill, nothing to differ from the baseline


def test_each_row_is_the_plan_run_with_that_fill():
    s = scen(years=3)
    s = dataclasses.replace(s, medicare=MedicareConfig())
    sw = sweep(s, targets=DEFAULT_TARGETS + IRMAA_TARGETS[:2], ages=(66, 68))
    assert (sw.start_age, sw.end_age) == (66, 68)
    st = Settings()
    for r in sw.rows:
        kind, value = r.target
        c = dataclasses.replace(s.conversions, fills=(Fill(kind, value, 66, 68),) if kind else ())
        run = dataclasses.replace(s, conversions=c)
        assert r.plan == outcome(run, project(run), st)
    assert sw.baseline == outcome(derive_baseline(s), project(derive_baseline(s)), st)


def test_entered_and_calculated_amounts_are_replaced_not_a_floor():
    t = (("bracket", D("0.12")),)
    plain = sweep(scen(years=3), targets=t)
    for conv in (dict(entered=((2026, D(200000)), (2027, D(10000)))), dict(schedule=Schedule(D(150000), D(0), 66, 68))):
        assert sweep(scen(years=3, conv=conv), targets=t, ages=(0, None)).rows == plain.rows


def test_default_ages_follow_the_plans_own_conversions():
    assert default_ages(scen()) == (66, None)  # no conversions: the first plan year to the horizon
    assert default_ages(scen(conv=dict(fills=(Fill("bracket", D("0.22"), 62, 70),)))) == (62, 70)
    two = (Fill("bracket", D("0.12"), 60, 65), Fill("aca", D("4"), 65, 74))
    assert default_ages(scen(conv=dict(fills=two))) == (60, 74)  # several limits: their whole span
    assert default_ages(scen(conv=dict(fills=(*two, Fill("bracket", D("0.22"), 70, None))))) == (60, None)
    assert default_ages(scen(conv=dict(schedule=Schedule(D(1), D(0), 65, None)))) == (65, None)
    # born 1960: 2026 -> 66, 2028 -> 68; a zero amount is not a conversion
    assert default_ages(scen(conv=dict(entered=((2026, D(1)), (2027, D(0)), (2028, D(5)), (2030, D(0)))))) == (66, 68)


def test_best_goes_the_way_each_measure_is_better_first_on_ties():
    def o(**kw):
        return Outcome(*[kw.get(f.name, 0) for f in dataclasses.fields(Outcome)])

    rows = tuple(
        SweepRow((k, D(v)), o(), o(ending=e, taxes=t))
        for k, v, e, t in ((None, 0, 5, 9), ("bracket", "0.1", 8, 3), ("bracket", "0.12", 8, 3), ("bracket", "0.22", 1, 7))
    )
    sw = Sweep(o(), rows, 0, None)
    assert sw.best("ending").target == ("bracket", D("0.1"))  # tie with 12%: the first
    assert sw.best("taxes").target == ("bracket", D("0.1"))  # lower is better
    assert sw.best("heirs_tax").target == (None, D(0))  # all equal: the first


def test_refusals():
    with pytest.raises(ValueError, match="conversion"):
        sweep(dataclasses.replace(scen(), conversions=None))
    with pytest.raises(ValueError):  # an IRMAA tier needs the Medicare inputs
        sweep(scen(), targets=(("irmaa", D(1)),))
    with pytest.raises(ValueError):  # the top rate has no top
        sweep(scen(), targets=(("bracket", D("0.37")),))


def test_surcharge_years_come_two_years_after_the_conversion():
    # Converting to the top of the 24% bracket puts MAGI over tier 0: the surcharge is charged two years later.
    s = scen(years=4, medicare=MedicareConfig())
    sw = sweep(s, targets=(("bracket", D("0.24")),), ages=(66, 66))
    assert sw.baseline.irmaa_years == 0
    assert sw.rows[0].plan.irmaa_years == 1 and sw.rows[0].diff.irmaa_years == 1  # converted at 66 (2026), charged in 2028
    assert sw.rows[0].diff.taxes > 0


def test_aca_years_without_the_credit():
    # Single, 62: a 30,000 pension keeps ACA MAGI near 190% of the 15,650 guideline, so the baseline gets the credit every year.
    # Filling to the 12% bracket in the first year takes MAGI over 400% (62,600): that year's credit is lost.
    s = scen(
        years=3,
        born=1964,
        aca=AcaConfig((D(9000),)),
        incomes=(IncomeStream("pension", D(30000), D(0), 0, None, 0),),
    )
    sw = sweep(s, targets=(("bracket", D("0.12")),), ages=(62, 62))
    assert sw.baseline.aca_years == 0
    assert sw.rows[0].plan.aca_years == 1 and sw.rows[0].diff.aca_years == 1


def test_fill_warnings_count_years_the_target_was_exceeded_or_the_ira_ran_out():
    # 3,000 in the IRA converts fully, with room left under the 12% top: one "limited" warning. A pension of 200,000 is
    # already past the 10% top with no conversion: "already exceeded" in each of the 2 years.
    small = sweep(scen(ira=3000), targets=(("bracket", D("0.12")),))
    assert small.rows[0].warnings == 1
    rich = sweep(scen(years=2, incomes=(IncomeStream("pension", D(200000), D(0), 0, None, 0),)), targets=(NO_FILL, ("bracket", D("0.10"))))
    assert [r.warnings for r in rich.rows] == [0, 2]


def test_target_list_adds_the_aca_limits_with_an_aca_block_and_the_plans_own_agi():
    assert [v for _, v in ACA_TARGETS] == [D("1.5"), D(2), D("2.5"), D(3), D(4)] and {k for k, _ in ACA_TARGETS} == {"aca"}
    plain = scen()
    assert targets_for(plain, irmaa=True, aca=True) == DEFAULT_TARGETS  # no Medicare inputs, no ACA block: nothing to add
    both = dataclasses.replace(plain, medicare=MedicareConfig(), aca=AcaConfig((D(9000),)))
    assert targets_for(both) == DEFAULT_TARGETS
    assert targets_for(both, aca=True) == DEFAULT_TARGETS + ACA_TARGETS
    assert targets_for(both, irmaa=True, aca=True) == DEFAULT_TARGETS + IRMAA_TARGETS + ACA_TARGETS
    own = scen(conv=dict(fills=(Fill("agi", D(90000), 66, 70, D("0.02")),)))
    assert targets_for(own) == DEFAULT_TARGETS + (("agi", D(90000)),)
    assert targets_for(scen(conv=dict(fills=(Fill("aca", D(2)),)))) == DEFAULT_TARGETS  # only an AGI fill adds a row


def test_aca_rows_run_with_or_without_the_medicare_model():
    s = scen(born=1965, aca=AcaConfig((D(9000),)))  # 61, no Medicare inputs
    assert s.medicare is None
    sw = sweep(s, targets=(("aca", D("1.5")), ("aca", D(4))), ages=(61, 61))
    low, high = (r.plan for r in sw.rows)
    assert low.ending > high.ending  # 150% of 15,650 = 23,475 converted, against 62,600 at 400% (more tax)
    assert sw.rows[0].plan == outcome(
        dataclasses.replace(s, conversions=dataclasses.replace(s.conversions, fills=(Fill("aca", D("1.5"), 61, 61),))),
        project(dataclasses.replace(s, conversions=dataclasses.replace(s.conversions, fills=(Fill("aca", D("1.5"), 61, 61),)))),
        Settings(),
    )


def test_agi_row_is_the_plans_own_amount_and_yearly_change():
    own = Fill("agi", D(80000), 66, 68, D("0.05"))
    s = scen(years=3, conv=dict(fills=(own,)))
    sw = sweep(s, targets=targets_for(s), ages=(66, 68))
    r = row(sw, "agi", 80000)
    assert r.plan == outcome(s, project(s), Settings())  # the plan itself, change included
    flat = sweep(s, targets=(("agi", D(80000)),), ages=(66, 68)).rows[0]
    assert flat.plan == r.plan  # the same run: the row takes the plan's change, not 0
    other = dataclasses.replace(s, conversions=dataclasses.replace(s.conversions, fills=(Fill("agi", D(80000), 66, 68),)))
    assert sweep(other, targets=(("agi", D(80000)),), ages=(66, 68)).rows[0].plan != r.plan  # with no change it differs


def test_a_law_change_that_removes_a_bracket_drops_that_target_and_the_sweep_still_runs():
    from flywheel.engine import LawChange

    sunset = LawChange(2027, rates=tuple(D(r) for r in ("0.10", "0.15", "0.25", "0.28", "0.33", "0.35", "0.396")))
    plan = scen(years=3, law_change=sunset)
    got = sweep(plan, Settings(), DEFAULT_TARGETS)
    kept = [t for t in DEFAULT_TARGETS if t == NO_FILL or t[0] != "bracket" or t[1] in sunset.rates[:-1]]
    assert [r.target for r in got.rows] == kept and ("bracket", D("0.10")) in kept
    assert all(("bracket", D(r)) not in kept for r in ("0.12", "0.22", "0.24", "0.32", "0.37"))
    assert len(kept) < len(DEFAULT_TARGETS)


# ---- comparing targets for one limit (SPEC 9.5.1) ------------------------------------------------------------------


def limits(*fills, **kw):
    return scen(conv=dict(fills=fills), **kw)


def with_fills(plan, *fills):
    return dataclasses.replace(plan, conversions=dataclasses.replace(plan.conversions, fills=fills))


def test_limit_compare_rows_match_the_whole_plan_sweep_for_a_single_limit():
    plan = limits(Fill("bracket", D("0.12"), 66, None))
    cands = tuple((t, with_fills(plan, Fill(*t, 66, None))) for t in limit_targets(plan, 1)) + ((NO_FILL, with_fills(plan)),)
    lc = compare_limit(plan, cands, 1, (66, None))
    assert lc.draft.target == ("bracket", D("0.12")) and (lc.start_age, lc.end_age) == (66, None)
    assert lc.draft.diff == Outcome(*([D(0)] * 4), 0, 0)  # the draft is the reference: every change is 0
    assert [r.target for r in lc.rows] == [t for t in BRACKET_TARGETS if t[1] != D("0.12")] + [
        NO_FILL
    ]  # the draft's own target is not a second row
    for r in lc.rows:  # the same run the whole-plan test makes for that target over these ages
        assert r.plan == sweep(plan, targets=(r.target,), ages=(66, None)).rows[0].plan
        assert r.diff.net == r.plan.net - lc.draft.plan.net


def test_limit_compare_measures_the_candidates_it_is_given_and_the_draft_as_it_stands():
    f1, f2 = Fill("bracket", D("0.12"), 66, None), Fill("irmaa", D("1"), 66, 66)
    plan = limits(f1, f2, medicare=MedicareConfig(prior_magi=(D(0), D(0))))
    want = with_fills(plan, Fill("bracket", D("0.35"), 66, None), f2)
    alone = with_fills(plan, f2)
    lc = compare_limit(plan, ((("bracket", D("0.35")), want), (NO_FILL, alone)), 1, (66, None))
    assert lc.draft.plan == outcome(plan, project(plan), Settings()) and lc.draft.target == ("bracket", D("0.12"))
    by = {r.target: r for r in lc.rows}
    assert by[("bracket", D("0.35"))].plan == outcome(want, project(want), Settings())
    assert by[NO_FILL].plan == outcome(alone, project(alone), Settings())
    assert compare_limit(plan, (), 2, (66, 66)).draft.target == ("irmaa", D("1"))


def test_limit_targets_leave_out_the_limits_own_target_and_add_irmaa_and_aca_only_with_those_inputs():
    plain = limits()
    assert limit_targets(plain, 0) == BRACKET_TARGETS
    assert limit_targets(limits(Fill("bracket", D("0.22"), 66, None)), 1) == tuple(t for t in BRACKET_TARGETS if t[1] != D("0.22"))
    both = limits(medicare=MedicareConfig(prior_magi=(D(0), D(0))), aca=AcaConfig((D(500),), D(0), ()))
    assert limit_targets(both, 0) == BRACKET_TARGETS + IRMAA_TARGETS + ACA_TARGETS
    assert limit_targets(dataclasses.replace(plain, conversions=None), 0) == BRACKET_TARGETS  # no Conversions block needed to list them


def test_limit_compare_tags_the_highest_value_or_nothing_on_a_tie_and_refuses_a_missing_limit():
    plan = limits(Fill("bracket", D("0.12"), 66, None))
    cands = tuple((t, with_fills(plan, Fill(*t, 66, None))) for t in limit_targets(plan, 1))
    lc = compare_limit(plan, cands, 1, (66, None))
    top = lc.best()
    assert top is None or all(top.diff.net >= r.diff.net for r in (lc.draft, *lc.rows))
    flat = LimitCompare(1, lc.draft, (lc.draft,), 66, None)  # every row ties
    assert flat.best() is None
    with pytest.raises(ValueError):
        compare_limit(limits(), (), 1, (66, None))
