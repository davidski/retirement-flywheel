import dataclasses
from decimal import Decimal as D

import pytest

from flywheel.engine import Account, Household, IncomeStream, Person, Scenario, SSBenefit, federal_tax, project, taxable_ss, year_data

CENTS = D("0.01")
BASE = Scenario(  # person born 1960: 66 in 2026, FRA 67
    start_year=2026,
    years=8,
    people=(Person(1960),),
    accounts=(),
    taxable_balance=D(0),
    taxable_return=D(0),
    qualified_share=D(0),
    round_to=CENTS,
)
COUPLE = dataclasses.replace(BASE, people=(Person(1960), Person(1960)))


def household(s):
    return Household(s, lambda y: year_data(y, s.federal_index, s.round_to))


def ss_paid(s, person=0):
    return [h[person] for h in household(s).ss.values()]


def with_ss(s, *benefits, **kw):
    return dataclasses.replace(s, ss=benefits, **kw)


# --- Social Security ---------------------------------------------------------------------------


def test_claiming_factors():
    s = dataclasses.replace(BASE, people=(Person(1964),), years=9)  # 62 in 2026, FRA 67
    one = lambda claim: ss_paid(with_ss(s, SSBenefit(pia=D(30000), claim_age=claim)))[claim - 62]
    assert one(62) == D(21000)  # 60 months early: 36 x 5/9% + 24 x 5/12% = 30%
    assert one(67) == D(30000)
    assert one(70) == D(37200)  # 36 months x 2/3% = 24% credits
    # COLA runs from the first plan year: 8 years to age 70
    assert ss_paid(with_ss(s, SSBenefit(pia=D(30000), claim_age=70, cola=D("0.02"))))[8] == D("43585.73")
    # FRA 66 and 2 months (794): claiming at 66 is 2 months early
    assert ss_paid(with_ss(BASE, SSBenefit(pia=D(30000), claim_age=66, fra_months=794)))[0] == D("29666.67")


def test_first_year_months_then_grows_from_full_amount():
    october = dataclasses.replace(BASE, people=(Person(1960, birth_month=10),))  # 66 in October 2026: 3 months paid
    s = with_ss(october, SSBenefit(pia=D(24000), claim_age=66, cola=D("0.05")), years=3)
    # 12 months early at FRA 67: 24,000 x 0.93333 = 22,400; 3 months = 5,600; 2027 grows from the full amount
    assert ss_paid(s) == [D(5600), D(23520), D(24696)]


def test_first_benefit_month_rolls_into_the_next_year_and_sets_the_first_year_share():
    november = dataclasses.replace(BASE, people=(Person(1960, birth_month=11),))
    # 66y 3m in November 1960 is month 11 + 3 = 14: February 2027, 11 months paid. 9 months before FRA 67: 24,000 x (1 - 9 x 5/9%)
    s = with_ss(november, SSBenefit(pia=D(24000), claim_age=66, claim_months=3, cola=D(0)), years=3)
    assert ss_paid(s) == [0, D(20900), D(22800)]


def test_claiming_months_reduce_and_credit_the_benefit_by_the_month():
    s = dataclasses.replace(BASE, people=(Person(1960, birth_month=4),), years=4)
    one = lambda age, months: ss_paid(with_ss(s, SSBenefit(pia=D(30000), claim_age=age, claim_months=months, cola=D(0))))[-1]
    assert one(66, 6) == D(30000) * (1 - 6 * D(5) / 900)  # 6 months before FRA
    assert one(67, 6) == D(30000) * (1 + 6 * D(2) / 300)  # 6 months of delayed credit


def test_benefits_already_started_are_unadjusted():
    s = with_ss(dataclasses.replace(BASE, people=(Person(1960, birth_month=10),)), SSBenefit(current=D(20000), cola=D("0.03")), years=2)
    assert ss_paid(s) == [D(20000), D(20600)]


def test_additional_benefit_has_cola_no_factor_and_an_end_age():
    s = with_ss(BASE, SSBenefit(claim_age=70, extra=D(1000), extra_start=67, extra_end=68, cola=D("0.10")), years=4)
    assert ss_paid(s) == [0, D(1100), D(1210), 0]  # today's dollars grown 1 year to age 67; 2027-2028 only


