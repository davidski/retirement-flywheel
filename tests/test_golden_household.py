"""docs/examples/golden-household.md: a couple 2026-2028, then the survivor files single in 2029."""

from decimal import Decimal as D

from flywheel.engine import Account, IncomeStream, Person, Scenario, SSBenefit, Withdrawal, project

S = Scenario(
    start_year=2026,
    years=4,
    round_to=D("0.01"),
    people=(Person(1952, death_age=76), Person(1956)),
    accounts=(
        Account("ira1", "ira", D(300000), D(0), owner=0, withdrawals=(Withdrawal(D(60000), D(0), 74, 75),)),
        Account("ira2", "ira", D(100000), D(0), owner=1),
    ),
    taxable_balance=D(200000),
    taxable_return=D(0),
    qualified_share=D(0),
    living_expenses=D(80000),
    ss=(
        SSBenefit(owner=0, current=D(30000), cola=D("0.02")),
        SSBenefit(owner=1, pia=D(20000), claim_age=70, first_months=6, cola=D("0.02")),
    ),
    incomes=(
        IncomeStream("pension", D(24000), start_age=70, owner=0, survivor=D("0.5")),
        IncomeStream("other", D(5000), D("0.03"), start_age=70, owner=0),
        IncomeStream("earned", D(30000), start_age=60, end_age=70, owner=1),
    ),
)

# year: (joint, ss1, ss2, pension, other, earned, rmd, scheduled, taxable ss, agi, deduction, taxable income,
#        federal tax, end taxable, end ira1, end ira2)
EXPECTED = {
    2026: (
        True,
        "30000",
        "12933.34",
        "24000",
        "5000",
        "30000",
        "11764.71",
        "60000",
        "36493.34",
        "167258.05",
        "45429.03",
        "121829.02",
        "16226.38",
        "277471.67",
        "228235.29",
        "100000",
    ),
    2027: (
        True,
        "30600",
        "26384",
        "24000",
        "5150",
        "0",
        "9277.86",
        "60000",
        "48436.40",
        "146864.26",
        "48600",
        "98264.26",
        "11279.71",
        "341603.82",
        "158957.43",
        "100000",
    ),
    2028: (
        True,
        "31212",
        "26911.68",
        "24000",
        "5304.50",
        "0",
        "6707.06",
        "0",
        "23912.39",
        "59923.95",
        "48600",
        "11323.95",
        "1132.40",
        "354606.66",
        "152250.37",
        "100000",
    ),
    2029: (
        False,
        "31836.24",
        "0",
        "12000",
        "5463.64",
        "0",
        "9518.88",
        "0",
        "12065.54",
        "39048.06",
        "18700",
        "20348.06",
        "2185.77",
        "331239.65",
        "146505.07",
        "96226.42",
    ),
}


def test_golden_household():
    p = project(S)
    assert p.warnings == []
    assert [r.year for r in p.rows] == [2026, 2027, 2028, 2029]
    for r in p.rows:
        h = r.household
        want = tuple(x if isinstance(x, bool) else D(x) for x in EXPECTED[r.year])
        assert h.mfj == want[0], r.year
        # 2029: person 1 is dead; the survivor (person 2) gets the deceased's larger benefit
        assert h.ss == ((want[1], want[2]) if h.mfj else (D(0), want[1])), r.year
        assert (h.pension, h.other, h.earned) == want[3:6], r.year
        assert (
            r.rmd,
            r.scheduled,
            h.ss_taxable,
            r.tax.agi,
            r.tax.deduction,
            r.tax.taxable_income,
            r.tax.total,
            r.end["taxable"],
            r.end["ira1"],
            r.end["ira2"],
        ) == want[6:], r.year
