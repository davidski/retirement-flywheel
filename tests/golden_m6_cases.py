"""Three synthetic households (every figure invented) for the RPM v27 golden tests in test_golden_m6.py.

Account names are fixed because RPM has fixed accounts: ira1, ira2, roth1, roth2, conv (the Roth
conversion account), inh1, inh2 (inherited IRA 1 and 2). Shapes follow RPM v27's limits:
- RPM keys every age (schedules, conversions, events, contributions) to person 1's age, so any account
  that carries a schedule is owned by person 0. Owner matters to RPM only for an IRA's RMD.
- RPM has one SS COLA and one inflation, no pension survivor share, and only "ira1" can convert.
- Taxable and every other balance stay positive: RPM keeps earning on a negative taxable balance, the engine does not.
- RPM applies one federal indexing rate (3.2%).
"""

import dataclasses
from decimal import Decimal as D

from flywheel.engine import (
    Account,
    Allocation,
    ClassReturns,
    Expense,
    IncomeStream,
    Inherited,
    MedicareConfig,
    Mix,
    Person,
    Scenario,
    SSBenefit,
    StateRules,
    Withdrawal,
)
from flywheel.engine.conversions import Contribution, Conversions, Qcd, Schedule

START = 2026  # RPM v27's tax-factor year
FED_INDEX = D("0.032")  # RPM's federal indexing rate as shipped
# RPM's 10-year schedule as shipped
RPM_TEN_YEAR = tuple(D(x) for x in ("0.1", "0.11", "0.12", "0.14", "0.17", "0.2", "0.25", "0.33", "0.5", "1"))


def case_a() -> Scenario:
    """A: single filer, born 1962, 28 years. Entered conversions, two inherited IRAs (one 10-year arriving
    in plan, one stretch in the start balance), method c with r-t rebalancing and a glide path at 75,
    tax-exempt bonds in taxable, a pension and other income, an SS cut, flat-percent state tax on state
    AGI with SS untaxed, standard deduction."""
    stock, bond = D("0.7"), D("0.3")
    mixes = {
        "taxable": Mix(D("0.4"), D("0.25"), D("0.25")),  # money market 10%
        "ira1": Mix(stock, bond),
        "roth1": Mix(D("0.8"), D("0.2")),
        "conv": Mix(D("0.8"), D("0.2")),
        "inh1": Mix(stock, bond),  # RPM: inherited IRA 1 follows IRA 1 ...
        "inh2": Mix(stock, bond),  # ... and 2 follows IRA 2, entered equal to IRA 1 (V50 stays dormant)
    }
    after = {
        "taxable": Mix(D("0.25"), D("0.4"), D("0.25")),  # money market 10%
        "ira1": Mix(D("0.45"), D("0.55")),
        "roth1": Mix(D("0.55"), D("0.45")),
        "conv": Mix(D("0.55"), D("0.45")),
        "inh1": Mix(D("0.45"), D("0.55")),
        "inh2": Mix(D("0.45"), D("0.55")),
    }
    conv = tuple((2026 + k, D(a)) for k, a in enumerate([60000] * 5 + [80000] * 5))  # 2026-2030, then 2031-2035
    return Scenario(
        start_year=START,
        years=28,
        people=(Person(1962),),
        accounts=(
            Account("ira1", "ira", D(600000), D(0)),
            Account("roth1", "roth", D(150000), D(0), withdrawals=(Withdrawal(D(20000), D("0.03"), 76),)),
            Account("conv", "roth", D(0), D(0)),
            # inherited IRA 1: 10-year, arrives at the end of 2030 (age 68)
            Account("inh1", "ira", D(150000), D(0), inherited=Inherited(2030, "ten_year", None, RPM_TEN_YEAR)),
            # inherited IRA 2: stretch, in the start balance (RPM: inherited at age 64 = Your age, which the import maps
            # to the year before the plan); first RMD at 65, the year after
            Account("inh2", "ira", D(120000), D(0), inherited=Inherited(2025, "stretch", 65, RPM_TEN_YEAR)),
        ),
        taxable_balance=D(450000),
        taxable_return=D(0),
        qualified_share=D("0.3"),
        living_expenses=D(62000),
        inflation=D("0.025"),
        round_to=D(100),
        federal_index=FED_INDEX,
        parity=True,
        ss=(SSBenefit(0, pia=D(30000), claim_age=67, cola=D("0.02")),),
        ss_cut=(D("0.2"), 2034),
        incomes=(
            IncomeStream("pension", D(24000), D("0.02"), 66, None, 0),
            IncomeStream("other", D(15000), D(0), 64, 68, 0),
        ),
        states=(
            StateRules(
                "Statia",
                flat_rate=D("0.05"),
                flat_base="agi",
                deduction="standard",
                standard_deduction=D(5000),
                exemption=D(2000),
                escalation=D("0.02"),
                include=(("ss", D(0)), ("pension1", D("0.5"))),
            ),
        ),
        conversions=Conversions("ira1", "conv", entered=conv),
        allocation=Allocation(
            method="c",
            mode="r-t",
            returns=ClassReturns(D("0.07"), D("0.04"), D("0.03"), D("0.015")),
            mixes=mixes,
            target=D("0.55"),
            change_age=75,
            mixes_after=after,
            target_after=D("0.4"),
            undistributed_share=D("0.25"),
        ),
    )


