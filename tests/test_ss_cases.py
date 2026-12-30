"""Social Security cases (SPEC 11.1): primary and alternate benefit sets, a case selector, baseline always primary."""

import dataclasses
from decimal import Decimal as D

import pytest

from flywheel.app import store
from flywheel.engine import Account, Person, Scenario, SSBenefit, compare, project
from flywheel.engine.conversions import Conversions, Schedule
from flywheel.engine.serialize import dumps, loads

PRIMARY = (SSBenefit(0, D(30000), 67),)
ALT = (SSBenefit(0, D(24000), 70),)
PLAN = Scenario(
    start_year=2026,
    years=8,
    round_to=D(1),
    people=(Person(1962),),
    accounts=(Account("ira", "ira", D(500000), D("0.04")), Account("roth", "roth", D(50000), D("0.04"))),
    taxable_balance=D(200000),
    taxable_return=D("0.02"),
    qualified_share=D(0),
    living_expenses=D(50000),
    ss=PRIMARY,
    ss_alt=ALT,
    ss_alt_cut=(D("0.2"), 2030),
    conversions=Conversions("ira", "roth", schedule=Schedule(D(20000), D(0), 64)),
)
ss_paid = lambda s: [sum(r.household.ss) for r in project(s).rows]


def test_primary_is_the_default_and_ignores_the_alternate():
    assert PLAN.ss_case == "primary"
    assert project(PLAN) == project(dataclasses.replace(PLAN, ss_alt=(), ss_alt_cut=None))


def test_alternate_runs_the_alternate_set_and_its_cut():
    alt = dataclasses.replace(PLAN, ss_case="alternate")
    plain = dataclasses.replace(PLAN, ss=ALT, ss_cut=(D("0.2"), 2030), ss_alt=(), ss_alt_cut=None)
    assert project(alt) == project(plain)
    assert ss_paid(alt) != ss_paid(PLAN)
    assert ss_paid(alt)[-1] > 0  # claiming at 70 in 2032, so it is paid before the horizon ends


def test_none_pays_no_social_security():
    assert ss_paid(dataclasses.replace(PLAN, ss_case="none")) == [0] * 8


def test_baseline_always_uses_the_primary_set():
    primary_base = compare(PLAN).baseline
    for case in ("alternate", "none"):
        c = compare(dataclasses.replace(PLAN, ss_case=case))
        assert c.baseline == primary_base
        assert c.plan != primary_base  # the plan itself did change


def test_validation():
    with pytest.raises(ValueError):
        dataclasses.replace(PLAN, ss_case="both")
    with pytest.raises(ValueError):
        dataclasses.replace(PLAN, ss_alt=(SSBenefit(0, D(1), 71),))  # claiming age past 70
    with pytest.raises(ValueError):
        dataclasses.replace(PLAN, ss_alt_cut=(D("1.5"), 2030))
    with pytest.raises(ValueError):
        dataclasses.replace(PLAN, ss_alt=(SSBenefit(1, D(1), 67),))  # no person 2


def test_round_trip_and_store(tmp_path):
    s = dataclasses.replace(PLAN, ss_case="alternate")
    assert loads(dumps(s))[0] == s
    store.save("cases", s, folder=tmp_path)
    assert store.load("cases", folder=tmp_path)[0] == s
    # a file written before the fields existed has none of them and reads as primary
    text = dumps(dataclasses.replace(PLAN, ss_alt=(), ss_alt_cut=None))
    for gone in (',\n    "ss_alt": []', ',\n    "ss_alt_cut": null', ',\n    "ss_case": "primary"'):
        assert gone in text
        text = text.replace(gone, "")
    old = loads(text)[0]
    assert old.ss_case == "primary" and old.ss_alt == ()