@pytest.mark.parametrize("parity", [False, True])  # RPM's V52 (never cuts later starters) is not reproduced
def test_across_the_board_cut_reaches_later_starters_and_additional_benefits(parity):
    later, extra = D(18000), D(900)
    # 10% cut from 2028. Person 1 already runs then; person 2 starts in 2029 and has an additional benefit from 2027.
    s = with_ss(
        dataclasses.replace(COUPLE, people=(Person(1960), Person(1962))),
        SSBenefit(0, pia=D(20000), claim_age=67),
        SSBenefit(1, pia=D(20000), claim_age=67, extra=D(1000), extra_start=65, extra_end=68),
        years=5,
        parity=parity,
        ss_cut=(D("0.1"), 2028),
    )
    assert ss_paid(s, 0) == [0, D(20000), D(18000), D(18000), D(18000)]  # cut once, then grows from the reduced base
    b = ss_paid(s, 1)
    assert b[:3] == [0, D(1000), extra]  # the additional benefit is cut too (RPM: never, V52)
    assert b[3] == later + extra  # starts after the cut year: cut at the start (RPM: never, V52)


def test_cut_in_plan_year_one_applies_in_parity_too():  # RPM skips it (V52)
    s = with_ss(BASE, SSBenefit(current=D(10000)), years=2, ss_cut=(D("0.1"), 2026))
    assert ss_paid(s) == ss_paid(dataclasses.replace(s, parity=True)) == [D(9000), D(9000)]


def test_survivor_keeps_larger_and_smaller_stops():
    s = with_ss(
        dataclasses.replace(COUPLE, people=(Person(1960, death_age=70), Person(1960))),
        SSBenefit(0, pia=D(30000), claim_age=67),
        SSBenefit(1, pia=D(10000), claim_age=67),
        years=7,
    )
    assert ss_paid(s, 0) == [0, 30000, 30000, 30000, 30000, 0, 0]  # paid through the death year (2030)
    assert ss_paid(s, 1) == [0, 10000, 10000, 10000, 10000, 30000, 30000]  # survivor takes the larger, no reduction
    s = dataclasses.replace(s, people=(Person(1960), Person(1960, death_age=70)))
    assert ss_paid(s, 0)[5:] == [30000, 30000] and ss_paid(s, 1)[5:] == [0, 0]


def test_deceased_before_claiming_earns_no_credits_after_death():
    s = with_ss(
        dataclasses.replace(COUPLE, people=(Person(1960, death_age=68), Person(1960))),
        SSBenefit(0, pia=D(30000), claim_age=70),
        SSBenefit(1, pia=D(10000), claim_age=67),
        years=6,
    )
    # person 1 dies in 2028 at 68, before claiming at 70: credits to 68 only (12 months x 2/3% = 8%)
    assert ss_paid(s, 0) == [0] * 6
    assert ss_paid(s, 1) == [0, 10000, 10000, 32400, 32400, 32400]
    # a claim at 68y 1m in December starts in January 2029, after the death: the same credits, none for the months past 68
    s = dataclasses.replace(
        s,
        people=(Person(1960, death_age=68, birth_month=12), Person(1960)),
        ss=(SSBenefit(0, pia=D(30000), claim_age=68, claim_months=1), s.ss[1]),
    )
    assert ss_paid(s, 0) == [0] * 6 and ss_paid(s, 1) == [0, 10000, 10000, 32400, 32400, 32400]


def test_spousal_top_up_is_own_plus_excess_from_later_claim():
    s = with_ss(
        dataclasses.replace(COUPLE, people=(Person(1960), Person(1964))),
        SSBenefit(0, pia=D(30000), claim_age=67),
        SSBenefit(1, pia=D(10000), claim_age=62),
        years=3,
        ss_spousal=True,
    )
    # person 2 claims at 62 (FRA 67): own 10,000 x 0.70 = 7,000 from 2026; the excess 5,000 starts with the later
    # claim (2027), reduced for person 2's age then, 63 (20 CFR 404.410(b)): 1 - 36 x 25/36% - 12 x 5/12% = 0.70 -> 3,500
    assert ss_paid(s, 1) == [7000, 10500, 10500]
    assert ss_paid(dataclasses.replace(s, ss_spousal=False), 1) == [7000] * 3
    # claiming late earns credits on the own benefit only: 10,000 x (1 + 44 x 2/3%) + 5,000
    late = dataclasses.replace(s, people=(Person(1960), Person(1956)), ss=(s.ss[0], SSBenefit(1, pia=D(10000), claim_age=70)))
    assert ss_paid(late, 1)[1] == D("17933.33")


