"""Milestone 3 slice interactions: one test per place two slices meet (synthetic households only)."""

import dataclasses
from decimal import Decimal as D

import pytest
from test_golden_household import EXPECTED as HH
from test_golden_household import S as COUPLE

from flywheel.engine import (
    Account,
    Allocation,
    ClassReturns,
    IncomeStream,
    Inherited,
    MedicareConfig,
    Mix,
    Person,
    Scenario,
    Spia,
    SSBenefit,
    StateRules,
    Withdrawal,
    project,
)
from flywheel.engine.conversions import Contribution, Conversions, Qcd, Schedule


def test_state_taxes_couple_ss_and_pensions():
    """State x household (SPEC 8.2): taxable SS and each pension stream get their inclusion fraction;
    deduction and exemption count 2 while married, 1 after. Federal tax is the household golden's."""
    st = StateRules(
        "Statia", flat_rate=D("0.05"), standard_deduction=D(1000), exemption=D(500), include=(("ss", D(0)), ("pension1", D("0.5")))
    )
    p = project(dataclasses.replace(COUPLE, states=(st,)))
    for r in p.rows:
        h, t = r.household, r.tax
        count = 2 if h.mfj else 1
        assert h.by_stream["pension1"] == h.pension and h.by_stream["other1"] == h.other
        assert t.state.agi == t.agi - h.ss_taxable - h.pension / 2, r.year
        assert (t.state.deduction, t.state.exemption) == (1000 * count, 500 * count), r.year
        assert t.state.tax == (D("0.05") * (t.state.agi - 1500 * count)).quantize(D("0.01")), r.year
        assert t.total - t.state.tax == D(HH[r.year][12]), r.year  # federal unchanged


def test_conversions_from_person_2_across_a_death_and_joint_life():
    """Couples x conversions: a calculated conversion from person 2's IRA runs on person 2's age and keeps
    that timeline after the death (like scheduled withdrawals, SPEC 3); the survivor's RMD applies to it.
    Joint Life on person 1's IRA stops once the spouse beneficiary has died (7.3)."""
    s = Scenario(
        start_year=2026,
        years=3,
        round_to=D("0.01"),
        people=(Person(1950), Person(1962, death_age=65)),
        accounts=(
            Account("ira1", "ira", D(100000), D(0), owner=0, spouse_birth_year=1962),
            Account("ira2", "ira", D(50000), D(0), owner=1),
            Account("roth2", "roth", D(0), D(0), owner=1),
        ),
        taxable_balance=D(100000),
        taxable_return=D(0),
        qualified_share=D(0),
        conversions=Conversions("ira2", "roth2", schedule=Schedule(D(10000), start_age=64)),
    )
    p = project(s)
    rows = {r.year: r for r in p.rows}
    # ira1: Joint Life (76, 64) 25.2 and (77, 65) 24.3 while person 2 lives; 2028 Uniform 78 = 22.0
    assert [rows[y].end["ira1"] for y in rows] == [D("96031.75"), D("92079.83"), D("87894.38")]
    # ira2: no RMD for person 2 (start age 75); 2028 survivor age 78: 30,000 / 22.0 = 1,363.64
    assert [rows[y].conversion for y in rows] == [D(10000)] * 3
    assert [rows[y].rmd for y in rows] == [D("3968.25"), D("3951.92"), D("4185.45") + D("1363.64")]
    assert [rows[y].end["roth2"] for y in rows] == [D(10000), D(20000), D(30000)]
    assert rows[2026].tax.agi == D("13968.25")  # RMD + conversion, joint return
    assert (rows[2027].household.mfj, rows[2028].household.mfj) == (True, False)


def test_state_ira_stream_is_distributions_and_conversions_net_of_qcds():
    """State x conversions (SPEC 8.2): the "ira" inclusion fraction applies to IRA distributions and
    conversions net of QCDs; the deduction for an IRA contribution stays in state AGI."""
    s = Scenario(
        start_year=2026,
        years=1,
        round_to=D("0.01"),
        people=(Person(1953),),
        accounts=(Account("ira", "ira", D(265000), D(0), contribution=Contribution(D(2000))), Account("conv", "roth", D(0), D(0))),
        taxable_balance=D(50000),
        taxable_return=D(0),
        qualified_share=D(0),
        conversions=Conversions("ira", "conv", entered=((2026, D(20000)),)),
        qcds=(Qcd("ira", 70, D(4000), 5),),
        states=(StateRules("Statia", flat_rate=D("0.05"), include=(("ira", D(0)),)),),
    )
    r = project(s).rows[0]
    assert (r.rmd, r.qcd, r.conversion, r.contributions) == (D(10000), D(4000), D(20000), D(2000))  # 265,000 / 26.5
    # the 2,000 contribution at 73 makes 2,000 of the QCD taxable (408(d)(8)(A)); it is IRA income for the state too
    assert r.qcd_taxable == 2000 and r.tax.agi == 10000 - 4000 + 2000 + 20000 - 2000
    assert r.tax.state.agi == -2000 and r.tax.state.tax == 0


