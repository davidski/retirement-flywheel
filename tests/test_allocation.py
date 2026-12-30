import dataclasses
from decimal import Decimal as D

import pytest

from flywheel.engine import Allocation, ClassReturns, Mix, Person, Scenario, project, rnd
from tests.test_golden_allocation import S as GOLDEN

R = lambda x: rnd(x, D("0.01"))
KINDS = {"taxable": "taxable", "roth": "roth", "ira": "ira"}
TEN = ClassReturns(D("0.10"), D(0), D(0), D(0))  # only stocks earn: earnings = 10% of average stock


def alloc(mixes, target, mode="r-t", **kw):
    return Allocation(method="c", mode=mode, returns=kw.pop("returns", TEN), mixes=mixes, target=target, **kw)


def stock_earnings(a, start, end, kinds=KINDS, parity=False, age=60):
    return a.rebalance(age, {k: D(v) for k, v in start.items()}, {k: D(v) for k, v in end.items()}, kinds, parity, R)


def test_mode_o_exact_blended_rate_and_glide_path():
    # first mix rate = .5 x 7.5% + .3 x 4.5% + .2 x 3% = 5.7% exactly (RPM would round blends to 0.1%, V41)
    a = Allocation(
        method="c",
        returns=ClassReturns(D("0.075"), D("0.045"), D("0.03"), D("0.01")),
        mixes={"taxable": Mix(D("0.5"), D("0.3"), D("0.2"))},
        change_age=61,
        mixes_after={"taxable": Mix(D("0.25"), D("0.65"), D("0.1"))},
    )
    s = Scenario(
        start_year=2026,
        years=2,
        people=(Person(1966),),
        accounts=(),
        taxable_balance=D(100000),
        taxable_return=D(0),
        qualified_share=D(0),
        round_to=D("0.01"),
        allocation=a,
    )
    r1, r2 = project(s).rows
    assert (r1.earnings["taxable"], r1.tax_exempt) == (D("5700.00"), D("600.00"))  # 3% x 20% x 100,000
    # age 61: second mix, 5.1% on 105,700 = 5,390.70; tax-exempt 3% x 10% x 105,700
    assert (r2.earnings["taxable"], r2.tax_exempt) == (D("5390.70"), D("317.10"))
    assert r1.interest == D("5100.00") and r1.undistributed == 0  # earnings less tax-exempt


def test_method_a_tax_exempt_share_and_split():
    a = Allocation(tax_exempt_share=D("0.2"), undistributed_share=D("0.5"))
    s = Scenario(
        start_year=2026,
        years=1,
        people=(Person(1966),),
        accounts=(),
        taxable_balance=D(100000),
        taxable_return=D("0.05"),
        qualified_share=D("0.25"),
        round_to=D("0.01"),
        allocation=a,
    )
    r = project(s).rows[0]  # 5,000 earned: 1,000 tax-exempt, 4,000 left, half undistributed, 25% qualified
    assert (r.tax_exempt, r.undistributed, r.qualified_dividends, r.interest) == (1000, 2000, 1000, 1000)


def test_split_shares_summing_past_one_leave_no_negative_interest():
    a = Allocation(undistributed_share=D("0.8"))
    assert a.split(D(100), D(0), D("0.8"), R) == (0, 80, 20, 0)


def test_r_t_versus_t_r_order():
    # three bond-only accounts, 50% target: the 1,500 of stock goes Roth first (r-t) or taxable first (t-r)
    mixes = {n: Mix(D(0), D(1)) for n in KINDS}
    start = {"taxable": 1000, "roth": 1000, "ira": 1000}
    rt = stock_earnings(alloc(mixes, D("0.5")), start, start)[0]
    tr = stock_earnings(alloc(mixes, D("0.5"), "t-r"), start, start)[0]
    assert (rt["roth"], rt["taxable"], rt["ira"]) == (100, 50, 0)
    assert (tr["roth"], tr["taxable"], tr["ira"]) == (50, 100, 0)