def test_spousal_reduction_counts_the_months_and_the_first_year_follows_the_later_claim():
    s = with_ss(
        dataclasses.replace(COUPLE, people=(Person(1960, birth_month=6), Person(1964))),
        SSBenefit(0, pia=D(30000), claim_age=67, cola=D(0)),
        SSBenefit(1, pia=D(10000), claim_age=62, cola=D(0)),
        years=3,
        ss_spousal=True,
    )
    # person 1 claims at 62 in January 2026 and gets 7,000. The later claim is person 0's, in June 2027 (7 months paid); person 1 is
    # then 63y 5m, 43 months before FRA: 1 - 36 x 25/36% - 7 x 5/12% = 0.720833, so 5,000 x 0.720833 = 3,604.17 (3,500 if whole years)
    assert ss_paid(s, 1) == [7000, D("9102.43"), D("10604.17")]


def test_tax_ends_year_zeroes_taxable_benefits():
    s = with_ss(
        BASE,
        SSBenefit(current=D(30000)),
        years=2,
        ss_tax_ends=2027,
        taxable_balance=D(100000),
        incomes=(IncomeStream("pension", D(30000)),),
    )
    # 2026: half 15,000 + 30,000 = 45,000 over the 25,000 base: 4,500 + 85% x (20,000 - 9,000) = 13,850
    assert [r.household.ss_taxable for r in project(s).rows] == [D(13850), 0]


@pytest.mark.parametrize(
    "benefits,other,mfj,want",
    [
        (20000, 14999, False, 0),  # provisional 24,999
        (20000, 20000, False, 2500),  # (30,000 - 25,000) / 2
        (20000, 24000, False, 4500),  # top of the 50% tier
        (20000, 30000, False, 9600),  # 4,500 + 85% x 6,000
        (20000, 100000, False, 17000),  # capped at 85% of benefits
        (4000, 30000, False, 2000),  # 50% tier capped at half of benefits
        (4000, 40000, False, 3400),
        (20000, 30000, True, 4000),  # 8,000 over the joint base
        (20000, 40000, True, 11100),  # 6,000 + 85% x 6,000
        (20000, 50000, True, 17000),
    ],
)
def test_pub_915_worksheet(benefits, other, mfj, want):
    assert taxable_ss(D(benefits), D(other), mfj, year_data(2026), lambda x: x) == want


# --- pensions, other and earned income ---------------------------------------------------------


def streams(s, kind="pension"):
    return list(household(s).streams[kind].values())


def test_stream_start_end_and_change():
    s = dataclasses.replace(BASE, years=5, incomes=(IncomeStream("pension", D(1000), D("0.1"), 67, 69),))
    assert streams(s) == [0, 1000, 1100, 1210, 0]  # starts at the entered amount; the end age is the last year paid
    s = dataclasses.replace(s, incomes=(IncomeStream("pension", D(1000), D("-0.5"), 0, 67),), years=4)
    assert streams(s) == [1000, 500, 0, 0]
    s = dataclasses.replace(s, incomes=(IncomeStream("pension", D(1000), D("-0.9")),), round_to=D(100), years=4)
    assert streams(s) == [1000, 100, 0, 0]  # reaches 0 and stays 0
    s = dataclasses.replace(s, incomes=(IncomeStream("pension", D(1000), start_age=60, end_age=65),))
    assert streams(s) == [0, 0, 0, 0]  # ended before the plan: not paid in year 1


def test_survivor_share_after_owner_death():
    s = dataclasses.replace(
        COUPLE,
        years=4,
        people=(Person(1960, death_age=67), Person(1960)),
        incomes=(
            IncomeStream("pension", D(1000), survivor=D("0.5")),
            IncomeStream("other", D(200)),
            IncomeStream("earned", D(900), owner=0),
        ),
    )
    assert streams(s) == [1000, 1000, 500, 500]
    assert streams(s, "other") == [200] * 4  # default survivor share 100%
    assert streams(s, "earned") == [900, 900, 0, 0]  # earned income stops at death unless a share is given


def test_income_is_cash_and_ordinary_income():
    s = dataclasses.replace(
        BASE, years=1, taxable_balance=D(0), incomes=(IncomeStream("pension", D(10000)), IncomeStream("earned", D(20000)))
    )
    r = project(s).rows[0]
    # age 66: standard 16,100 + 2,050 + senior 6,000 = 24,150 -> 5,850 taxable, 10% = 585.00
    assert (r.tax.agi, r.tax.total, r.end["taxable"]) == (30000, D(585), D(29415))


# --- timeline and filing status ----------------------------------------------------------------


def test_horizon_and_filing_status():
    h = household(dataclasses.replace(BASE, people=(Person(1960, death_age=70),)))
    assert h.n == 5 and not h.mfj(2026)  # a single person's death age shortens the horizon
    s = dataclasses.replace(COUPLE, people=(Person(1960, death_age=66), Person(1964)))
    h = household(s)
    assert h.n == 8 and h.mfj(2026) and not h.mfj(2027) and not h.alive(0, 2027) and h.alive(1, 2027)
    assert household(dataclasses.replace(s, single_year=2029)).mfj(2028)  # override
    both = dataclasses.replace(s, people=(Person(1960, death_age=66), Person(1964, death_age=64)))
    assert household(both).n == 3  # ends with the last death (2028)
    assert household(COUPLE).mfj(2033)  # nobody dies: joint throughout