def test_inherited_ira_keeps_its_schedule_after_the_beneficiarys_death():
    """Survivor x inherited (SPEC 3, 7.4, 7.5): person 2's 10-year inherited IRA keeps its schedule after
    person 2 dies, while person 2's own IRA moves to the survivor's RMD. A QCD from the inherited IRA
    counts toward its RMD."""
    s = Scenario(
        start_year=2026,
        years=3,
        round_to=D("0.01"),
        people=(Person(1950), Person(1955, death_age=72)),
        accounts=(
            Account("ira2", "ira", D(60000), D(0), owner=1),
            Account("inh2", "ira", D(100000), D(0), owner=1, inherited=Inherited(2024)),
        ),
        taxable_balance=D(100000),
        taxable_return=D(0),
        qualified_share=D(0),
        qcds=(Qcd("inh2", 71, D(5000), 1),),
    )
    rows = {r.year: r for r in project(s).rows}
    # entry k = year - 2024 of 1/10..1/1 on each year's start balance: 1/9, 1/8, 1/7 -> 11,111.11 a year
    assert [rows[y].inherited_rmd for y in rows] == [D("11111.11")] * 3
    assert [rows[y].end["inh2"] for y in rows] == [D("88888.89"), D("77777.78"), D("66666.67")]
    # ira2: person 2 (start age 73) is 71 and 72; in 2028 the survivor, 78: 60,000 / 22.0
    assert [rows[y].rmd - rows[y].inherited_rmd for y in rows] == [D(0), D(0), D("2727.27")]
    assert rows[2026].qcd == 5000 and rows[2026].tax.agi == D("6111.11")


def test_couple_irmaa_joint_thresholds_then_survivor_lookback():
    """Couples x IRMAA (SPEC 6.1): joint thresholds and two enrolled while married; after person 2 dies in
    2027 the survivor's 2028-2029 tiers follow the 2026-2027 returns (MAGI 0: no surcharge)."""
    s = Scenario(
        start_year=2026,
        years=5,
        round_to=D("0.01"),
        people=(Person(1960), Person(1960, death_age=67)),
        accounts=(),
        taxable_balance=D(500000),
        taxable_return=D(0),
        qualified_share=D(0),
        medicare=MedicareConfig(prior_magi=(D(230000), D(230000))),
    )
    rows = project(s).rows
    m = [(r.medicare.tier, r.medicare.enrolled, r.medicare.irmaa) for r in rows]
    # 230,000 is tier 1 on the joint table (218,000 / 224,000), tier 4 on the single one
    # 81.20 x 2 x 12; 83.70 x 2 x 12; from 2028 the lookback is the 2026-2027 returns, whose MAGI is 0: tier 0
    # (the old rule held the death-year tier 1 for 2028-2029)
    assert m == [(1, 2, D("1948.80")), (1, 2, D("2008.80")), (0, 1, D(0)), (0, 1, D(0)), (0, 1, D(0))]
    assert [r.living_expenses for r in rows] == [x[2] for x in m]


def test_aca_household_size_follows_filing_status_and_deaths():
    """Household x ACA (SPEC 6.2): ACA MAGI = AGI + non-taxable SS; size 2 while married, then 1; the dead
    are not flagged. 2027: 70,000 is under 4 x 21,640 but over 4 x 15,960."""
    s = Scenario(
        start_year=2026,
        years=2,
        round_to=D("0.01"),
        people=(Person(1963), Person(1963, death_age=63)),
        accounts=(),
        taxable_balance=D(100000),
        taxable_return=D(0),
        qualified_share=D(0),
        ss=(SSBenefit(owner=0, current=D(20000)),),
        incomes=(IncomeStream("pension", D(50000)),),
        medicare=MedicareConfig(),
    )
    r26, r27 = project(s).rows
    assert (r26.tax.agi, r27.tax.agi) == (D(67000), D(67000))  # taxable SS 17,000 (85% cap) both years
    assert r26.aca_eligible == (True, True) and r27.aca_eligible == (False, False)
    # SS only: AGI 0 (provisional 10,000 is under both base amounts), ACA MAGI = the 20,000 non-taxable SS:
    # under 21,150 for two in 2026; over 15,960 for one in 2027, when only the living survivor is flagged.
    r26, r27 = project(dataclasses.replace(s, incomes=())).rows
    assert (r26.tax.agi, r27.tax.agi) == (0, 0)
    assert r26.aca_eligible == (False, False) and r27.aca_eligible == (True, False)


