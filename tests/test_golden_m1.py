"""docs/examples/golden-m1.md: one year, single, IRA + taxable."""

import dataclasses
from decimal import Decimal as D

import pytest

from flywheel.engine import Account, Person, Scenario, load_year, project

S = Scenario(
    start_year=2027,
    years=1,
    people=(Person(1952),),
    accounts=(Account("ira", "ira", D(984000), D(0)),),
    taxable_balance=D(1000000),
    taxable_return=D("0.04"),
    qualified_share=D("0.8"),
    round_to=D("0.01"),
)


def row(s=S, data_for=None):
    p = project(s, data_for)
    assert p.warnings == []
    return p.rows[0]


def test_exact_cents():
    r = row()
    t = r.tax
    assert r.age == 75 and r.rmd == D(40000)
    assert r.start["taxable"] + r.rmd == D(1040000)
    assert r.earnings["taxable"] == D(40800)
    assert r.interest == D(8160) and r.qualified_dividends == D(32640)
    assert t.agi == D(80800)
    assert t.deduction == D(24352)  # senior deduction phased out: 6000 - 6% x (80800 - 75000)
    assert t.taxable_income == D(56448)
    assert t.ordinary_taxable == D(23808)
    assert t.ordinary_tax == D("2600.96")
    assert t.qd_taxed_0 == D(27242)
    assert t.qd_tax == D("809.70")
    assert t.niit == 0
    assert t.total == D("3410.66")
    assert r.end["taxable"] == D(1040000) + D(40800) - D("3410.66")
    assert r.end["ira"] == D(944000)


def rpm_2026_brackets(year):
    """D1: RPM v27 uses the 2026 single brackets in its first year (2027). D2: its senior-deduction phase-out rate is 0."""
    d = load_year(year)
    d["federal"]["senior_deduction"]["phase_out_rate"] = D(0)
    d["federal"]["brackets"]["single"] = [
        [D(lo), D(rate)]
        for lo, rate in [[0, ".10"], [12400, ".12"], [50400, ".22"], [105700, ".24"], [201775, ".32"], [256225, ".35"], [640600, ".37"]]
    ]
    return d


def test_rpm_v27_data():  # RPM's figures (D1, D2) alone reproduce its $3,300; no parity switch is needed
    r = row(dataclasses.replace(S, round_to=D(100)), rpm_2026_brackets)
    t = r.tax
    assert r.qualified_dividends == D(32600) and r.interest == D(8200)
    assert t.agi == D(80800) and t.deduction == D(24700)  # D2: full senior deduction (law: 24,352)
    assert t.taxable_income == D(56100) and t.ordinary_taxable == D(23500)
    assert t.ordinary_tax == D(2500)
    assert t.qd_tax == D(800)
    assert t.total == D(3300)


def test_defaults_round_to_100():
    r = row(dataclasses.replace(S, round_to=D(100)))
    t = r.tax
    assert t.deduction == D(24400) and t.ordinary_taxable == D(23800)
    assert t.ordinary_tax == D(2600) and t.qd_tax == D(800)
    assert t.total == D(3400)


@pytest.mark.parametrize(
    "bad",
    [
        {"qualified_share": D("1.5")},
        {"qualified_share": D("-0.1")},
        {"taxable_balance": D(-1)},
        {"taxable_return": D(-1)},
        {"people": (Person(2028),)},
        {"people": (Person(1952), Person(1950), Person(1949))},  # at most two people
        {"round_to": D(0)},
        {"withdrawal_order": ("nope",)},
        {"start_year": 2025},
        {"start_year": 2026.5},
    ],
)
def test_invalid_scenario_rejected(bad):
    with pytest.raises(ValueError):
        dataclasses.replace(S, **bad)
