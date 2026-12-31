"""docs/examples/golden-state.md: Statia (brackets, 5% escalation) then a 2028 move to Flatland (flat 3%)."""

from decimal import Decimal as D

from flywheel.engine import Account, Person, Scenario, StateRules, Withdrawal, project

STATIA = StateRules(
    "Statia",
    brackets=((D(0), D("0.02")), (D(20000), D("0.04")), (D(40000), D("0.06"))),
    standard_deduction=D(5000),
    exemption=D(2000),
    escalation=D("0.05"),
    include=(("ira", D("0.5")),),
)
FLATLAND = StateRules(
    "Flatland",
    flat_rate=D("0.03"),
    flat_base="taxable",
    standard_deduction=D(6000),
    exemption=D(2000),
    escalation=D("0.04"),
    include=(("ltcg", D(0)),),
)
S = Scenario(
    start_year=2026,
    years=3,
    people=(Person(1953),),
    accounts=(Account("ira", "ira", D(600000), D("0.05"), withdrawals=(Withdrawal(D(30000), D("0.10"), 73),)),),
    taxable_balance=D(100000),
    taxable_return=D("0.02"),
    qualified_share=D("0.5"),
    living_expenses=D(60000),
    inflation=D("0.03"),
    federal_index=D("0.03"),
    states=(STATIA, FLATLAND),
    state_move_year=2028,
)

# year: (federal tax, state agi, state deduction, state exemption, state taxable, state tax, end taxable, end ira)
EXPECTED = {
    2026: (3200, 28200, 5000, 2000, 21200, 400, 90900, 576100),
    2027: (3600, 29600, 5250, 2100, 22250, 500, 82400, 547900),
    2028: (3800, 59400, 6500, 2200, 50700, 1500, 73600, 515200),
}


def test_golden_state():
    p = project(S)
    assert p.warnings == []
    for r in p.rows:
        st = r.tax.state
        got = (r.tax.total - st.tax, st.agi, st.deduction, st.exemption, st.taxable_income, st.tax, r.end["taxable"], r.end["ira"])
        assert got == tuple(D(x) for x in EXPECTED[r.year]), r.year