def test_tax_exempt_earnings_reach_provisional_income_magi_and_state():
    """Allocation x taxable earnings split (SPEC 4.4, 6.1, 8 step 2, 8.2): taxable earns 10% on 100,000,
    half tax-exempt. Provisional income 20,000 + 5,000 + 5,000 = 30,000 -> taxable SS 2,500 (0 without
    the tax-exempt half); Medicare MAGI and state AGI add the 5,000 back."""
    s = Scenario(
        start_year=2026,
        years=1,
        round_to=D("0.01"),
        people=(Person(1956),),
        accounts=(),
        taxable_balance=D(100000),
        taxable_return=D("0.10"),
        qualified_share=D(0),
        living_expenses=D(40000),
        ss=(SSBenefit(owner=0, current=D(40000)),),
        allocation=Allocation(tax_exempt_share=D("0.5")),
        medicare=MedicareConfig(),
        states=(StateRules("Statia", flat_rate=D("0.05"), flat_base="agi", include=(("exempt_interest", D(1)),)),),
    )
    r = project(s).rows[0]
    assert (r.earnings["taxable"], r.tax_exempt, r.interest) == (D(10000), D(5000), D(5000))
    assert r.household.ss_taxable == D(2500) and r.tax.agi == D(7500)
    assert r.medicare.magi == D(12500) and r.tax.state.agi == D(12500) and r.tax.state.tax == D(625)


def _classes(**kw):
    return Allocation(method="c", returns=ClassReturns(D("0.10"), D("0.04"), D(0), D(0)), **kw)


def test_rebalancing_puts_the_conversion_account_after_the_roths():
    """Allocation x conversions (SPEC 4.3 r-t: Roth 1, Roth 2, conversion account, ...): listed first, the
    conversion account still places stock after roth1. Target 50% of 200,000 = 100,000: roth1 takes its
    100,000 desired stock, the conversion account none, so it earns the bond return."""
    s = Scenario(
        start_year=2026,
        years=1,
        round_to=D("0.01"),
        people=(Person(1960),),
        accounts=(Account("conv", "roth", D(100000), D(0)), Account("roth1", "roth", D(100000), D(0)), Account("ira1", "ira", D(0), D(0))),
        taxable_balance=D(0),
        taxable_return=D(0),
        qualified_share=D(0),
        conversions=Conversions("ira1", "conv"),
        allocation=_classes(mode="r-t", target=D("0.5"), mixes={n: Mix(D(1)) for n in ("taxable", "conv", "roth1", "ira1")}),
    )
    e = project(s).rows[0].earnings
    assert (e["roth1"], e["conv"]) == (D(10000), D(4000))


def test_inherited_ira_arriving_under_rebalancing_earns_nothing_in_arrival_year():
    """Allocation x inherited (SPEC 7.4): an IRA arriving at the end of 2027 earns nothing that year in
    r-t and t-r, with or without parity (RPM Details discards the rebalancing figure). 50/50 mixes and a 50%
    target place ira1 at its desired stock, so it earns 7% of 107,000."""
    mixes = {n: Mix(D("0.5"), D("0.5")) for n in ("taxable", "ira1", "inh")}
    s = Scenario(
        start_year=2026,
        years=2,
        round_to=D("0.01"),
        people=(Person(1960),),
        accounts=(Account("ira1", "ira", D(100000), D(0)), Account("inh", "ira", D(50000), D(0), inherited=Inherited(2027))),
        taxable_balance=D(0),
        taxable_return=D(0),
        qualified_share=D(0),
        allocation=_classes(mode="r-t", target=D("0.5"), mixes=mixes),
    )
    for mode in ("r-t", "t-r"):
        for parity in (False, True):
            al = dataclasses.replace(s.allocation, mode=mode)
            r = project(dataclasses.replace(s, parity=parity, allocation=al)).rows[1]
            assert (r.earnings["ira1"], r.earnings["inh"], r.end["inh"]) == (D(7490), D(0), D(50000)), (mode, parity)


