import dataclasses
from decimal import Decimal as D

import pytest

from flywheel.engine import Account, Person, Scenario, Withdrawal, project, year_data
from flywheel.engine.conversions import Contribution, Conversions, Qcd, Schedule, qcd_limit, rmd_divisor

CENT = D("0.01")


def scen(accounts, **kw):
    base = dict(
        start_year=2026,
        years=3,
        people=(Person(1953),),
        accounts=accounts,
        taxable_balance=D(100000),
        taxable_return=D(0),
        qualified_share=D(0),
        round_to=CENT,
    )
    return Scenario(**{**base, **kw})


def ira(bal=300000, **kw):
    return Account("ira", "ira", D(bal), D(0), **kw)


CONV = Account("conv", "roth", D(0), D(0))


def test_joint_life_divisor():
    d = year_data(2026)
    # IRS Table II spot values (26 CFR 1.401(a)(9)-9(d)); owner 72/spouse 61 is the gap-11 corner
    assert rmd_divisor(d, 72, 61) == D("28.1") and rmd_divisor(d, 73, 60) == D("28.6")
    assert rmd_divisor(d, 90, 76) == D("14.7")  # Pub. 590-B prints 14.8, the regulation 14.7
    assert rmd_divisor(d, 120, 109) == D("2.0")
    # spouse not more than 10 years younger: Uniform Lifetime
    assert rmd_divisor(d, 73, 63) == D("26.5") and rmd_divisor(d, 73, None) == D("26.5")
    # past the table's ends: owner 120+ uses row 120, spouse under 20 uses column 20
    assert rmd_divisor(d, 125, 105) == rmd_divisor(d, 120, 105)
    assert rmd_divisor(d, 75, 10) == rmd_divisor(d, 75, 20)
    # the Joint Life factor is never below the Uniform one
    for age in range(72, 121):
        assert rmd_divisor(d, age, age - 11) >= rmd_divisor(d, age)


def test_joint_life_rmd_in_projection():
    p = project(scen((ira(spouse_birth_year=1966),), years=1))
    assert p.rows[0].rmd == D("10489.51")  # 300,000 / 28.6
    assert project(scen((ira(spouse_birth_year=1960),), years=1)).rows[0].rmd == D("11320.75")  # gap 7: 300,000 / 26.5


def test_rmd_uses_prior_year_end_balance():
    p = project(scen((Account("ira", "ira", D(300000), D("0.05")),), years=2))
    assert p.rows[1].start["ira"] == p.rows[0].end["ira"]
    assert p.rows[1].rmd == (p.rows[0].end["ira"] / D("25.5")).quantize(CENT)  # age 74, start-of-year balance


def test_qcd_counts_toward_rmd():
    s = scen((ira(),), years=1, qcds=(Qcd("ira", 73, D(4000), 1),))
    r = project(s).rows[0]
    assert (r.rmd, r.qcd) == (D("11320.75"), D(4000))
    assert r.end["ira"] == D(300000) - D("11320.75")  # the IRA pays the RMD once, not RMD + QCD
    assert r.tax.agi == D("7320.75")  # taxable RMD 11,320.75 - 4,000
    assert r.end["taxable"] == D(100000) + D("7320.75") - r.tax.total


def test_qcd_larger_than_rmd_reduces_ira_and_is_not_income():
    r = project(scen((ira(),), years=1, qcds=(Qcd("ira", 73, D(15000), 1),))).rows[0]
    assert r.rmd == D("11320.75") and r.end["ira"] == D(285000)
    assert r.tax.agi == 0 and r.end["taxable"] == D(100000)  # excess is not an extra taxable distribution


def test_qcd_before_rmd_age_and_eligible_age():
    # born 1956: age 70 in 2026, RMD from 73; QCD allowed from 70.5, i.e. age 71 in whole years
    p = project(scen((ira(),), people=(Person(1956),), qcds=(Qcd("ira", 70, D(5000), 4),)))
    assert [r.qcd for r in p.rows] == [0, 5000, 5000] and [r.rmd for r in p.rows] == [0, 0, 0]
    assert p.rows[1].end["ira"] == D(295000) and p.rows[1].tax.agi == 0  # reduces the IRA, no income
    assert [w for w in p.warnings if "eligible age" in w] == ["2026: QCD from ira before the eligible age (owner is 70)"]


def test_qcd_cap_limit_and_balance():
    p = project(scen((ira(200000),), years=1, qcds=(Qcd("ira", 73, D(70000), 1), Qcd("ira", 73, D(70000), 1))))
    assert p.rows[0].qcd == D(111000) and any("capped at 41000" in w for w in p.warnings)  # 2026 limit
    low = project(scen((ira(3000),), years=1, qcds=(Qcd("ira", 73, D(5000), 1),)))
    assert low.rows[0].qcd == D(3000) and low.rows[0].end["ira"] == 0 and any("capped" in w for w in low.warnings)