def test_surplus_desired_stock_cut_from_the_end_of_the_order():
    mixes = {n: Mix(D(1)) for n in KINDS}  # everyone wants 100% stocks, target 50%
    start = {"taxable": 1000, "roth": 1000, "ira": 1000}
    e = stock_earnings(alloc(mixes, D("0.5")), start, start)[0]
    assert (e["roth"], e["taxable"], e["ira"]) == (100, 50, 0)  # IRA 1 (last) loses stock first


def test_flows_count_against_the_target_and_outflows_are_limited_to_stock_held():
    mixes = {"taxable": Mix(D(1)), "roth": Mix(D(1))}
    kinds = {"taxable": "taxable", "roth": "roth"}
    start = {"taxable": 1000, "roth": 1000}
    # r-t, 100% target: Roth holds 1,000 stock and pays out 500, so its stock averages 750
    e = stock_earnings(alloc(mixes, D(1)), start, {"taxable": 1000, "roth": 500}, kinds)[0]
    assert (e["roth"], e["taxable"]) == (75, 100)
    # t-r, 10% target: the taxable inflow of stock overshoots the target, leaving Roth no stock to pay out
    # from: its flow stock is cut from -500 to 0 (without the cut it would earn -25)
    e = stock_earnings(alloc(mixes, D("0.1"), "t-r"), start, {"taxable": 2000, "roth": 500}, kinds)[0]
    assert e["roth"] == 0


def test_p5_ira1_is_an_uncapped_residual_in_parity():
    mixes = {"taxable": Mix(D(0), D(1)), "ira": Mix(D(0), D(1))}
    kinds = {"taxable": "taxable", "ira": "ira"}
    start, end = {"taxable": 1000, "ira": 1000}, {"taxable": 2000, "ira": 1000}  # 1,000 of bond inflow
    a = alloc(mixes, D(1), returns=ClassReturns(D("0.10"), D("0.04"), D(0), D(0)))
    # parity: target = (2,000 + 1,000) = 3,000; IRA 1 holds 2,000 stock on a 1,000 balance: bonds -1,000
    assert stock_earnings(a, start, end, kinds, parity=True)[0]["ira"] == D("160.00")  # 10% x 2,000 - 4% x 1,000
    assert stock_earnings(a, start, end, kinds)[0]["ira"] == D("100.00")  # law: capped at its balance


def test_p6_total_counts_only_taxable_flows_in_parity():
    mixes = {n: Mix(D(0), D(1)) for n in ("taxable", "roth")}
    kinds = {"taxable": "taxable", "roth": "roth"}
    start, end = {"taxable": 1000, "roth": 1000}, {"taxable": 1000, "roth": 2000}  # Roth gains 1,000
    a = alloc(mixes, D("0.5"))
    law = stock_earnings(a, start, end, kinds)[0]  # target 50% x 3,000 = 1,500: Roth 1,000, taxable 500
    par = stock_earnings(a, start, end, kinds, parity=True)[0]  # target 50% x 2,000 = 1,000: all in Roth
    assert (law["roth"], law["taxable"]) == (100, 50)
    assert (par["roth"], par["taxable"]) == (100, 0)


def test_p6_r_t_caps_taxable_flow_stock_at_the_target_left_in_parity():
    mixes = {"roth": Mix(D(1)), "taxable": Mix(D(1))}
    kinds = {"roth": "roth", "taxable": "taxable"}
    start, end = {"roth": 1000, "taxable": 0}, {"roth": 1000, "taxable": 1000}  # taxable gets 1,000 of stock
    a = alloc(mixes, D("0.5"))  # target 50% x (1,000 + 1,000) = 1,000, all used by the Roth
    assert stock_earnings(a, start, end, kinds, parity=True)[0]["taxable"] == 0  # flow stock capped to 0
    assert stock_earnings(a, start, end, kinds)[0]["taxable"] == D("50.00")  # law: no cap, the flow stock is 1,000 (average 500)


