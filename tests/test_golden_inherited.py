"""docs/examples/golden-inherited.md: stretch IRA, arriving 10-year IRA, scheduled withdrawal, two years."""

from decimal import Decimal as D

from flywheel.engine import Account, Inherited, Person, Scenario, Withdrawal, project

S = Scenario(
    start_year=2026,
    years=2,
    people=(Person(1980),),
    accounts=(
        Account("hstr", "ira", D(200000), D("0.04"), inherited=Inherited(2025, "stretch")),
        Account(
            "h10", "ira", D(150000), D("0.05"), withdrawals=(Withdrawal(D(12000), start_age=46),), inherited=Inherited(2026, "ten_year")
        ),
    ),
    taxable_balance=D(40000),
    taxable_return=D("0.02"),
    qualified_share=D("0.5"),
    living_expenses=D(30000),
    round_to=D("0.01"),
)

# year: (rmd, inherited rmd, scheduled, earnings taxable/hstr/h10, agi, taxable income, tax,
#        end taxable / hstr / h10)
EXPECTED = {
    2026: ("5000", "5000", "12000", ("670", "7900", "0"), "17670", "1570", "123.50", ("27546.50", "202900", "138000")),
    2027: (
        "19002.56",
        "19002.56",
        "12000",
        ("560.96", "8011.95", "6255"),
        "31563.52",
        "14963.52",
        "1505.96",
        ("27604.06", "205709.39", "118455"),
    ),
}


def test_golden_inherited():
    p = project(S)
    assert p.warnings == []
    for r in p.rows:
        rmd, irmd, sched, earn, agi, ti, tax, end = (tuple(D(x) for x in v) if isinstance(v, tuple) else D(v) for v in EXPECTED[r.year])
        assert (r.rmd, r.inherited_rmd, r.scheduled) == (rmd, irmd, sched), r.year
        assert (r.earnings["taxable"], r.earnings["hstr"], r.earnings["h10"]) == earn, r.year
        assert (r.tax.agi, r.tax.taxable_income, r.tax.total) == (agi, ti, tax), r.year
        assert (r.end["taxable"], r.end["hstr"], r.end["h10"]) == end, r.year
    assert p.rows[0].start["h10"] == 0 and p.rows[1].start["h10"] == D(138000)
