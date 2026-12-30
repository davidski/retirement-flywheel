"""docs/examples/golden-allocation.md: three years, r-t rebalancing, glide path at 62, taxable split."""

from decimal import Decimal as D

from flywheel.engine import Account, Allocation, ClassReturns, Mix, Person, Scenario, Withdrawal, project

S = Scenario(
    start_year=2026,
    years=3,
    people=(Person(1966),),
    accounts=(
        Account("ira", "ira", D(200000), D(0), withdrawals=(Withdrawal(D(10000), D(0), 60),)),
        Account("roth", "roth", D(100000), D(0), withdrawals=(Withdrawal(D(5000), D(0), 61),)),
    ),
    taxable_balance=D(100000),
    taxable_return=D(0),
    qualified_share=D("0.25"),
    living_expenses=D(20000),
    round_to=D("0.01"),
    allocation=Allocation(
        method="c",
        mode="r-t",
        returns=ClassReturns(D("0.08"), D("0.04"), D("0.03"), D("0.01")),
        mixes={"taxable": Mix(D("0.4"), D("0.2"), D("0.3")), "ira": Mix(D("0.7"), D("0.3")), "roth": Mix(D("0.8"), D("0.2"))},
        target=D("0.6"),
        change_age=62,
        mixes_after={"taxable": Mix(D("0.2"), D("0.4"), D("0.3")), "ira": Mix(D("0.4"), D("0.6")), "roth": Mix(D("0.5"), D("0.5"))},
        target_after=D("0.5"),
        undistributed_share=D("0.5"),
    ),
)

# year: (earnings taxable, ira, roth; tax-exempt, undistributed, qualified, interest; AGI;
#        end taxable, ira, roth)
EXPECTED = {
    2026: ("4750.00", "12420.00", "7200.00", "855.00", "1947.50", "973.75", "973.75", "11947.50", "94750.00", "202420.00", "107200.00"),
    2027: ("4612.50", "12555.28", "7538.40", "830.25", "1891.13", "945.56", "945.56", "11891.12", "94362.50", "204975.28", "109738.40"),
    2028: ("3858.23", "11198.62", "8286.56", "826.76", "1515.74", "757.87", "757.86", "11515.73", "93220.73", "206173.90", "113024.96"),
}


def test_golden_allocation():
    p = project(S)
    assert p.warnings == []
    for r in p.rows:
        want = tuple(D(x) for x in EXPECTED[r.year])
        got = (
            r.earnings["taxable"],
            r.earnings["ira"],
            r.earnings["roth"],
            r.tax_exempt,
            r.undistributed,
            r.qualified_dividends,
            r.interest,
            r.tax.agi,
            r.end["taxable"],
            r.end["ira"],
            r.end["roth"],
        )
        assert got == want, r.year
        assert r.tax.total == 0