def test_qcd_limit_indexing():
    assert qcd_limit(year_data(2026), 2026, D("0.03")) == 111000
    assert qcd_limit(year_data(2027), 2027, D("0.03")) == 114000
    assert qcd_limit(year_data(2028, D("0.03")), 2028, D("0.03")) == 117000  # 114,000 x 1.03 = 117,420
    assert qcd_limit(year_data(2030), 2030, D(0)) == 114000
    assert qcd_limit(year_data(2030), 2030, D("0.03")) == 125000  # 114,000 x 1.03^3 = 124,572.8 to the nearest 1,000


def test_entered_conversion_cap_order_and_tax():
    accts = (ira(100000, withdrawals=(Withdrawal(D(30000)), Withdrawal(D(20000)))), CONV)
    c = Conversions("ira", "conv", entered=((2026, D(60000)), (2027, D(500000))))
    p = project(scen(accts, years=2, conversions=c))
    r = p.rows[0]
    # RMD 3,773.58 -> 96,226.42; withdrawal 1 takes 30,000, conversion 60,000 fits, withdrawal 2 takes the last 6,226.42
    assert (r.rmd, r.conversion, r.scheduled) == (D("3773.58"), D(60000), D("36226.42"))
    assert r.end["ira"] == 0 and r.end["conv"] == D(60000)
    assert r.tax.agi == D("3773.58") + 60000 + D("36226.42")  # the conversion is income
    assert r.end["taxable"] == D(100000) + D("3773.58") + D("36226.42") - r.tax.total  # tax paid from taxable
    assert any("2026" in w and "scheduled withdrawal from ira capped at 6226.42" in w for w in p.warnings)
    assert p.rows[1].conversion == 0 and any("2027: conversion from ira capped at 0" in w for w in p.warnings)


def test_conversion_capped_at_available_includes_contribution():
    accts = (ira(10000, contribution=Contribution(D(5000), start_age=73)), CONV)
    c = Conversions("ira", "conv", entered=((2026, D(50000)),))
    p = project(scen(accts, years=1, conversions=c))
    rmd = D("377.36")  # 10,000 / 26.5
    assert p.rows[0].conversion == D(15000) - rmd and p.rows[0].end["ira"] == 0
    assert any("conversion from ira capped" in w for w in p.warnings)


def test_calculated_conversion_schedule():
    c = Conversions("ira", "conv", schedule=Schedule(D(10000), D("0.5"), 72))  # blank end age: to the horizon
    p = project(scen((ira(30000), CONV), years=3, conversions=c))
    # 10,000, then 15,000 (+50%), then 22,500 of which only 3,128 - RMD 127.15 fits
    r = p.rows
    assert [x.conversion for x in r] == [10000, 15000, D("3000.85")] and r[2].end["ira"] == 0
    assert any("2028: conversion from ira capped at 3000.85 (wanted 22500.00)" in w for w in p.warnings)
    s = Conversions("ira", "conv", schedule=Schedule(D(1000), D("0.1"), 74, 74))  # only age 74 (2027)
    assert [x.conversion for x in project(scen((ira(), CONV), years=3, conversions=s)).rows] == [0, 1000, 0]
    late = Conversions("ira", "conv", schedule=Schedule(D(1000), D("0.1"), 60))  # start age already passed: starts in year 1
    assert project(scen((ira(), CONV), years=2, conversions=late)).rows[0].conversion == 1000


def test_conversion_account_opening_balance_and_entered_withdrawals():
    conv = Account("conv", "roth", D(5000), D("0.10"))
    c = Conversions("ira", "conv", entered=((2026, D(1000)),), withdrawals=((2026, D(7000)), (2027, D(100))))
    p = project(scen((ira(), conv), years=2, conversions=c))
    r = p.rows[0]
    assert r.start["conv"] == 5000  # opening balance counts (V30 is not reproduced)
    assert r.scheduled == D(6000)  # 7,000 asked, capped at opening balance + this year's conversion
    assert r.end["conv"] == 0 and any("scheduled withdrawal from conv capped at 6000" in w for w in p.warnings)
    assert p.rows[1].scheduled == 0  # nothing left, and earnings never count as available


def test_contributions():
    accts = (
        ira(0, contribution=Contribution(D(1000), D("0.10"), 60, 74)),
        Account("roth", "roth", D(0), D(0), contribution=Contribution(D(500), start_age=74)),
    )
    p = project(scen(accts, years=3, people=(Person(1953, 80),)))  # no RMD in the window
    assert [r.contributions for r in p.rows] == [1000, D(1100) + 500, 500]  # past start age starts in year 1
    r = p.rows[0]
    assert r.end["ira"] == 1000 and r.end["taxable"] == 99000 and r.tax.agi == -1000  # deducted from AGI
    assert p.rows[1].end["roth"] == 500  # Roth contributions are not deducted
    assert p.rows[2].end["ira"] == D(1000) + 1100  # end age 74: none in 2028, age 75


