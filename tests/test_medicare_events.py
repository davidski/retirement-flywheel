import dataclasses
from decimal import Decimal as D

import pytest

from flywheel.engine import Account, Event, MedicareConfig, Person, Scenario, Spia, Withdrawal, aca_eligible_years, project
from flywheel.engine.medicare import Medicare, aca_flags, medicare_table, poverty_guideline, tier_of

BASE = Scenario(
    start_year=2026,
    years=3,
    people=(Person(1953),),
    accounts=(),
    taxable_balance=D(1000000),
    taxable_return=D(0),
    qualified_share=D(0),
    round_to=D("0.01"),
)
CENTS = D("0.01")


def med(**kw):
    return Medicare(MedicareConfig(**kw), D(0), D(0), CENTS, 2026)


def test_tier_boundaries_and_top_tier_inclusive():
    t = medicare_table(2026, D(0))
    assert tier_of(t.single, D(109000)) == 0 and tier_of(t.single, D("109000.01")) == 1  # equal stays below
    assert tier_of(t.single, D(205000)) == 3 and tier_of(t.single, D("205000.01")) == 4
    assert tier_of(t.single, D("499999.99")) == 4 and tier_of(t.single, D(500000)) == 5  # CMS: top tier at or above
    assert tier_of(t.mfj, D(218000)) == 0 and tier_of(t.mfj, D(750000)) == 5


def test_table_increments_and_indexing():
    t = medicare_table(2026, D(0))
    assert sum(t.inc_b) == D("487.00") and sum(t.inc_d) == D("91.00") and t.inc_b[0] == D("81.20")
    assert medicare_table(2027, D("0.5")) == medicare_table(2027, D(0))  # file years are never indexed
    t28 = medicare_table(2028, D("0.03"))  # 2027 indexed once; increments to $1, thresholds to $0.10
    assert t28.single[:2] == (D("115360.0"), D("145230.0")) and t28.inc_b[:2] == (86, 129) and t28.inc_d[:2] == (16, 25)
    assert t28.base_b == D("215.7")
    t29 = medicare_table(2029, D("0.03"))  # from the prior rounded figure: 86 x 1.03 = 88.58 -> 89
    assert t29.inc_b[0] == 89 and t29.single[0] == D("118820.8")
    assert medicare_table(2029, D(0)).inc_b == (84, 126, 126, 126, 42)  # rate 0 freezes; increments round to $1


def test_lookback_years_without_history_and_entered_magi():
    m = med(prior_magi=(D(0), D(300000)))
    ages, none = [70], [None]
    y1 = m.begin(2026, ages, none, False)
    assert y1.irmaa == 0 and y1.lookback_magi == 0  # blank = 0: no surcharge
    m.end(2026, y1, D(200000))
    y2 = m.begin(2027, ages, none, False)  # entered 300,000 for plan year 2: above 212,000 (2027): four tiers
    assert y2.lookback_magi == 300000 and y2.tier == 4 and y2.irmaa == D("460.60") * 12
    assert m.begin(2028, ages, none, False).lookback_magi == 200000  # plan year 1's MAGI, two years later


def test_enrollment_age_and_death_year():
    m = med(prior_magi=(D(150000), D(150000)))
    one = lambda a, d=None: m.begin(2026, [a], [d], False).enrolled
    assert one(64) == 0 and one(65) == 1  # the whole year in which they reach 65
    assert m.begin(2026, [70, 64], [None, None], True).enrolled == 1
    assert m.begin(2026, [70, 70], [None, 2026], True).enrolled == 2  # the death year still counts
    assert m.begin(2027, [70, 70], [None, 2026], False).enrolled == 1


def test_joint_thresholds_and_part_d():
    m = med(prior_magi=(D(200000), D(0)), part_d=False)
    both = m.begin(2026, [70, 70], [None, None], True)  # 200,000 joint is below 218,000
    assert both.tier == 0 and both.irmaa == 0
    single = med(prior_magi=(D(200000), D(0))).begin(2026, [70], [None], False)  # single: above 171,000, tier 3
    assert single.tier == 3 and single.irmaa == D("324.60") * 12
    with_d = med(prior_magi=(D(200000), D(0)), part_d=True).begin(2026, [70], [None], False)
    assert with_d.irmaa == (D("324.60") + D("60.40")) * 12


