"""Unit tests for flywheel/engine/state.py (SPEC 8.2). Synthetic states only."""

from dataclasses import replace
from decimal import Decimal as D

import pytest

from flywheel.engine import Account, Person, Scenario, StateRules, Withdrawal, project, rnd, state_tax
from flywheel.engine.state import state_schedule

R = D("0.01")
BR = ((D(0), D("0.01")), (D(10000), D("0.05")))


def tax(rules, agi, streams=None, year=2026, k=0, round_to=R, **kw):
    if rules.escalation is None:  # a Scenario resolves it to inflation; on its own, none
        rules = replace(rules, escalation=D(0))
    ys = state_schedule((rules,), None, year - k, k + 1, round_to)[k]
    return state_tax(ys, D(agi), {n: D(v) for n, v in (streams or {}).items()}, round_to, **kw)


def test_flat_taxable_vs_agi_base():
    base = dict(flat_rate=D("0.05"), standard_deduction=D(1000), exemption=D(500))
    t = tax(StateRules("T", flat_base="taxable", **base), 21500)
    assert (t.agi, t.deduction, t.exemption, t.taxable_income, t.tax) == (21500, 1000, 500, 20000, 1000)
    assert tax(StateRules("T", **base), 21500).tax == D("1075")  # AGI, the default: deduction not applied
    assert tax(StateRules("T", flat_base="agi", **base), -50).tax == 0  # a loss is not taxed


def test_brackets_floor_and_per_bracket_rounding():
    s = StateRules("T", brackets=BR)
    assert tax(s, 15000).tax == 100 + 250
    assert tax(s, -1).tax == 0
    # each bracket's tax rounds to Round_To: 1% x 10,000 = 100, 5% x 5,000 = 250 -> 100 and 300 at 100
    assert tax(s, 15000, round_to=D(100)).tax == 400  # 100 + 250 -> 300 (half away from zero)


def test_inclusion_fractions_per_stream():
    s = StateRules(
        "T",
        flat_rate=D("0.1"),
        include=(
            ("ss", D(0)),
            ("ira", D("0.25")),
            ("pension1", D("0.5")),
            ("ltcg", D(0)),
            ("exempt_interest", D(1)),
        ),
    )
    streams = {"ss": 8000, "ira": 40000, "pension1": 10000, "pension2": 6000, "other1": 2000, "ltcg": 5000, "exempt_interest": 700}
    fed_agi = 8000 + 40000 + 10000 + 6000 + 2000 + 5000  # exempt interest is outside federal AGI
    # 71,000 - 8,000 (ss) - 30,000 (3/4 of ira) - 5,000 (half pension1) - 5,000 (ltcg) + 700 = 23,700
    assert tax(s, fed_agi, streams).agi == 23700
    assert tax(s, fed_agi, streams).tax == D("2370")


def test_defaults_follow_federal_agi_and_leave_exempt_interest_out():
    s = StateRules("T", flat_rate=D("0.1"))
    assert tax(s, 1000, {"ss": 400, "ira": 600, "exempt_interest": 900}).agi == 1000


def test_agi_adjustment_is_for_its_year_only():
    s = StateRules("T", flat_rate=D("0.1"), flat_base="agi", agi_adjustments=((2027, D(-300)),))
    assert tax(s, 1000, year=2026).agi == 1000
    assert tax(s, 1000, year=2027, k=1).agi == 700


def test_count_two_doubles_deduction_and_uses_joint_table():
    s = StateRules("T", brackets=BR, brackets_mfj=((D(0), D("0.01")), (D(20000), D("0.05"))), standard_deduction=D(1000), exemption=D(500))
    one, two = tax(s, 30000), tax(s, 30000, count=2)
    assert (one.deduction, one.exemption, two.deduction, two.exemption) == (1000, 500, 2000, 1000)
    assert one.tax == 100 + D("0.05") * 18500  # taxable 28,500
    assert two.tax == 200 + D("0.05") * 7000  # taxable 27,000
    same = StateRules("T", brackets=BR)  # no joint table: V19, the single table applies to both
    assert tax(same, 15000, count=2).tax == tax(same, 15000).tax


def test_itemized_deduction_uses_federal_amount():
    s = StateRules("T", flat_rate=D("0.1"), deduction="itemized", standard_deduction=D(9999), exemption=D(100), flat_base="taxable")
    t = tax(s, 5000, itemized=D(1900))
    assert (t.deduction, t.taxable_income, t.tax) == (1900, 3000, 300)


