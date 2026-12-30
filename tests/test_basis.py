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
    # 25,000 pension >= 20,000 living: no sale, no gain. The 5,000 surplus stays with its own basis: 60,000 + 5,000
    # against a 105,000 balance.
    r = row(dataclasses.replace(BASE, incomes=(IncomeStream("pension", D(25000)),)))
    assert (r.realized_gain, r.basis, r.end["taxable"]) == (D(0), D(65000), D(105000))
    assert r.tax.agi == D(25000)


def test_cash_pays_first_and_only_the_rest_is_sold():
    # 30,000 income against 50,000 spending: cash is spent first, 20,000 is sold from holdings of 100,000 with
    # basis 60,000 -> gain 20,000 x 0.4 = 8,000; basis 60,000 - 20,000 x 0.6 = 48,000 (not drifting up by the income).
    r = row(dataclasses.replace(BASE, living_expenses=D(50000), incomes=(IncomeStream("pension", D(30000)),)))
    assert (r.realized_gain, r.basis, r.end["taxable"]) == (D(8000), D(48000), D(80000))
    assert r.tax.agi == D(38000)


def test_taxed_earnings_add_basis_but_are_not_cash():
    # 10% on the 4.1 average of 100,000 and 80,000 = 9,000 of ordinary interest: holdings basis 60,000 + 9,000 = 69,000,
    # value 109,000. Selling 20,000 -> gain 20,000 x (1 - 69/109) = 7,339; basis 69,000 x (1 - 20/109).
    r = row(dataclasses.replace(BASE, taxable_return=D("0.1")))
    assert (r.realized_gain, r.basis) == (D(7339), D(69000) * 89 / 109)
    assert r.tax.agi == D(9000) + r.realized_gain


def test_gain_and_tax_are_solved_together():
    # Without automatic withdrawals the sale is living expenses plus the tax on the gain, which depends on the gain:
    # holdings 500,000 with basis 100,000, so gain = (100,000 + tax) x 0.8 exactly.
    r = row(dataclasses.replace(BASE, taxable_balance=D(500000), taxable_basis=D(100000), living_expenses=D(100000), exclude_taxes=False))
    assert r.tax.total > 0
    assert r.realized_gain == ((D(100000) + r.tax.total) * D("0.8")).quantize(D(1), ROUND_HALF_UP)


def test_blank_basis_ignores_basis():
    r = row(dataclasses.replace(BASE, taxable_basis=None))
    assert (r.realized_gain, r.basis, r.end["taxable"]) == (D(0), D(80000), D(80000))
    assert r.tax.agi == D(0)


def test_automatic_withdrawal_solves_with_the_gain_and_the_gain_raises_tax():
    # Selling the whole 100,000 balance to cover living expenses and tax; the IRA draw W tops up the shortfall.
    # The gain, the tax and W depend on each other, so rebuild the gain from the row's own figures (no returns,
    # so inflow is W alone): sale = living + tax - W out of the 100,000 holdings, basis 20,000.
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
    value = r.start["taxable"]
    sale = min(value, max(D(0), r.living_expenses - W + tax))
    want = (sale * (1 - D(20000) / value)).quantize(D(1), ROUND_HALF_UP)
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