def test_survivor_thresholds_follow_the_lookback_returns_status():
    m = med(prior_magi=(D(300000), D(300000)))
    deaths = [None, 2026]
    y0 = m.begin(2026, [70, 70], deaths, True)  # 300,000 joint is above 274,000: two tiers
    assert y0.tier == 2 and y0.enrolled == 2 and y0.irmaa == D("202.90") * 2 * 12
    m.end(2026, y0, D(300000))
    # plan year 2 judges the entered pre-plan MAGI on plan year 1's (joint) status: tier 2, 83.70 + 125.70
    y1 = m.begin(2027, [71, 71], deaths, False)
    assert y1.tier == 2 and y1.enrolled == 1 and y1.irmaa == D("209.40") * 12
    m.end(2027, y1, D(150000))
    # 2028 looks back to the 2026 return, filed jointly: 300,000 is between 282,000 and 354,000 -> tier 2
    # (2028 is past the data: increments 84 + 126, to $1)
    y2 = m.begin(2028, [72, 72], deaths, False)
    assert y2.tier == 2 and y2.irmaa == D(210) * 12
    m.end(2028, y2, D(0))
    y3 = m.begin(2029, [73, 73], deaths, False)  # the 2027 return, single: 150,000 is between 141,000 and 177,000 -> tier 2 (joint: none)
    assert y3.tier == 2 and y3.irmaa == D(210) * 12


def test_survivor_tiers_follow_the_year_before_and_death_year_magi():
    """Death in 2027. The old rule froze the 2027 tier (from 2025's 50,000: none) for 2028-2029."""
    m = med(prior_magi=(D(50000), D(50000)))
    deaths = [None, 2027]
    for year, magi, tier in ((2026, D(300000), 0), (2027, D(250000), 0)):  # married: lookback 50,000 < 224,000
        y = m.begin(year, [70, 70], deaths, True)
        assert y.tier == tier and y.enrolled == 2
        m.end(year, y, magi)
    # 2028: the 2026 joint return, 300,000, between 282,000 and 354,000 -> tier 2: (84 + 126) x 1 x 12
    y = m.begin(2028, [72, 72], deaths, False)
    assert y.tier == 2 and y.enrolled == 1 and y.irmaa == D(210) * 12
    m.end(2028, y, D(0))
    # 2029: the death-year (joint) return, 250,000, between 224,000 and 282,000 -> tier 1: 84 x 12
    # (single thresholds would put 250,000 in tier 4, above 212,000)
    y = m.begin(2029, [73, 73], deaths, False)
    assert y.tier == 1 and y.irmaa == D(84) * 12


def test_irmaa_is_charged_per_enrollee_in_parity_too():
    """V47: RPM charges nothing unless exactly two people are enrolled; the surcharge applies to a single
    filer, a couple with one enrolled, and a survivor."""
    m = med(prior_magi=(D(300000), D(300000)))
    two = m.begin(2026, [70, 70], [None, None], True).irmaa
    assert m.begin(2026, [70], [None], False).irmaa > 0
    assert m.begin(2026, [70, 64], [None, None], True).irmaa == two / 2  # one of two enrolled
    assert m.begin(2027, [71, 71], [None, 2026], False).irmaa > 0  # a survivor pays


def test_irmaa_in_expenses_option_and_default_off():
    base = dataclasses.replace(BASE, living_expenses=D(50000), medicare=MedicareConfig(prior_magi=(D(300000), D(0))))
    on, off = (
        project(base).rows[0],
        project(dataclasses.replace(base, medicare=dataclasses.replace(base.medicare, irmaa_in_expenses=False))).rows[0],
    )
    assert on.medicare.irmaa == off.medicare.irmaa == D("446.30") * 12 and off.living_expenses == 50000
    assert on.living_expenses == 50000 + on.medicare.irmaa and on.end["taxable"] == off.end["taxable"] - on.medicare.irmaa
    none = project(dataclasses.replace(base, medicare=None)).rows[0]
    assert none.medicare is None and none.living_expenses == 50000
    # later years inflate the base living expense without last year's IRMAA
    p = project(dataclasses.replace(base, inflation=D("0.1"))).rows
    assert p[1].living_expenses == D(55000) + p[1].medicare.irmaa


def test_base_premium_line_is_separate_and_off_by_default():
    cfg = MedicareConfig(base_premiums=True, part_d=True, part_d_premium=D(30))
    r = project(dataclasses.replace(BASE, medicare=cfg)).rows[0]
    assert r.medicare.premiums == (D("202.90") + 30) * 12 and r.living_expenses == 0
    assert r.end["taxable"] == 1000000 - r.medicare.premiums
    assert project(dataclasses.replace(BASE, medicare=MedicareConfig())).rows[0].medicare.premiums == 0
    young = project(dataclasses.replace(BASE, people=(Person(1966),), medicare=cfg)).rows[0]
    assert young.medicare.premiums == 0  # not enrolled before 65