def test_scenario_rejects_floats_ints_and_bools_where_decimals_or_ints_belong():
    """Refuter finding 3: types are checked at the Scenario boundary, nested inputs included."""
    import pytest

    base = dict(
        start_year=2026, years=1, people=(Person(1960),), accounts=(), taxable_balance=D(0), taxable_return=D(0), qualified_share=D(0)
    )
    Scenario(**base)
    bad = [
        {"accounts": (Account("inh", "ira", D(1000), D(0), inherited=Inherited(2020, schedule=(0.1,) * 10)),)},
        {"taxable_return": 0.05},
        {"taxable_balance": 100},  # int is not Decimal
        {"living_expenses": True},
        {"people": (Person(1960.0),)},
        {"people": (Person(1960, death_age=True),)},
        {"steps": ((70, 0.1),)},
        {"medicare": MedicareConfig(prior_magi=(0, D(0)))},
        {"allocation": Allocation(method="c", returns=ClassReturns(0.07, D(0), D(0), D(0)), mixes={"taxable": Mix(D(1))})},
    ]
    for kw in bad:
        with pytest.raises(ValueError, match="invalid type"):
            Scenario(**{**base, **kw})


def test_federal_itemized_larger_of_and_state_itemized_mode():
    """Refuter finding 2 (SPEC 8 step 3, 3.2, 8.2): itemized 30,010 in 2026, then x 1.10 to the nearest $50
    (33,011 -> 33,000) through its end year 2027. Federal takes the larger of itemized and standard + 65+
    addition, then adds the senior deduction, phased out by 6% of (100,000 - 75,000) = 1,500 -> 4,500.
    The state's "itemized" mode takes the federal itemized amount (0 once it has ended)."""
    s = Scenario(
        start_year=2026,
        years=3,
        round_to=D("0.01"),
        people=(Person(1960),),
        accounts=(),
        taxable_balance=D(100000),
        taxable_return=D(0),
        qualified_share=D(0),
        incomes=(IncomeStream("other", D(100000)),),
        itemized=D(30010),
        itemized_change=D("0.10"),
        itemized_end_year=2027,
        states=(StateRules("Statia", flat_rate=D("0.05"), deduction="itemized"),),
    )
    rows = project(s).rows
    # 2028: standard 16,600 + 2,100 (2027 figures, unindexed) = 18,700, plus 4,500
    assert [r.tax.deduction for r in rows] == [D(30010) + 4500, D(33000) + 4500, D(18700) + 4500]
    assert [r.tax.state.deduction for r in rows] == [D(30010), D(33000), D(0)]
    assert [r.tax.state.tax for r in rows] == [D("3499.50"), D(3350), D(5000)]


def test_qcd_offset_is_cumulative_and_takes_a_pre_plan_amount():
    """Refuter finding 1: offset 3,000 from before the plan + 2,000 contributed at 73 = 5,000. QCDs of
    4,000 use 4,000 of it in 2026 and the last 1,000 in 2027."""
    s = Scenario(
        start_year=2026,
        years=2,
        round_to=D("0.01"),
        people=(Person(1953, qcd_offset=D(3000)),),
        accounts=(Account("ira", "ira", D(100000), D(0), contribution=Contribution(D(2000), end_age=73)),),
        taxable_balance=D(50000),
        taxable_return=D(0),
        qualified_share=D(0),
        qcds=(Qcd("ira", 73, D(4000), 2),),
    )
    assert [r.qcd_taxable for r in project(s).rows] == [D(4000), D(1000)]


def test_survivor_age_for_qcds_and_contributions_stop_at_death():
    """Decision a (SPEC 7.1, 7.5): person 1 dies in 2026. Their Roth contribution stops after 2026. The QCD
    stream on the IRA person 2 takes over runs on person 2's age: 69 and 70 are below 70 1/2 (warned, no
    QCD); at 71 (2029) it pays."""
    s = Scenario(
        start_year=2026,
        years=4,
        round_to=D("0.01"),
        people=(Person(1950, death_age=76), Person(1958)),
        accounts=(
            Account("ira1", "ira", D(100000), D(0), owner=0),
            Account("roth1", "roth", D(0), D(0), owner=0, contribution=Contribution(D(1000))),
        ),
        taxable_balance=D(100000),
        taxable_return=D(0),
        qualified_share=D(0),
        qcds=(Qcd("ira1", 69, D(5000), 3),),
    )
    p = project(s)
    assert [r.contributions for r in p.rows] == [D(1000), 0, 0, 0]
    assert [r.qcd for r in p.rows] == [0, 0, 0, D(5000)]
    assert sum("before the eligible age" in w for w in p.warnings) == 2


