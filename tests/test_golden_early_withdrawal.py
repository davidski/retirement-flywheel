"""docs/examples/golden-early-withdrawal.md: the 10% early-withdrawal penalty (SPEC 8.4), single person, synthetic figures."""

from decimal import Decimal as D

from flywheel.engine import Account, Person, Scenario, Withdrawal, project

# A. scheduled draw across the age boundary: born 1968, so age 59 in 2027 (penalized) and 60 in 2028 (not). Round_To $0.01.
A = Scenario(
    start_year=2027,
    years=2,
    people=(Person(1968),),
    accounts=(Account("ira", "ira", D(300000), D(0), withdrawals=(Withdrawal(D(20000), start_age=59),)),),
    taxable_balance=D(50000),
    taxable_return=D(0),
    qualified_share=D(0),
    living_expenses=D(30000),
    round_to=D("0.01"),
)

# B. automatic draw solved with the penalty inside the loop: age 59, default Round_To $100, one year.
B = Scenario(
    start_year=2027,
    years=1,
    people=(Person(1968),),
    accounts=(Account("ira", "ira", D(300000), D(0)),),
    taxable_balance=D(10000),
    taxable_return=D(0),
    qualified_share=D(0),
    living_expenses=D(40000),
    auto_withdrawals=True,
)


def test_golden_scheduled_boundary():
    p = project(A)
    assert p.warnings == []
    y1, y2 = p.rows
    assert (y1.age, y1.scheduled, y1.tax.agi, y1.tax.taxable_income) == (59, D(20000), D(20000), D(3400))
    assert (y1.tax.ordinary_tax, y1.tax.penalty, y1.penalty, y1.tax.total) == (D(340), D(2000), D(2000), D(2340))
    assert (y1.end["taxable"], y1.end["ira"]) == (D(37660), D(280000))
    assert (y2.age, y2.tax.ordinary_tax, y2.tax.penalty, y2.penalty, y2.tax.total) == (60, D(340), 0, 0, D(340))
    assert (y2.end["taxable"], y2.end["ira"]) == (D(27320), D(260000))


def test_golden_automatic_draw_covers_the_penalty():
    (r,) = project(B).rows
    assert r.iterations == 6  # draws 0, 30,000, 34,400, 35,300, 35,500, 35,600 (repeated 35,600 ends it)
    assert r.automatic == D(35600)
    assert (r.tax.agi, r.tax.taxable_income, r.tax.ordinary_tax, r.tax.penalty, r.tax.total) == (
        D(35600),
        D(19000),
        D(2000),
        D(3600),
        D(5600),
    )
    assert r.end["taxable"] == 0 and r.end["ira"] == D(264400)
