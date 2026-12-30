"""SPEC 4.5: taxable-account average-cost basis. One person, no returns, so every figure is hand-checkable."""

import dataclasses
from decimal import ROUND_HALF_UP
from decimal import Decimal as D

from engine import Account, Person, Scenario, project
from engine.income import IncomeStream
from tests.test_golden_allocation import S as ALLOCATION

BASE = Scenario(
    start_year=2026,
    years=1,
    people=(Person(1960),),
    accounts=(),
    taxable_balance=D(100000),
    taxable_basis=D(60000),
    taxable_return=D(0),
    qualified_share=D(0),
    living_expenses=D(20000),
    round_to=D(1),
    exclude_taxes=True,  # the tax lines still show AGI, so the gain is visible without tax data
)


def row(s):
    p = project(s)
    assert p.warnings == []
    return p.rows[0]


def test_net_sale_realizes_the_embedded_share_of_the_gain():
    # No cash in: sale 20,000 of a 100,000 balance with basis 60,000 -> gain 20,000 x (1 - 60/100) = 8,000;
    # basis falls by 20,000 x 60/100 = 12,000.
    r = row(BASE)
    assert (r.realized_gain, r.basis, r.end["taxable"]) == (D(8000), D(48000), D(80000))
    assert r.tax.agi == D(8000)  # taxed as LTCG: it reaches AGI


def test_income_that_covers_spending_sells_nothing():
    # 25,000 pension >= 20,000 living: no sale, no gain. The pension adds its own basis: 60,000 + 25,000 = 85,000
    # against a 105,000 balance.
    r = row(dataclasses.replace(BASE, incomes=(IncomeStream("pension", D(25000)),)))
    assert (r.realized_gain, r.basis, r.end["taxable"]) == (D(0), D(85000), D(105000))
    assert r.tax.agi == D(25000)


def test_blank_basis_ignores_basis():
    r = row(dataclasses.replace(BASE, taxable_basis=None))
    assert (r.realized_gain, r.basis, r.end["taxable"]) == (D(0), D(80000), D(80000))
    assert r.tax.agi == D(0)


def test_automatic_withdrawal_solves_with_the_gain_and_the_gain_raises_tax():
    # Selling the whole 100,000 balance to cover living expenses and tax; the IRA draw W tops up the shortfall.
    # The gain, the tax and W depend on each other, so rebuild the gain from the row's own figures (no returns,
    # so inflow is W alone): sale = living + tax - W, balance = start + W, basis = min(20,000 + W, balance).
    s = dataclasses.replace(
        BASE,
        accounts=(Account("ira", "ira", D(300000), D(0)),),
        taxable_balance=D(100000),
        taxable_basis=D(20000),
        living_expenses=D(200000),
        auto_withdrawals=True,
        exclude_taxes=False,
    )
    p = project(s)
    assert not [w for w in p.warnings if w.kind == "auto_nonconv"]
    r = p.rows[0]
    W, tax = r.automatic, r.tax.total
    balance = r.start["taxable"] + W
    sale = min(balance, max(D(0), r.living_expenses - W + tax))
    want = (sale * (1 - min(D(20000) + W, balance) / balance)).quantize(D(1), ROUND_HALF_UP)
    assert 0 < r.iterations < 50 and r.realized_gain == want > 0
    assert abs(r.end["taxable"]) <= 1  # minimum 0: W covers the shortfall, within the solve's $1 tolerance (8.3)
    plain = project(dataclasses.replace(s, taxable_basis=None)).rows[0]
    assert tax > plain.tax.total and r.tax.agi - plain.tax.agi > 0  # the gain is income


def test_parity_ignores_basis():
    # P18: the same results with or without a basis, and no gain.
    s = dataclasses.replace(BASE, parity=True, exclude_taxes=False)
    r = row(s)
    assert (r.realized_gain, r.basis) == (D(0), r.end["taxable"])
    assert r == row(dataclasses.replace(s, taxable_basis=None))


def test_undistributed_earnings_are_the_embedded_gain_once_basis_is_on():
    # 4.4/4.5: the golden allocation plan sells to cover spending. With a basis the undistributed share is taxed
    # when sold; the gain is the whole AGI difference.
    with_basis = project(dataclasses.replace(ALLOCATION, taxable_basis=ALLOCATION.taxable_balance)).rows[0]
    without = project(ALLOCATION).rows[0]
    assert without.realized_gain == 0 and with_basis.realized_gain > 0
    assert with_basis.tax.agi - without.tax.agi == with_basis.realized_gain