def test_spia_on_person_2_stops_or_drops_to_the_survivor_share_at_death():
    """Decision b (SPEC 5.3): a SPIA on person 2 (ages are person 2's) pays 6,000 then +2%; person 2 dies in
    2027. Single life: nothing from 2028. Joint with 50%: half of the full 2028 payment 6,242.40."""
    spia = Spia(D(50000), "taxable", 64, 64, D(6000), cola=D("0.02"), annuitant=1)
    s = Scenario(
        start_year=2026,
        years=3,
        round_to=D("0.01"),
        people=(Person(1960), Person(1962, death_age=65)),
        accounts=(),
        taxable_balance=D(100000),
        taxable_return=D(0),
        qualified_share=D(0),
        spia=spia,
    )
    for share, last in ((D(0), D(0)), (D("0.5"), D("3121.20"))):
        rows = project(dataclasses.replace(s, spia=dataclasses.replace(spia, survivor=share))).rows
        assert [r.spia.purchase for r in rows] == [D(50000), 0, 0]
        assert [r.spia.payment for r in rows] == [D(6000), D(6120), last], share


def test_default_automatic_withdrawal_order_ignores_list_order():
    """Decision d (SPEC 7.7): person 1 IRA, person 2 IRA, inherited IRA, person 1 Roth, person 2 Roth,
    conversion account, whatever the list order. A 3,500 shortfall drains the first three 1,000 balances
    and takes 500 from person 1's Roth (no tax: the 3,000 of IRA income is under the joint deduction)."""
    k = D(1000)
    s = Scenario(
        start_year=2026,
        years=1,
        round_to=D("0.01"),
        people=(Person(1960), Person(1962)),
        accounts=(
            Account("conv", "roth", k, D(0), owner=0),
            Account("roth2", "roth", k, D(0), owner=1),
            Account("inh", "ira", k, D(0), inherited=Inherited(2020, "stretch", first_rmd_age=99)),
            Account("roth1", "roth", k, D(0), owner=0),
            Account("ira2", "ira", k, D(0), owner=1),
            Account("ira1", "ira", k, D(0), owner=0),
        ),
        taxable_balance=D(0),
        taxable_return=D(0),
        qualified_share=D(0),
        living_expenses=D(3500),
        auto_withdrawals=True,
        conversions=Conversions("ira1", "conv"),
    )
    r = project(s).rows[0]
    assert r.automatic == 3500 and r.tax.total == 0
    assert r.end == {"taxable": 0, "conv": k, "roth2": k, "inh": 0, "roth1": D(500), "ira2": 0, "ira1": 0}


def test_senior_deduction_phase_out_uses_magi_with_excluded_foreign_income():
    """Decision e (SPEC 8 step 3): MAGI = AGI 70,000 + excluded foreign income 10,000 = 80,000, so the 6,000
    senior deduction loses 6% x 5,000 = 300. Without the foreign income it is the full 6,000."""
    s = Scenario(
        start_year=2026,
        years=1,
        round_to=D("0.01"),
        people=(Person(1960),),
        accounts=(),
        taxable_balance=D(0),
        taxable_return=D(0),
        qualified_share=D(0),
        incomes=(IncomeStream("other", D(70000)),),
        medicare=MedicareConfig(excluded_foreign_income=((2026, D(10000)),)),
    )
    assert project(s).rows[0].tax.deduction == 16100 + 2050 + 5700
    assert project(dataclasses.replace(s, medicare=MedicareConfig())).rows[0].tax.deduction == 16100 + 2050 + 6000


def test_survivor_without_own_social_security_gets_the_deceaseds():
    """Review 1 #1 (SPEC 5.1): person 2 has no benefit entry; after person 1 dies in 2026 they get person 1's."""
    s = Scenario(
        start_year=2026,
        years=3,
        round_to=D("0.01"),
        people=(Person(1955, death_age=71), Person(1955)),
        accounts=(),
        taxable_balance=D(100000),
        taxable_return=D(0),
        qualified_share=D(0),
        ss=(SSBenefit(owner=0, current=D(30000)),),
    )
    assert [r.household.ss for r in project(s).rows] == [(D(30000), 0), (0, D(30000)), (0, D(30000))]


def test_spousal_excess_unreduced_when_it_begins_at_fra():
    """Review 1 #2 (20 CFR 404.410(b)): both born 1964 (FRA 67). Person 2 claims own at 62: 10,000 x 0.70 = 7,000.
    Person 1 claims at 67 in 2031; the spousal excess 40,000 / 2 - 10,000 = 10,000 begins then, at person 2's
    FRA, so it is not reduced: 17,000."""
    s = Scenario(
        start_year=2026,
        years=6,
        round_to=D("0.01"),
        people=(Person(1964), Person(1964)),
        accounts=(),
        taxable_balance=D(100000),
        taxable_return=D(0),
        qualified_share=D(0),
        ss_spousal=True,
        ss=(SSBenefit(owner=0, pia=D(40000), claim_age=67), SSBenefit(owner=1, pia=D(10000), claim_age=62)),
    )
    rows = project(s).rows
    assert rows[0].household.ss == (0, D(7000)) and rows[5].household.ss == (D(40000), D(17000))


