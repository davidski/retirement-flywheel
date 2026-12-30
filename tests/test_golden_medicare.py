"""docs/examples/golden-medicare.md: IRMAA (entered and looked-back MAGI, indexing), base premiums, SPIA, events."""

from decimal import Decimal as D

from flywheel.engine import Account, Event, MedicareConfig, Person, Scenario, Spia, Withdrawal, project

S = Scenario(
    start_year=2026,
    years=3,
    people=(Person(1953),),
    accounts=(Account("ira", "ira", D(800000), D(0), withdrawals=(Withdrawal(D(100000), D(0), 73),)),),
    taxable_balance=D(300000),
    taxable_return=D("0.02"),
    qualified_share=D("0.5"),
    living_expenses=D(60000),
    inflation=D("0.03"),
    federal_index=D("0.03"),
    round_to=D("0.01"),
    medicare=MedicareConfig(prior_magi=(D(120000), D(150000)), part_d=True, part_d_premium=D(40), base_premiums=True),
    spia=Spia(D(100000), "taxable", 73, 73, D(12000), cola=D("0.02"), exclusion_ratio=D("0.6")),
    events=(Event(73, cash_in=D(25000), ltcg=D(8000)), Event(74, cash_out=D(15000)), Event(75, cash_in=D(10000))),
)

# year: (rmd, living incl. IRMAA, irmaa, tier, lookback, premiums, magi, spia payment, spia taxable, events net,
#        taxable earnings, agi, deduction, taxable income, ordinary tax, federal tax, end taxable, end ira)
EXPECTED = {
    2026: (
        "30188.68",
        "61148.40",
        "1148.40",
        1,
        "120000",
        "2914.80",
        "149019.93",
        "12000",
        "4800",
        "25000",
        "6031.25",
        "149019.93",
        "19708.80",
        "129311.13",
        "20988.92",
        "22641.26",
        "286515.47",
        "669811.32",
    ),
    2027: (
        "26267.11",
        "64789.20",
        "2989.20",
        2,
        "150000",
        "3007.20",
        "137594.53",
        "12240",
        "5040",
        "-15000",
        "6287.42",
        "137594.53",
        "20944.33",
        "116650.20",
        "19600.56",
        "20072.12",
        "328441.48",
        "543544.21",
    ),
    2028: (
        "22095.29",
        "66726.00",
        "3072.00",
        2,
        "149019.93",
        "3097.63",
        "134696.48",
        "12484.80",
        "5284.80",
        "10000",
        "7316.39",
        "134696.48",
        "21668.21",
        "113028.27",
        "18439.16",
        "18987.89",
        "391526.44",
        "421448.92",
    ),
}


def test_golden_medicare():
    p = project(S)
    assert p.warnings == []
    for r in p.rows:
        e = EXPECTED[r.year]
        want = tuple(D(x) if isinstance(x, str) else x for x in e)
        m = r.medicare
        got = (
            r.rmd,
            r.living_expenses,
            m.irmaa,
            m.tier,
            m.lookback_magi,
            m.premiums,
            m.magi,
            r.spia.payment,
            r.spia.taxable,
            r.events.net,
            r.earnings["taxable"],
            r.tax.agi,
            r.tax.deduction,
            r.tax.taxable_income,
            r.tax.ordinary_tax,
            r.tax.total,
            r.end["taxable"],
            r.end["ira"],
        )
        assert got == want, r.year
        assert m.enrolled == 1 and r.aca_eligible == (False,)
    assert [r.spia.purchase for r in p.rows] == [D(100000), 0, 0]
    assert [r.events.ltcg for r in p.rows] == [D(8000), 0, 0]
    assert [r.tax.qd_tax for r in p.rows] == [D("1652.34"), D("471.56"), D("548.73")]