def test_p7_inherited_ira_2_flows_use_ira_1_share_in_parity():
    kinds = {"taxable": "taxable", "ira": "ira", "i1": "inherited", "i2": "inherited"}
    mixes = {"taxable": Mix(D(0), D(1)), "ira": Mix(D("0.8"), D("0.2")), "i1": Mix(D("0.2"), D("0.8")), "i2": Mix(D("0.2"), D("0.8"))}
    start = {n: 1000 for n in kinds}
    end = {**start, "i2": 900}  # inherited IRA 2 pays out 100
    a = alloc(mixes, D("0.5"))
    assert stock_earnings(a, start, end, kinds)[0]["i2"] == D("19.00")  # 10% x (200 - 20 / 2)
    assert stock_earnings(a, start, end, kinds, parity=True)[0]["i2"] == D("16.00")  # outflow split 80/20 (IRA 1's share)


def test_p8_rebalancing_all_non_stock_earns_bond_return_in_parity():
    p = project(dataclasses.replace(GOLDEN, parity=True))
    # year 1 taxable: stock average 38,000 x 8% + non-stock 57,000 x 4% = 5,320 (law: 4,750 with the mix's 3% / 1% slices)
    assert p.rows[0].earnings["taxable"] == D("5320.00")
    assert project(GOLDEN).rows[0].earnings["taxable"] == D("4750.00")
    # tax-exempt earnings come from the input mix, apart from rebalancing: 3% x (2 x 100,000 x 30% - 10,000 x 30%) / 2
    assert p.rows[0].tax_exempt == D("855.00")


def test_p9_tax_exempt_flows_keep_the_first_mix_after_the_change_age():
    a = Allocation(
        method="c",
        returns=ClassReturns(D(0), D(0), D("0.03"), D(0)),
        mixes={"taxable": Mix(D(0), D(0), D("0.3"))},
        change_age=60,
        mixes_after={"taxable": Mix(D(0), D(0), D("0.1"))},
    )
    # start 1,000 (second mix, 10%), +500 flow: law 10% on both; parity 10% on start, 30% on the flow
    assert a.tax_exempt(60, D(1000), D(1500), D(0), False, R) == D("3.75")  # 3% x (200 + 50) / 2
    assert a.tax_exempt(60, D(1000), D(1500), D(0), True, R) == D("5.25")  # 3% x (200 + 150) / 2


def test_rebalancing_with_automatic_withdrawals_converges():
    p = project(dataclasses.replace(GOLDEN, auto_withdrawals=True, taxable_minimum=D(100000)))
    assert p.warnings == []
    assert p.rows[0].automatic > 0 and p.rows[0].iterations > 1
    assert abs(p.rows[0].end["taxable"] - 100000) <= 1


def test_drained_account_ends_at_zero_under_rebalancing():
    p = project(dataclasses.replace(GOLDEN, auto_withdrawals=True, taxable_minimum=D(1000000), withdrawal_order=("ira", "roth")))
    assert p.rows[0].end["ira"] == 0 and p.rows[0].end["roth"] == 0


@pytest.mark.parametrize(
    "kw",
    [
        dict(method="a", mode="r-t", target=D("0.5")),  # V42: method a with rebalancing
        dict(method="a", change_age=70),  # glide path is method c only
        dict(method="c"),  # method c needs class returns and mixes
        dict(mode="t-r"),  # unknown to method a
        dict(undistributed_share=D("1.1")),
    ],
)
def test_invalid_allocations_rejected(kw):
    with pytest.raises(ValueError):
        Allocation(**kw)


def test_validation_at_the_scenario_boundary():
    mixes = {"taxable": Mix(D(1)), "ira": Mix(D(1))}
    good = Allocation(method="c", returns=TEN, mixes=mixes)
    with pytest.raises(ValueError):
        dataclasses.replace(GOLDEN, allocation=good)  # no mix for "roth"
    with pytest.raises(ValueError):
        alloc({**mixes, "ira": Mix(D("0.5"), D("0.2"), D("0.3"))}, None, "o")  # tax-exempt only in taxable
    with pytest.raises(ValueError):
        alloc(mixes, None)  # t-r / r-t need a target
    with pytest.raises(ValueError):
        alloc(mixes, D("0.5"), change_age=70)  # glide path needs second mixes
    with pytest.raises(ValueError):
        Mix(D("0.7"), D("0.4"))