def test_escalation_chains_from_rounded_figures():
    s = StateRules(
        "T", brackets=((D(0), D("0.01")), (D(10000), D("0.05"))), standard_deduction=D(1000), exemption=D(1000), escalation=D("0.0333")
    )
    # deduction/exemption: nearest 50 each year: 1,000 -> 1,033.3 -> 1,050 -> 1,084.97 -> 1,100
    # bracket top, Round_To 10: 10,000 -> 10,333 -> 10,330 -> 10,674.0 -> 10,670; Round_To 1000 caps at 100
    for k, ded, top in [(0, 1000, 10000), (1, 1050, 10330), (2, 1100, 10670)]:
        ys = state_schedule((s,), None, 2026, 3, D(10))[k]
        assert (ys.standard_deduction, ys.exemption, ys.brackets[1][0]) == (ded, ded, top)
    assert state_schedule((s,), None, 2026, 2, D(1000))[1].brackets[1][0] == D("10300")
    assert state_schedule((s,), None, 2026, 2, D(1000))[1].brackets[0][0] == 0


def test_move_and_escalation_runs_from_year_one_for_both_states():
    a = StateRules("A", flat_rate=D("0.01"), escalation=D(0))
    b = StateRules("B", flat_rate=D("0.02"), standard_deduction=D(1000), escalation=D("0.1"))
    sch = state_schedule((a, b), 2028, 2026, 4, R)
    assert [y.rules.name for y in sch] == ["A", "A", "B", "B"]
    assert [y.standard_deduction for y in sch] == [0, 0, 1200, 1300]  # 1,000 -> 1,100 -> 1,210 -> 1,200 -> 1,320 -> 1,300
    assert state_schedule((), None, 2026, 4, R) == []


def test_couple_deduction_and_exemption_chain_as_household_totals():
    s = StateRules("T", flat_rate=D("0.05"), standard_deduction=D(1000), exemption=D(500), escalation=D("0.03"))
    sch = state_schedule((s,), None, 2026, 5, R, [2, 2, 2, 1, 1])
    # total x 1.03, nearest 50; the filing-count change rescales before rounding:
    # deduction 2,000 -> 2,060 -> 2,050 -> 2,111.5 -> 2,100 -> 1,081.5 -> 1,100 (single) -> 1,133 -> 1,150
    # exemption 1,000 -> 1,030 -> 1,050 -> 1,081.5 -> 1,100 -> 566.5 -> 550 (single) -> 566.5 -> 550
    assert [y.standard_deduction * c for y, c in zip(sch, [2, 2, 2, 1, 1])] == [2000, 2050, 2100, 1100, 1150]
    assert [y.exemption * c for y, c in zip(sch, [2, 2, 2, 1, 1])] == [1000, 1050, 1100, 550, 550]
    # per person then x2 would give 2,100 in year 2 (1,000 -> 1,050 each); count 1 throughout is the old chain
    assert [y.standard_deduction for y in state_schedule((s,), None, 2026, 3, R)] == [1000, 1050, 1100]


def scenario(**kw):
    base = dict(
        start_year=2026,
        years=2,
        people=(Person(1960),),
        accounts=(),
        taxable_balance=D(0),
        taxable_return=D(0),
        qualified_share=D(0),
        round_to=R,
    )
    return Scenario(**{**base, **kw})


@pytest.mark.parametrize(
    "kw",
    [
        dict(name=""),
        dict(),  # neither flat nor brackets
        dict(flat_rate=D("0.1"), brackets=BR),
        dict(flat_rate=D(1)),
        dict(flat_rate=D("0.1"), flat_base="gross"),
        dict(brackets=((D(100), D("0.1")),)),  # first bound not 0
        dict(brackets=((D(0), D("0.1")), (D(0), D("0.2")))),  # not ascending
        dict(brackets=((D(0), D("-0.1")),)),
        dict(flat_rate=D("0.1"), brackets_mfj=BR),  # joint table without a single one
        dict(flat_rate=D("0.1"), deduction="max"),
        dict(flat_rate=D("0.1"), standard_deduction=D(-1)),
        dict(flat_rate=D("0.1"), escalation=D(-1)),
        dict(flat_rate=D("0.1"), include=(("bonds", D(1)),)),
        dict(flat_rate=D("0.1"), include=(("ira", D("1.5")),)),
        dict(flat_rate=D("0.1"), include=(("ss", D("0.5")),)),  # SS is 0 or 100%
        dict(flat_rate=D("0.1"), include=(("ira", D(1)), ("ira", D(0)))),
        dict(flat_rate=D("0.1"), agi_adjustments=((2026, D(1)), (2026, D(2)))),
    ],
)
def test_invalid_rules_rejected(kw):
    with pytest.raises(ValueError):
        StateRules(**{"name": "T", **kw})


def test_invalid_scenario_state_combinations_rejected():
    a, b = StateRules("A", flat_rate=D("0.01")), StateRules("B", flat_rate=D("0.02"))
    scenario(states=(a, b), state_move_year=2027)  # valid
    for kw in [
        dict(states=(a, b)),
        dict(states=(a,), state_move_year=2027),
        dict(states=(), state_move_year=2027),
        dict(states=(a, b), state_move_year=2025),
        dict(states=(a, a, b), state_move_year=2027),
    ]:
        with pytest.raises(ValueError):
            scenario(**kw)