def test_entered_conversion_rounds_to_round_to():
    """Review 1 #3 (SPEC 3.2): an entered 12,345.67 converts as 12,300 at Round_To $100."""
    s = Scenario(
        start_year=2026,
        years=1,
        people=(Person(1960),),
        accounts=(Account("ira", "ira", D(100000), D(0)), Account("conv", "roth", D(0), D(0))),
        taxable_balance=D(100000),
        taxable_return=D(0),
        qualified_share=D(0),
        conversions=Conversions("ira", "conv", entered=((2026, D("12345.67")),)),
    )
    r = project(s).rows[0]
    assert (r.conversion, r.end["ira"], r.end["conv"]) == (D(12300), D(87700), D(12300))


def test_niit_subtracts_state_tax_allocated_to_nii_when_itemizing():
    """Review 1 #4 (SPEC 8 step 5; IRC 164(b)(7)). Interest 300,000 (10% on 3,000,000; other income pays the
    living costs) + other income 300,000 = AGI 600,000. State 5% of AGI = 30,000. SALT cap 2026: 40,400 -
    30% x (600,000 - 505,000) = 11,900. Allocated: 11,900 x 300,000 / 600,000 = 5,950. NIIT 3.8% x 294,050 =
    11,173.90; without itemizing it is 3.8% x 300,000 = 11,400."""
    s = Scenario(
        start_year=2026,
        years=1,
        round_to=D("0.01"),
        people=(Person(1960),),
        accounts=(),
        taxable_balance=D(3000000),
        taxable_return=D("0.10"),
        qualified_share=D(0),
        living_expenses=D(300000),
        incomes=(IncomeStream("other", D(300000)),),
        itemized=D(50000),
        states=(StateRules("Statia", flat_rate=D("0.05"), flat_base="agi"),),
    )
    r = project(s).rows[0]
    assert (r.interest, r.tax.agi, r.tax.state.tax) == (D(300000), D(600000), D(30000))
    assert r.tax.niit == D("11173.90")
    assert project(dataclasses.replace(s, itemized=D(0))).rows[0].tax.niit == D(11400)
    # SALT cap and threshold after the data years: 101% a year through 2029, then the 10,000 floor
    from flywheel.engine import year_data

    sc = lambda y: year_data(y)["federal"]["salt_cap"]
    assert (sc(2028)["cap"], sc(2028)["threshold"]) == (D("41212.04"), D("515150.50"))
    assert sc(2030)["cap"] == 10000


def test_stress_couple_death_everything_on_conserves_balances():
    """Review 1 #5: a couple, person 1 dies in 2028, with conversions, an inherited IRA arriving in 2027, IRMAA,
    a survivor SPIA on person 1, QCDs, contributions, a state, rebalancing and automatic withdrawals. Every year:
    each account's end = start + flows + earnings (taxable: - tax), and all flows net to the external ones."""
    mixes = {n: Mix(D("0.6"), D("0.4")) for n in ("taxable", "ira1", "ira2", "roth1", "conv", "inh")}
    s = Scenario(
        start_year=2026,
        years=6,
        round_to=D("0.01"),
        people=(Person(1955, death_age=73), Person(1958)),
        accounts=(
            Account("ira1", "ira", D(400000), D(0), owner=0),
            Account("ira2", "ira", D(150000), D(0), owner=1, contribution=Contribution(D(3000))),
            Account("roth1", "roth", D(50000), D(0), owner=0, contribution=Contribution(D(1000))),
            Account("conv", "roth", D(10000), D(0), owner=0),
            Account("inh", "ira", D(80000), D(0), owner=1, inherited=Inherited(2027)),
        ),
        taxable_balance=D(60000),
        taxable_return=D(0),
        qualified_share=D("0.3"),
        living_expenses=D(90000),
        inflation=D("0.03"),
        auto_withdrawals=True,
        taxable_minimum=D(20000),
        ss=(SSBenefit(owner=0, current=D(36000), cola=D("0.02")), SSBenefit(owner=1, pia=D(20000), claim_age=68)),
        conversions=Conversions("ira1", "conv", entered=((2026, D(40000)), (2027, D(40000)), (2029, D(30000)))),
        qcds=(Qcd("ira1", 71, D(5000), 6),),
        spia=Spia(D(30000), "taxable", 71, 71, D(3000), cola=D("0.01"), annuitant=0, survivor=D("0.5")),
        medicare=MedicareConfig(prior_magi=(D(250000), D(240000)), part_d=True),
        states=(StateRules("Statia", flat_rate=D("0.04")),),
        allocation=Allocation(
            method="c", mode="r-t", returns=ClassReturns(D("0.07"), D("0.04"), D(0), D("0.02")), mixes=mixes, target=D("0.6")
        ),
    )
    p = project(s)
    assert [r.household.mfj for r in p.rows] == [True, True, True, False, False, False]
    assert any(r.automatic > 0 for r in p.rows) and any(r.spia.payment and not r.household.alive[0] for r in p.rows)
    for r in p.rows:
        for n in r.end:
            assert r.end[n] == r.start[n] + r.flows[n] + r.earnings[n] - (r.tax.total if n == "taxable" else 0), (r.year, n)
        h, sp, m = r.household, r.spia, r.medicare
        arrive = D(80000) if r.year == 2027 else D(0)
        external = (
            sum(h.ss)
            + h.pension
            + h.other
            + h.earned
            + sp.payment
            - sp.purchase
            + arrive
            - r.living_expenses
            - r.temporary_expenses
            - m.premiums
            - r.qcd
        )
        assert sum(r.flows.values()) == external, r.year
        assert sum(r.end.values()) == sum(r.start.values()) + external + sum(r.earnings.values()) - r.tax.total, r.year