def case_b() -> Scenario:
    """B: married couple (born 1960 and 1962). Person 2 dies at 80 (2042): single filing from 2043 and
    person 1 takes person 2's larger benefit. Method a returns, a calculated conversion schedule, one
    scheduled IRA withdrawal, an expense step at 75, state tax on taxable income. No IRMAA (RPM: include
    in expenses = n)."""
    return Scenario(
        start_year=START,
        years=28,
        people=(Person(1960), Person(1962, death_age=80, birth_month=4)),
        accounts=(
            Account("ira1", "ira", D(700000), D("0.055")),
            Account("ira2", "ira", D(250000), D("0.05"), withdrawals=(Withdrawal(D(12000), D(0), 66, 76),)),
            Account("roth1", "roth", D(100000), D("0.06")),
            Account("roth2", "roth", D(60000), D("0.05"), owner=1),
            Account("conv", "roth", D(0), D("0.06")),
        ),
        taxable_balance=D(350000),
        taxable_return=D("0.04"),
        qualified_share=D("0.3"),
        living_expenses=D(72000),
        inflation=D("0.025"),
        steps=((75, D("-0.1")),),
        round_to=D(100),
        federal_index=FED_INDEX,
        parity=True,
        ss=(
            SSBenefit(0, pia=D(14000), claim_age=67, cola=D("0.02")),
            SSBenefit(1, pia=D(36000), claim_age=67, cola=D("0.02")),
        ),
        incomes=(IncomeStream("pension", D(18000), D("0.01"), 68, None, 0),),
        states=(
            StateRules(
                "Statia",
                flat_rate=D("0.045"),
                flat_base="taxable",
                deduction="standard",
                standard_deduction=D(4000),
                exemption=D(1500),
                escalation=D("0.02"),
            ),
        ),
        conversions=Conversions("ira1", "conv", schedule=Schedule(D(30000), D("0.03"), 66, 74)),
    )


def case_c() -> Scenario:
    """C: couple (born 1960 and 1961), both alive throughout, married filing the whole plan. Automatic
    withdrawals on (taxable minimum 20,000; IRA 1 drains in 2029 and IRA 2 takes over), prior MAGI in IRMAA
    tiers 2 and 3 (both enrolled from year 1) and a two-year income spike that puts 2032-2033 in tier 1,
    IRA 1 contributions, bracket state tax, a temporary expense, undistributed taxable growth."""
    return Scenario(
        start_year=START,
        years=26,
        people=(Person(1960), Person(1961)),
        accounts=(
            Account("ira1", "ira", D(60000), D("0.06"), contribution=Contribution(D(7000), D("0.03"), 66, 68)),
            Account("ira2", "ira", D(600000), D("0.05"), owner=1),
            Account("roth1", "roth", D(120000), D("0.06")),
        ),
        taxable_balance=D(60000),
        taxable_return=D("0.035"),
        qualified_share=D("0.3"),
        living_expenses=D(112000),
        inflation=D("0.02"),
        temporary_expenses=(Expense(D(15000), 2026, 2030),),
        auto_withdrawals=True,
        taxable_minimum=D(20000),
        round_to=D(100),
        federal_index=FED_INDEX,
        parity=True,
        ss=(
            SSBenefit(0, pia=D(28000), claim_age=70, cola=D("0.02")),
            SSBenefit(1, pia=D(22000), claim_age=67, cola=D("0.02")),
        ),
        incomes=(
            IncomeStream("pension", D(40000), D("0.01"), 66, None, 0),
            IncomeStream("other", D(60000), D(0), 66, 68, 0),
            IncomeStream("other", D(190000), D(0), 70, 71, 0),
        ),
        states=(
            StateRules(
                "Statia",
                brackets=((D(0), D("0.02")), (D(20000), D("0.04")), (D(60000), D("0.06"))),
                deduction="standard",
                standard_deduction=D(3000),
                exemption=D(1000),
                escalation=D("0.02"),
                include=(("ss", D(0)),),
            ),
        ),
        medicare=MedicareConfig(prior_magi=(D(300000), D(380000)), part_d=True, irmaa_in_expenses=True),
        allocation=Allocation(method="a", undistributed_share=D("0.2")),
    )


def case_t() -> Scenario:
    """T: case A with t-r rebalancing instead of r-t."""
    a = case_a()
    return dataclasses.replace(a, allocation=dataclasses.replace(a.allocation, mode="t-r"))


def case_q() -> Scenario:
    """Q: case A with two QCD streams, each no larger than its IRA's RMD and paid after age 70 1/2, so RPM's
    shortcut (V24: the IRA keeps its balance, the taxable account pays the gift) gives the same figures as a real QCD:
    IRA 1 from 75 (its RMD age, after the conversions have drawn it down) and the stretch inherited IRA from 71."""
    return dataclasses.replace(case_a(), qcds=(Qcd("ira1", 75, D(3000), 4), Qcd("inh2", 71, D(2500), 5)))


def cases() -> dict[str, Scenario]:
    return {"A": case_a(), "B": case_b(), "C": case_c(), "T": case_t(), "Q": case_q()}


def unexpected(warnings: list[str]) -> list[str]:
    """Warnings that mean a case drifted off its design (negative balances, capped schedules, non-convergence).
    C's "taxable ends below its minimum" is parity P1 working as intended, so it is allowed."""
    return [w for w in warnings if "below its minimum" not in w]
