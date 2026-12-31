import dataclasses
from decimal import Decimal as D

from test_aca import BASE

from flywheel.app.views import cash_flags
from flywheel.engine import Account, compare


def flag(s):
    return [(c["case"], c["text"], c["year"]) for c in cash_flags(compare(s))]


def test_cash_flags():
    assert flag(BASE) == []
    # spending above what the scheduled IRA draw puts in taxable, while the IRA still holds plenty
    short = dataclasses.replace(BASE, living_expenses=D(80000))
    assert flag(short) == [("Plan", "taxable account negative", 2026), ("Baseline", "taxable account negative", 2026)]
    # an IRA too small to cover anything: every account together ends below 0
    broke = dataclasses.replace(short, accounts=(Account("ira", "ira", D(10000), D(0)),))
    assert flag(broke) == [("Plan", "out of money", 2026), ("Baseline", "out of money", 2026)]