def test_p12_inherited_ira_held_from_year_one_is_counted_twice_under_rebalancing():
    """P12: with parity, an inherited IRA held from plan year 1 counts as start balance and again as an inflow
    in the rebalancing, in both orders: its earnings double and the stock target's total is too large by its
    balance, which shifts the residual account (IRA 1). Stocks earn 10%, bonds 4%; the inherited IRA (50,000,
    no RMD) is all stock, IRA 1 (100,000) 50/50, target 50%."""
    mixes = {"taxable": Mix(D("0.5"), D("0.5")), "ira1": Mix(D("0.5"), D("0.5")), "inh": Mix(D(1))}
    for mode in ("r-t", "t-r"):
        s = Scenario(
            start_year=2026,
            years=1,
            round_to=D("0.01"),
            people=(Person(1960),),
            accounts=(
                Account("ira1", "ira", D(100000), D(0)),
                Account("inh", "ira", D(50000), D(0), inherited=Inherited(2020, schedule=(D(0),) * 10)),
            ),
            taxable_balance=D(0),
            taxable_return=D(0),
            qualified_share=D(0),
            allocation=_classes(mode=mode, target=D("0.5"), mixes=mixes),
        )
        off = project(s).rows[0].earnings
        on = project(dataclasses.replace(s, parity=True)).rows[0].earnings
        # off: target 75,000; inh 50,000 stock = 5,000; IRA 1 takes the other 25,000 stock: 2,500 + 4% x 75,000
        assert (off["inh"], off["ira1"]) == (D(5000), D(5500)), mode
        # on: counted as 100,000, target 100,000, all in inh: 10,000; IRA 1 holds no stock: 4% x 100,000
        assert (on["inh"], on["ira1"]) == (D(10000), D(4000)), mode


def test_p14_inherited_ira_arriving_in_plan_is_counted_in_the_stock_target_under_rebalancing():
    """P14: with parity, an inherited IRA arriving at the end of 2027 counts in that year's rebalancing total at its
    arriving amount (no flow), so it takes its stock share of the target, and then earns nothing; without parity
    it stays outside the total. Stocks 10%, bonds 4%; IRA 1 (100,000) 50/50 earns 7,000 in 2026 and starts 2027
    at 107,000; the arriving IRA (50,000) is all stock; target 50%."""
    mixes = {"taxable": Mix(D("0.5"), D("0.5")), "ira1": Mix(D("0.5"), D("0.5")), "inh": Mix(D(1))}
    for mode in ("r-t", "t-r"):
        s = Scenario(
            start_year=2026,
            years=2,
            round_to=D("0.01"),
            people=(Person(1960),),
            accounts=(
                Account("ira1", "ira", D(100000), D(0)),
                Account("inh", "ira", D(50000), D(0), inherited=Inherited(2027, schedule=(D(0),) * 10)),
            ),
            taxable_balance=D(0),
            taxable_return=D(0),
            qualified_share=D(0),
            allocation=_classes(mode=mode, target=D("0.5"), mixes=mixes),
        )
        off = project(s).rows[1]
        on = project(dataclasses.replace(s, parity=True)).rows[1]
        assert off.start["ira1"] == on.start["ira1"] == 107000, mode
        # off: target 53,500 all in IRA 1: 5,350 + 4% x 53,500
        assert (off.earnings["inh"], off.earnings["ira1"]) == (0, D(7490)), mode
        # on: total 157,000, target 78,500; inh holds 50,000 stock, IRA 1 the other 28,500: 2,850 + 4% x 78,500
        assert (on.earnings["inh"], on.earnings["ira1"]) == (0, D(5990)), mode
        assert on.end["inh"] == off.end["inh"] == 50000, mode


