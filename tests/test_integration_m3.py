"""Milestone 3 slice interactions: one test per place two slices meet (synthetic households only)."""
import dataclasses
from decimal import Decimal as D

from engine import Account, IncomeStream, Inherited, MedicareConfig, Person, SSBenefit, Scenario, StateRules, project
from engine.conversions import Contribution, Conversions, Qcd, Schedule

from test_golden_household import EXPECTED as HH, S as COUPLE


def test_state_taxes_couple_ss_and_pensions():
    """State x household (SPEC 8.2): taxable SS and each pension stream get their inclusion fraction;
    deduction and exemption count 2 while married, 1 after. Federal tax is the household golden's."""
    st = StateRules("Statia", flat_rate=D("0.05"), standard_deduction=D(1000), exemption=D(500),
                    include=(("ss", D(0)), ("pension1", D("0.5"))))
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
        start_year=2026, years=3, round_to=D("0.01"),
        people=(Person(1950), Person(1962, death_age=65)),
        accounts=(Account("ira1", "ira", D(100000), D(0), owner=0, spouse_birth_year=1962),
                  Account("ira2", "ira", D(50000), D(0), owner=1),
                  Account("roth2", "roth", D(0), D(0), owner=1)),
        taxable_balance=D(100000), taxable_return=D(0), qualified_share=D(0),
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
        start_year=2026, years=1, round_to=D("0.01"), people=(Person(1953),),
        accounts=(Account("ira", "ira", D(265000), D(0), contribution=Contribution(D(2000))),
                  Account("conv", "roth", D(0), D(0))),
        taxable_balance=D(50000), taxable_return=D(0), qualified_share=D(0),
        conversions=Conversions("ira", "conv", entered=((2026, D(20000)),)), qcds=(Qcd("ira", 70, D(4000), 5),),
        states=(StateRules("Statia", flat_rate=D("0.05"), include=(("ira", D(0)),)),),
    )
    r = project(s).rows[0]
    assert (r.rmd, r.qcd, r.conversion, r.contributions) == (D(10000), D(4000), D(20000), D(2000))  # 265,000 / 26.5
    assert r.tax.agi == 10000 - 4000 + 20000 - 2000
    assert r.tax.state.agi == -2000 and r.tax.state.tax == 0


def test_inherited_ira_keeps_its_schedule_after_the_beneficiarys_death():
    """Survivor x inherited (SPEC 3, 7.4, 7.5): person 2's 10-year inherited IRA keeps its schedule after
    person 2 dies, while person 2's own IRA moves to the survivor's RMD. A QCD from the inherited IRA
    counts toward its RMD."""
    s = Scenario(
        start_year=2026, years=3, round_to=D("0.01"),
        people=(Person(1950), Person(1955, death_age=72)),
        accounts=(Account("ira2", "ira", D(60000), D(0), owner=1),
                  Account("inh2", "ira", D(100000), D(0), owner=1, inherited=Inherited(2024))),
        taxable_balance=D(100000), taxable_return=D(0), qualified_share=D(0),
        qcds=(Qcd("inh2", 71, D(5000), 1),),
    )
    rows = {r.year: r for r in project(s).rows}
    # entry k = year - 2024 of 1/10..1/1 on each year's start balance: 1/9, 1/8, 1/7 -> 11,111.11 a year
    assert [rows[y].inherited_rmd for y in rows] == [D("11111.11")] * 3
    assert [rows[y].end["inh2"] for y in rows] == [D("88888.89"), D("77777.78"), D("66666.67")]
    # ira2: person 2 (start age 73) is 71 and 72; in 2028 the survivor, 78: 60,000 / 22.0
    assert [rows[y].rmd - rows[y].inherited_rmd for y in rows] == [D(0), D(0), D("2727.27")]
    assert rows[2026].qcd == 5000 and rows[2026].tax.agi == D("6111.11")


def test_couple_irmaa_joint_thresholds_then_survivor_hold():
    """Couples x IRMAA (SPEC 6.1): joint thresholds and two enrolled while married; after person 2 dies in
    2027 the survivor keeps the death-year tier for 2028-2029, then follows their own lookback (0)."""
    s = Scenario(
        start_year=2026, years=5, round_to=D("0.01"),
        people=(Person(1960), Person(1960, death_age=67)), accounts=(),
        taxable_balance=D(500000), taxable_return=D(0), qualified_share=D(0),
        medicare=MedicareConfig(prior_magi=(D(230000), D(230000))),
    )
    rows = project(s).rows
    m = [(r.medicare.tier, r.medicare.enrolled, r.medicare.irmaa) for r in rows]
    # 230,000 is tier 1 on the joint table (218,000 / 224,000), tier 4 on the single one
    # 81.20 x 2 x 12; 83.70 x 2 x 12; from 2028 the indexed increment rounds to $1 (3.2): 84 x 1 x 12
    assert m == [(1, 2, D("1948.80")), (1, 2, D("2008.80")), (1, 1, D(1008)), (1, 1, D(1008)), (0, 1, D(0))]
    assert [r.living_expenses for r in rows] == [x[2] for x in m]


def test_aca_household_size_follows_filing_status_and_deaths():
    """Household x ACA (SPEC 6.2): ACA MAGI = AGI + non-taxable SS; size 2 while married, then 1; the dead
    are not flagged. 2027: 70,000 is under 4 x 21,640 but over 4 x 15,960."""
    s = Scenario(
        start_year=2026, years=2, round_to=D("0.01"),
        people=(Person(1963), Person(1963, death_age=63)), accounts=(),
        taxable_balance=D(100000), taxable_return=D(0), qualified_share=D(0),
        ss=(SSBenefit(owner=0, current=D(20000)),), incomes=(IncomeStream("pension", D(50000)),),
        medicare=MedicareConfig(),
    )
    r26, r27 = project(s).rows
    assert (r26.tax.agi, r27.tax.agi) == (D(67000), D(67000))  # taxable SS 17,000 (85% cap) both years
    assert r26.medicare.aca == (True, True) and r27.medicare.aca == (False, False)
