import copy
from decimal import Decimal as D

import pytest

from engine import Scenario, load_year, run_year

S = Scenario(
    year=2027, birth_year=1952, ira_balance=D(984000), taxable_balance=D(1000000),
    taxable_return=D("0.04"), qualified_share=D("0.8"),
)


def test_golden():
    r = run_year(S)
    assert r.age == 75
    assert r.rmd == D(40000)
    assert r.taxable_end_before == D(1040000)
    assert r.earnings == D(40800)
    assert r.interest == D(8160)
    assert r.qualified_dividends == D(32640)
    assert r.ordinary_income == D(48160)
    assert r.agi == D(80800)
    assert r.deduction == D(24700)
    assert r.taxable_income == D(56100)
    assert r.ordinary_taxable == D(23460)
    assert r.ordinary_tax == D("2559.20")
    assert r.qd_taxed_0 == D(27590)  # 0% band holds 27,590 of the 32,640
    assert r.qd_tax == D("757.50")
    assert r.niit == 0
    assert r.federal_tax == D("3316.70")


def test_parity_rpm_2026_brackets():
    data = copy.deepcopy(load_year(2027))
    data["federal"]["brackets"]["single"] = [
        [D(lo), D(r)] for lo, r in
        [[0, ".10"], [12400, ".12"], [50400, ".22"], [105700, ".24"],
         [201775, ".32"], [256225, ".35"], [640600, ".37"]]
    ]
    r = run_year(Scenario(**{**S.__dict__, "parity": True}), data)
    assert r.agi == D(80800) and r.deduction == D(24700)
    assert r.ordinary_taxable == D(23500)
    assert r.ordinary_tax == D(2500)
    assert r.qd_tax == D(800)
    assert r.federal_tax == D(3300)


def test_negative_return_is_not_income():
    r = run_year(Scenario(**{**S.__dict__, "taxable_return": D("-0.10")}))
    assert r.interest == 0 and r.qualified_dividends == 0
    assert r.ordinary_taxable <= r.taxable_income
    assert r.federal_tax >= 0


@pytest.mark.parametrize("bad", [
    {"qualified_share": D("1.5")},
    {"qualified_share": D("-0.1")},
    {"ira_balance": D(-1)},
    {"taxable_balance": D(-1)},
    {"taxable_return": D(-1)},
    {"birth_year": 2028},
])
def test_invalid_scenario_rejected(bad):
    with pytest.raises(ValueError):
        Scenario(**{**S.__dict__, **bad})