def test_contribution_flows_earn_half_a_year():
    p = project(scen((Account("roth", "roth", D(1000), D("0.10"), contribution=Contribution(D(200))),), years=1))
    assert p.rows[0].earnings["roth"] == D(110)  # 10% x (1,000 + 1,200) / 2


def test_baseline_has_no_conversions():
    s = scen((ira(), CONV), conversions=Conversions("ira", "conv", entered=((2026, D(1000)),)))
    base = project(dataclasses.replace(s, conversions=None)).rows[0]
    assert base.conversion == 0 and base.end["conv"] == 0 and project(s).rows[0].end["conv"] == 1000


def test_parity_does_not_change_conversions():
    # no 13a quirk applies to conversions, QCDs or contributions
    s = scen(
        (ira(spouse_birth_year=1966), CONV),
        conversions=Conversions("ira", "conv", entered=((2026, D(1000)),)),
        qcds=(Qcd("ira", 73, D(500), 1),),
    )
    a, b = project(s).rows[0], project(dataclasses.replace(s, parity=True)).rows[0]
    assert (a.rmd, a.conversion, a.qcd, a.end) == (b.rmd, b.conversion, b.qcd, b.end)


@pytest.mark.parametrize(
    "kw",
    [
        dict(conversions=Conversions("ira", "ira", entered=())),  # target must be a Roth
        dict(conversions=Conversions("roth", "conv")),  # source must be an IRA
        dict(conversions=Conversions("ira", "nope")),
        dict(conversions=Conversions("ira", "conv", entered=((2026, D(1)),), schedule=Schedule(D(1)))),
        dict(conversions=Conversions("ira", "conv", entered=((2026, D(1)), (2026, D(2))))),
        dict(conversions=Conversions("ira", "conv", withdrawals=((2026, D(-1)),))),
        dict(qcds=(Qcd("roth", 73, D(1), 1),)),
        dict(qcds=(Qcd("nope", 73, D(1), 1),)),
    ],
)
def test_validation(kw):
    with pytest.raises(ValueError):
        scen((ira(), CONV, Account("roth", "roth", D(0), D(0))), **kw)


def test_validation_accounts():
    with pytest.raises(ValueError):  # conversion account owner must be the source owner
        scen(
            (ira(), Account("conv", "roth", D(0), D(0), owner=1)),
            people=(Person(1953), Person(1955)),
            conversions=Conversions("ira", "conv"),
        )
    with pytest.raises(ValueError):  # no contribution into the conversion account
        scen((ira(), Account("conv", "roth", D(0), D(0), contribution=Contribution(D(1)))), conversions=Conversions("ira", "conv"))
    with pytest.raises(ValueError):  # Joint Life only on an IRA
        scen((Account("roth", "roth", D(0), D(0), spouse_birth_year=1966),))
    for bad in (dict(amount=D(-1)), dict(amount=D(1), change=D(-1)), dict(amount=D(1), start_age=5, end_age=4)):
        with pytest.raises(ValueError):
            Contribution(**bad)
    with pytest.raises(ValueError):
        Qcd("ira", 73, D(1), 0)


def test_a_switched_off_account_cannot_take_a_conversion():
    off = lambda a: dataclasses.replace(a, include=False)
    c = Conversions("ira", "conv", entered=((2026, D(1000)),))
    scen((ira(100000), CONV), conversions=c)  # both on: fine
    for accts in ((off(ira(100000)), CONV), (ira(100000), off(CONV))):  # a switched-off source or target
        with pytest.raises(ValueError):
            scen(accts, conversions=c)


def test_a_switched_off_qcd_stream_leaves_no_trace_in_the_comparison():
    from flywheel.engine import compare

    def plan(*qcds):
        return scen((ira(),), years=4, qcds=qcds)

    # an on stream is capped by the owner's limit (a warning) and paid; the off stream is neither
    big = Qcd("ira", 73, D(500000), 2)
    assert compare(plan(dataclasses.replace(big, include=False))) == compare(plan())
    assert compare(plan(dataclasses.replace(big, include=False))).plan.warnings == compare(plan()).plan.warnings
    assert compare(plan(big)) != compare(plan()) and compare(plan(big)).plan.warnings
    assert compare(plan(Qcd("ira", 73, D(4000), 2), dataclasses.replace(big, include=False))) == compare(plan(Qcd("ira", 73, D(4000), 2)))


def test_a_switched_off_qcd_stream_still_needs_a_traditional_ira_source():
    with pytest.raises(ValueError):
        scen((ira(), CONV), qcds=(Qcd("conv", 73, D(1), 1, include=False),))
    with pytest.raises(ValueError):
        scen((ira(),), qcds=(Qcd("nope", 73, D(1), 1, include=False),))