def test_p15_traditional_ira_contributions_are_not_deducted_under_parity():
    """P15 (V21): with parity, a traditional IRA contribution is not deducted from AGI, so AGI is the other income;
    without it, AGI is 5,000 lower. A Roth contribution never was."""
    s = Scenario(
        start_year=2026,
        years=1,
        round_to=D("0.01"),
        people=(Person(1960),),
        accounts=(
            Account("ira1", "ira", D(100000), D(0), contribution=Contribution(D(5000))),
            Account("roth1", "roth", D(10000), D(0), contribution=Contribution(D(1000))),
        ),
        taxable_balance=D(100000),
        taxable_return=D(0),
        qualified_share=D(0),
        incomes=(IncomeStream("other", D(50000)),),
    )
    assert project(s).rows[0].tax.agi == 45000
    assert project(dataclasses.replace(s, parity=True)).rows[0].tax.agi == 50000


def _p16(**kw):
    base = dict(
        start_year=2026,
        years=3,
        round_to=D("0.01"),
        people=(Person(1960),),
        accounts=(),
        taxable_balance=D(0),
        taxable_return=D("0.1"),
        qualified_share=D(0),
        exclude_taxes=True,
    )
    return Scenario(**{**base, **kw})


@pytest.mark.parametrize("kinds", [("ira", "ira"), ("ira", "roth"), ("roth", "roth")])
def test_p16_automatic_withdrawals_stay_out_of_the_earnings_average_and_the_drain_cap(kinds):
    """P16 (V32), traditional IRAs and Roths alike: account a (10,000 at 10%) and b (50,000) fund a 20,000 shortfall,
    a drawn first. Parity: earnings ignore the draw, so a earns 1,000 on its 10,000 and drains at 11,000 (balance
    plus its earnings), b gives 9,000 and earns 5,000. Without parity the draw is a flow: a drains at
    11,000 / 1.05 = 10,476.19 and b earns 4,523.81."""
    s = _p16(
        years=1,
        living_expenses=D(20000),
        auto_withdrawals=True,
        accounts=(Account("a", kinds[0], D(10000), D("0.1")), Account("b", kinds[1], D(50000), D("0.1"))),
    )
    on = project(dataclasses.replace(s, parity=True)).rows[0]
    off = project(s).rows[0]
    assert (on.earnings["a"], on.earnings["b"], on.end["a"], on.end["b"]) == (1000, 5000, 0, 46000)
    assert on.automatic == off.automatic == 20000
    assert (off.earnings["a"], off.earnings["b"], off.end["a"], off.end["b"]) == (D("476.19"), D("4523.81"), 0, 45000)


def test_p16_inherited_scheduled_withdrawals_and_roth_spia_purchases_stay_out_of_the_average():
    """P16: an inherited IRA (10,000 at 10%, no RMD) earns on its start balance although 4,000 is withdrawn; a Roth
    (100,000) earns on 100,000 although a 20,000 SPIA is bought from it. Without parity both averages shrink."""
    s = _p16(
        years=1,
        accounts=(
            Account("inh", "ira", D(10000), D("0.1"), inherited=Inherited(2020, schedule=(D(0),) * 10), withdrawals=(Withdrawal(D(4000)),)),
            Account("roth1", "roth", D(100000), D("0.1")),
        ),
        spia=Spia(D(20000), "roth1", 66, 66, D(0)),
    )
    on = project(dataclasses.replace(s, parity=True)).rows[0].earnings
    off = project(s).rows[0].earnings
    assert (on["inh"], on["roth1"]) == (1000, 10000)
    assert (off["inh"], off["roth1"]) == (800, 9000)


def test_p16_taxable_zero_earnings_test_looks_at_last_years_start_balance():
    """P16: from year 2 the taxable account earns zero only if last year's start balance was 0 and its end before
    earnings is <= 0. Living expenses 20,000 a year, 10% return. Start 1,000: year 1 earns 0 (end -19,000), year 2
    earns 10% x (-19,000 - 39,000) / 2 = -2,900 (parity) or 0. Start 0: year 2 still earns 0 (last start was 0),
    year 3 earns on the average."""
    for start, earned in ((1000, [0, -2900]), (0, [0, 0])):
        s = _p16(taxable_balance=D(start), living_expenses=D(20000))
        on = [r.earnings["taxable"] for r in project(dataclasses.replace(s, parity=True)).rows]
        assert [r.earnings["taxable"] for r in project(s).rows] == [0, 0, 0]
        assert on[:2] == earned
        assert on[2] != 0
