"""docs/examples/golden-m2-core.md: three years, single, IRA + taxable + Roth, solver in 2027-2028."""

from decimal import Decimal as D

from flywheel.engine import Account, Expense, Person, Scenario, Withdrawal, project

S = Scenario(
    start_year=2026,
    years=3,
    people=(Person(1953),),
    accounts=(
        Account("ira", "ira", D(500000), D("0.05")),
        Account("roth", "roth", D(100000), D("0.04"), withdrawals=(Withdrawal(D(5000), D("0.10"), 74),)),
    ),
    taxable_balance=D(60000),
    taxable_return=D("0.02"),
    qualified_share=D("0.5"),
    living_expenses=D(56000),
    inflation=D("0.03"),
    temporary_expenses=(Expense(D(25000), 2028, 2028),),
    auto_withdrawals=True,
    taxable_minimum=D(5000),
    federal_index=D("0.03"),
)

# year: (age, rmd, scheduled, automatic, living, temporary, passes, interest, qualified,
#        agi, deduction, taxable income, ordinary tax, federal tax, end taxable, end ira, end roth)
EXPECTED = {
    2026: (73, 18900, 0, 0, 56000, 0, 1, 400, 400, 19700, 24200, 0, 0, 0, 23700, 505600, 104000),
    2027: (74, 19800, 5000, 14900, 57700, 0, 4, 100, 200, 35000, 24700, 10300, 1000, 1000, 5000, 495300, 103100),
    2028: (75, 20100, 5500, 66600, 59400, 25000, 6, 100, 100, 86900, 24500, 62400, 8000, 8000, 5000, 431200, 101600),
}


def test_golden_m2_core():
    p = project(S)
    assert p.warnings == []
    assert [r.year for r in p.rows] == [2026, 2027, 2028]
    for r in p.rows:
        want = tuple(D(x) for x in EXPECTED[r.year])
        got = (
            r.age,
            r.rmd,
            r.scheduled,
            r.automatic,
            r.living_expenses,
            r.temporary_expenses,
            r.iterations,
            r.interest,
            r.qualified_dividends,
            r.tax.agi,
            r.tax.deduction,
            r.tax.taxable_income,
            r.tax.ordinary_tax,
            r.tax.total,
            r.end["taxable"],
            r.end["ira"],
            r.end["roth"],
        )
        assert got == want, r.year
    r = p.rows[2]
    assert r.start == {"taxable": D(5000), "ira": D(495300), "roth": D(103100)}
    assert r.earnings == {"taxable": D(200), "ira": D(22600), "roth": D(4000)}
    assert p.rows[0].earnings == {"taxable": D(800), "ira": D(24500), "roth": D(4000)}
    assert p.rows[1].earnings == {"taxable": D(300), "ira": D(24400), "roth": D(4100)}
    assert r.tax.qd_tax == 0 and r.tax.niit == 0