def test_no_state_leaves_tax_untouched():
    p = project(scenario(accounts=(Account("ira", "ira", D(100000), D(0)),)))
    assert all(r.tax.state.tax == 0 and r.tax.state.agi == 0 for r in p.rows)


def test_state_tax_is_paid_and_sized_like_federal():
    # no federal tax at this income; a flat 10% of AGI state tax reduces taxable and raises the automatic draw
    kw = dict(
        accounts=(Account("ira", "ira", D(50000), D(0)),),
        taxable_balance=D(20000),
        living_expenses=D(25000),
        auto_withdrawals=True,
        taxable_minimum=D(10000),
        years=1,
    )
    plain = project(scenario(**kw)).rows[0]
    st = project(scenario(states=(StateRules("T", flat_rate=D("0.1"), flat_base="agi"),), **kw)).rows[0]
    assert plain.tax.total == 0 and plain.automatic == 15000
    # W covers 15,000 plus the state tax on W (10% of AGI = W/10): W = 16,666.67 (solver tolerance $1)
    assert abs(st.automatic - D("16666.67")) <= 1 and st.tax.total == st.tax.state.tax
    assert abs(st.tax.state.tax - st.automatic * D("0.1")) < D("0.01") and abs(st.end["taxable"] - 10000) <= 1


def test_projection_couple_to_survivor_state_deduction_and_exemption():
    """Person 2 dies in 2028 (1962 + 66): married through 2028, single from 2029. The household totals chain through
    the change in count (see the schedule test above): deduction 2,000 -> 2,050 -> 2,100 -> 1,100 -> 1,150."""
    rules = StateRules("T", flat_rate=D("0.05"), standard_deduction=D(1000), exemption=D(500), escalation=D("0.03"), flat_base="taxable")
    s = scenario(
        years=5,
        people=(Person(1960), Person(1962, death_age=66)),
        accounts=(Account("ira", "ira", D(500000), D(0), withdrawals=(Withdrawal(D(50000), D(0), 66),)),),
        taxable_balance=D(100000),
        living_expenses=D(40000),
        states=(rules,),
    )
    rows = project(s).rows
    got = [(r.year, r.tax.state.deduction, r.tax.state.exemption) for r in rows]
    assert got == [(2026, 2000, 1000), (2027, 2050, 1050), (2028, 2100, 1100), (2029, 1100, 550), (2030, 1150, 550)]
    for r in rows:
        st = r.tax.state
        assert st.taxable_income == max(D(0), st.agi - st.deduction - st.exemption) > 0
        assert st.tax == rnd(D("0.05") * st.taxable_income, R)
    assert [r.household.mfj for r in rows] == [True] * 3 + [False] * 2


def test_partly_included_streams_are_rounded_one_by_one():
    """8.2: each stream included in part is rounded to Round_To before it joins state AGI; 0, 1 and amounts already
    on the unit are untouched. Round_To 100: half of 10,300 is 5,150 -> 5,200 (exclusion 5,100), 30% of 2,000 is 600,
    exempt interest 50% of 1,100 is 550 -> 600 (added)."""
    s = StateRules(
        "T", flat_rate=D("0.1"), include=(("pension1", D("0.5")), ("other1", D("0.3")), ("exempt_interest", D("0.5")), ("ira", D(0)))
    )
    streams = {"pension1": 10300, "other1": 2000, "ira": 4000, "exempt_interest": 1100}
    fed_agi = 10300 + 2000 + 4000 + 30000
    # 46,300 - (10,300 - 5,200) - (2,000 - 600) - 4,000 + 600 = 36,400 (unrounded: 36,300)
    assert tax(s, fed_agi, streams, round_to=D(100)).agi == 36400


def test_unset_indexing_rates_follow_inflation_and_flat_base_is_agi():
    from flywheel.engine import SSBenefit

    s = scenario(inflation=D("0.03"), states=(StateRules("T", flat_rate=D("0.05")),), ss=(SSBenefit(0, D(20000)),))
    assert (s.federal_index, s.states[0].escalation, s.ss[0].cola, s.states[0].flat_base) == (D("0.03"), D("0.03"), D("0.03"), "agi")
    kept = scenario(
        inflation=D("0.03"),
        federal_index=D(0),
        states=(StateRules("T", flat_rate=D("0.05"), escalation=D(0)),),
        ss=(SSBenefit(0, D(20000), cola=D(0)),),
    )
    assert (kept.federal_index, kept.states[0].escalation, kept.ss[0].cola) == (0, 0, 0)