def test_medicare_magi_adds_foreign_income_and_tax_exempt():
    cfg = MedicareConfig(excluded_foreign_income=((2027, D(5000)),))
    ira = Account("ira", "ira", D(500000), D(0), withdrawals=())
    p = project(dataclasses.replace(BASE, accounts=(ira,), medicare=cfg))
    assert p.rows[1].medicare.magi == p.rows[1].tax.agi + 5000
    assert p.rows[0].medicare.magi == p.rows[0].tax.agi


def test_aca_flags_band_and_guideline_indexing():
    g = poverty_guideline(2026, 1, D(0))
    assert g == 15650 and poverty_guideline(2027, 2, D(0)) == 21640
    assert poverty_guideline(2028, 1, D("0.03")) == D(16440)  # 15,960 x 1.03 = 16,438.8 -> nearest $10
    f = lambda magi, age=60, live=True, size=1: aca_flags(2026, [age], [live], size, D(magi), D(0), D(0))
    assert f(g) == (False,) and f(g + 1) == (True,)  # strictly above 100%
    assert f(4 * g - 1) == (True,) and f(4 * g) == (False,)  # strictly below 400%
    assert f(30000, age=65) == (False,) and f(30000, live=False) == (False,) and f(30000, age=64) == (True,)
    assert f(30000, size=2) == (True,) and f(21150) == (True,) and f(21150, size=2) == (False,)
    assert aca_flags(2026, [60], [True], 1, D(20000), D(5000), D(0)) == (True,) and aca_flags(
        2026, [60], [True], 1, D(70000), D(0), D(0)
    ) == (False,)  # 4 x 15,650 = 62,600


def test_aca_eligible_years_counts_in_a_projection():
    w = Withdrawal(D(30000), D(0), 60)  # 30,000 is between 100% and 400% of the guideline in 2026 and 2027
    s = dataclasses.replace(
        BASE,
        people=(Person(1966),),
        medicare=MedicareConfig(),
        years=3,
        taxable_balance=D(0),
        accounts=(Account("ira", "ira", D(100000), D(0), withdrawals=(w,)),),
    )
    p = project(s)  # age 60-62; the IRA runs dry in year 4, but only 3 years are planned
    assert [r.aca_eligible for r in p.rows] == [(True,)] * 3 and aca_eligible_years(p.rows) == (3,)
    assert aca_eligible_years(project(dataclasses.replace(s, people=(Person(1953),))).rows) == (0,)  # 73: Medicare age


# --- SPIA -------------------------------------------------------------------------------------------


def spia_scn(**kw):
    sp = dict(price=D(100000), funding="taxable", purchase_age=73, start_age=73, income=D(10000))
    sp.update(kw)
    return dataclasses.replace(
        BASE, accounts=(Account("ira", "ira", D(200000), D(0)), Account("roth", "roth", D(200000), D(0))), spia=Spia(**sp)
    )


def test_spia_taxable_exclusion_stops_when_price_recovered():
    p = project(dataclasses.replace(spia_scn(price=D(10000), income=D(6000), exclusion_ratio=D("0.9")), years=3))
    r = p.rows
    # fixed exclusion 0.9 x 6,000 = 5,400; the 10,000 price is recovered by year 2 (4,600 left), year 3 fully taxable
    assert [x.spia.taxable for x in r] == [D(600), D(1400), D(6000)]
    assert [x.spia.nii for x in r] == [D(600), D(1400), D(6000)]
    assert [x.spia.purchase for x in r] == [D(10000), 0, 0]


def test_spia_ira_and_roth_funding():
    ira = project(spia_scn(funding="ira")).rows
    assert ira[0].spia.purchase == 100000 and ira[0].spia.taxable == 10000 and ira[0].spia.nii == 0
    assert ira[0].end["ira"] == 200000 - ira[0].rmd - 100000 and ira[0].tax.agi == ira[0].rmd + 10000
    assert ira[0].end["taxable"] == 1000000 + ira[0].rmd + 10000 - ira[0].tax.total  # payments go to taxable
    roth = project(spia_scn(funding="roth")).rows
    assert roth[0].end["roth"] == 100000 and roth[0].spia.taxable == 0 and roth[0].tax.agi == roth[0].rmd


@pytest.mark.parametrize("parity", [False, True])  # RPM pays the income anyway; a known divergence, not a parity quirk
def test_spia_skipped_when_price_exceeds_balance_pays_nothing(parity):
    p = project(dataclasses.replace(spia_scn(price=D(250000), funding="roth"), parity=parity))
    assert all(r.spia.payment == 0 and r.spia.purchase == 0 for r in p.rows)
    assert [r.end["roth"] for r in p.rows] == [200000] * 3
    assert len([w for w in p.warnings if "SPIA purchase skipped" in w]) == 1 and p.warnings[0].startswith("2026")