def test_survivor_rmd_uses_survivor_age_and_start_age():
    # person 1 (born 1949, RMD age 72) dies at 77 in 2026; person 2 (born 1965) has no RMD until 75
    s = dataclasses.replace(
        COUPLE, years=2, people=(Person(1949, death_age=77), Person(1965)), accounts=(Account("ira", "ira", D(100000), D(0)),)
    )
    rows = project(s).rows
    assert rows[0].rmd == D("4366.81")  # 100,000 / 22.9 at age 77
    assert rows[1].rmd == 0  # the survivor is 62: no RMD until 75


def test_senior_deduction_is_per_person_with_phase_out():
    d = year_data(2027)
    ded = lambda agi, ages, **kw: federal_tax(d, ages[0], D(agi), D(0), D(0), CENTS, mfj=True, ages=ages, **kw).deduction
    assert ded(100000, (70, 60)) == 33200 + 1700 + 6000  # only person 1 is 65+
    assert ded(100000, (70, 66)) == 33200 + 3400 + 12000
    assert ded(160000, (70, 60)) == 33200 + 1700 + 5400  # 6,000 - 6% x 10,000
    assert ded(160000, (70, 66)) == 33200 + 3400 + 10800  # each person's amount is reduced
    assert ded(250000, (70, 66)) == 33200 + 3400  # fully phased out at 100,000 over
    # a survivor files single on their own age, not the deceased's
    assert federal_tax(d, 56, D(50000), D(0), D(0), CENTS, ages=(56,)).deduction == 16600


def test_joint_brackets_and_niit_threshold():
    d = year_data(2027)
    t = federal_tax(d, 50, D(60000), D(0), D(0), CENTS, mfj=True, ages=(50, 50))
    assert (t.deduction, t.taxable_income, t.total) == (33200, 26800, D(2704))  # 10% x 25,600 + 12% x 1,200
    j = federal_tax(d, 50, D(250000), D(50000), D(100000), CENTS, mfj=True, ages=(50, 50))
    s = federal_tax(d, 50, D(250000), D(50000), D(100000), CENTS)
    assert j.niit == D(1900) and s.niit == D(3800)  # 3.8% x min(NII, AGI - 250,000 joint / 200,000 single)


def test_niit_threshold_counts_excluded_foreign_income():
    """SPEC 8 step 5, IRC 1411(d): AGI 150,000 is under 200,000, but MAGI 250,000 with 100,000 excluded foreign
    income is over it: 3.8% x min(100,000, 50,000) = 1,900. Parity too (V45)."""
    t = federal_tax(year_data(2027), 50, D(50000), D(100000), D(100000), CENTS, foreign=D(100000))
    assert (t.agi, t.niit) == (D(150000), D(1900))


def test_wrong_inputs_rejected():
    ok = dataclasses.replace(COUPLE, people=(Person(1960, death_age=70), Person(1960)))
    inc = lambda **kw: dict(incomes=(IncomeStream(**{"kind": "other", "amount": D(1), **kw}),))
    bad = [
        (BASE, dict(people=(Person(1960),) * 3)),
        (BASE, dict(people=(Person(1960, death_age=60),))),  # died before the plan
        (COUPLE, dict(single_year=2030)),  # nobody dies
        (ok, dict(single_year=2030)),  # not after the death year 2030
        (BASE, dict(ss=(SSBenefit(claim_age=71),))),
        (BASE, dict(ss=(SSBenefit(claim_age=62),))),  # already past 62 and not started
        (BASE, dict(ss=(SSBenefit(), SSBenefit()))),
        (BASE, dict(ss=(SSBenefit(owner=1),))),
        (BASE, dict(ss_spousal=True)),
        (BASE, dict(people=(Person(1940),), ss=(SSBenefit(current=D(1)),))),
        (BASE, dict(ss_cut=(D(2), 2030))),
        (BASE, dict(incomes=(IncomeStream("pension", D(1)),) * 3)),
        (BASE, dict(incomes=(IncomeStream("earned", D(1)),) * 2)),
        (BASE, inc(kind="gift")),
        (BASE, inc(survivor=D("1.5"))),
        (BASE, inc(start_age=70, end_age=60)),
    ]
    for s, kw in bad:
        with pytest.raises(ValueError):
            dataclasses.replace(s, **kw)
