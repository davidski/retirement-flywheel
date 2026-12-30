"""docs/examples/golden-conversions.md: contributions, QCD (with the post-70 1/2 contribution offset), Joint Life
RMD, calculated conversions."""

from decimal import Decimal as D

from flywheel.engine import Account, Person, Scenario, Withdrawal, project
from flywheel.engine.conversions import Contribution, Conversions, Qcd, Schedule

S = Scenario(
    start_year=2026,
    years=3,
    people=(Person(1953),),
    accounts=(
        Account("ira", "ira", D(300000), D("0.05"), spouse_birth_year=1966, contribution=Contribution(D(6000), D("0.10"), 73, 74)),
        Account("roth", "roth", D(50000), D("0.04"), contribution=Contribution(D(1000))),
        Account("conv", "roth", D(20000), D("0.06"), withdrawals=(Withdrawal(D(5000), D(0), 75),)),
    ),
    taxable_balance=D(100000),
    taxable_return=D(0),
    qualified_share=D(0),
    living_expenses=D(30000),
    round_to=D("0.01"),
    conversions=Conversions("ira", "conv", schedule=Schedule(D(30000), D("0.10"), 73, 75)),
    qcds=(Qcd("ira", 73, D(10000), 2),),
)

# year: (rmd, qcd, conversion, contributions, ordinary income (agi), deduction, taxable income, tax,
#        end ira, end roth, end conv, end taxable)
EXPECTED = {
    2026: ("10489.51", 10000, 30000, 7000, "30489.51", 24150, "6339.51", "633.95", "279648.25", "53020.00", "52100.00", "62855.56"),
    2027: ("10095.60", 10000, 33000, 7600, "33095.60", 24700, "8395.60", "839.56", "256222.67", "56160.80", "89216.00", "24511.60"),
    2028: ("9560.55", 0, 36300, 1000, "45860.55", 24700, "21160.55", "2283.27", "222026.74", "59427.23", "126807.96", "5788.88"),
}


def test_golden_conversions():
    p = project(S)
    assert p.warnings == []
    for r in p.rows:
        want = tuple(D(x) for x in EXPECTED[r.year])
        got = (
            r.rmd,
            r.qcd,
            r.conversion,
            r.contributions,
            r.tax.agi,
            r.tax.deduction,
            r.tax.taxable_income,
            r.tax.total,
            r.end["ira"],
            r.end["roth"],
            r.end["conv"],
            r.end["taxable"],
        )
        assert got == want, r.year
    assert [r.scheduled for r in p.rows] == [0, 0, 5000]
    # IRC 408(d)(8)(A): the contributions at 73 and 74 (6,000; 6,600) reduce the excluded QCD
    assert [r.qcd_taxable for r in p.rows] == [6000, 6600, 0]
    assert [r.earnings["ira"] for r in p.rows] == [D("14137.76"), D("13070.02"), D("11664.62")]