def test_spia_purchase_later_start_end_and_cola():
    s = dataclasses.replace(spia_scn(purchase_age=74, start_age=75, end_age=75, cola=D("0.1")), years=4)
    r = project(s).rows
    assert [x.spia.purchase for x in r] == [0, 100000, 0, 0] and [x.spia.payment for x in r] == [0, 0, 10000, 0]
    s = dataclasses.replace(spia_scn(purchase_age=73, start_age=74, cola=D("0.1")), years=4)
    assert [x.spia.payment for x in project(s).rows] == [0, 10000, 11000, 12100]


def test_spia_already_owned_before_plan_is_income_only():
    s = spia_scn(purchase_age=60, start_age=70, income=D(10000), cola=D(0), exclusion_ratio=D("0.5"))
    r = project(s).rows
    assert all(x.spia.purchase == 0 for x in r) and [x.spia.payment for x in r] == [10000] * 3
    assert r[0].spia.taxable == 5000  # the first plan year pays the entered amount; 50% of it excluded
    assert r[0].end["taxable"] == 1000000 + r[0].rmd + 10000 - r[0].tax.total


def test_taxable_spia_income_in_nii_and_ira_spia_not():
    big = dataclasses.replace(spia_scn(income=D(250000), price=D(100000)), years=1)
    r = project(big).rows[0]  # taxable-funded: 250,000 of net investment income, AGI above the 200,000 threshold
    assert r.tax.niit == (D("0.038") * (r.tax.agi - 200000)).quantize(CENTS) and r.tax.niit > 0
    ira = project(dataclasses.replace(big, spia=dataclasses.replace(big.spia, funding="ira"))).rows[0]
    assert ira.tax.agi > 200000 and ira.tax.niit == 0  # IRA annuity payments are not net investment income


# --- events -----------------------------------------------------------------------------------------


def test_events_fire_at_age_cash_nominal_and_ltcg_not_cash():
    s = dataclasses.replace(
        BASE,
        taxable_return=D("0.1"),
        years=3,
        events=(
            Event(74, cash_in=D(50000), ltcg=D(20000)),
            Event(74, cash_out=D(10000)),
            Event(60, cash_in=D(999)),
            Event(75, cash_out=D(5000)),
        ),
    )
    p = project(s)
    assert [r.events.net for r in p.rows if r.events] == [0, 40000, -5000]
    assert p.rows[1].tax.qd_tax >= 0 and p.rows[1].tax.agi == p.rows[1].interest + p.rows[1].qualified_dividends + 20000
    # cash lands in taxable and earns for half a year (4.1): 10% x (1,000,000 + 1,040,000) / 2 less the first year's
    assert p.rows[1].earnings["taxable"] == D("0.1") * (p.rows[1].start["taxable"] + p.rows[1].start["taxable"] + 40000) / 2
    assert p.rows[0].events.net == 0


def test_event_validation():
    for make in (
        lambda: Event(-1),
        lambda: Event(70, cash_in=D(-1)),
        lambda: Event(70, ltcg=D(-1)),
        lambda: dataclasses.replace(BASE, events=(Event(70, person=1),)),
        lambda: Spia(D(0), "taxable", 70, 70, D(1)),
        lambda: Spia(D(1), "taxable", 71, 70, D(1)),
        lambda: Spia(D(1), "taxable", 70, 70, D(1), end_age=69),
        lambda: Spia(D(1), "ira", 70, 70, D(1), exclusion_ratio=D("0.5")),
        lambda: Spia(D(1), "taxable", 70, 70, D(1), exclusion_ratio=D(2)),
        lambda: dataclasses.replace(BASE, spia=Spia(D(1), "nope", 70, 70, D(1))),
        lambda: MedicareConfig(part_d_premium=D(-1)),
        lambda: MedicareConfig(excluded_foreign_income=((2026, D(1)), (2026, D(2)))),
    ):
        with pytest.raises(ValueError):
            make()


def test_a_spia_cannot_be_funded_from_a_switched_off_account():
    s = spia_scn(funding="ira")
    assert project(s).rows
    off = tuple(dataclasses.replace(a, include=a.name != "ira") for a in s.accounts)
    with pytest.raises(ValueError):
        dataclasses.replace(s, accounts=off)


def test_a_switched_off_event_leaves_no_trace_in_the_comparison():
    from flywheel.engine import compare

    def plan(*events):
        return dataclasses.replace(BASE, events=events)

    gift = Event(74, cash_in=D(50000), ltcg=D(20000), label="Gift")
    off = dataclasses.replace(gift, include=False)
    assert compare(plan(off)) == compare(plan())
    assert project(plan(off)).rows[1].events is None  # no events column either
    assert compare(plan(gift)) != compare(plan())
    assert compare(plan(gift, off)) == compare(plan(gift))
