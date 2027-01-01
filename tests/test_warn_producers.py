"""Each warning the engine emits is a `Warn` with its kind, year and figures (SPEC 9.4).

Every test runs a real projection that triggers the warning and checks the first emitted one in full, so a producer that
gives a plain string, the wrong kind or year, or the wrong figures fails. Money figures are the example plan's own."""

import dataclasses
from decimal import Decimal as D

import pytest

from flywheel.app import form, notes
from flywheel.engine import project
from flywheel.engine.warn import Warn


def first(warnings, kind):
    found = [w for w in warnings if getattr(w, "kind", None) == kind]
    assert found, f"no {kind} warning among {[str(w) for w in warnings][:5]}"
    assert isinstance(found[0], Warn), type(found[0])
    return found[0]


def built(**over):
    b = form.build({**form.DEFAULTS, **over})
    assert not b.errors and b.cmp, (b.errors, b.problem)
    return b


# kind, form values that trigger it, the first emitted warning's year and figures (the example plan starts 2027; person 1 is 65)
FORM_CASES = [
    ("conv_cap", dict(conv_2027="900000000"), 2027, dict(account="IRA 1", take=D(900000), want=D(900000000))),
    ("fill_capped", dict(conv_mode="none", fill="1", fill_kind="agi", fill_agi="900000000"), 2027, dict(converted=D(900000), source="IRA 1")),
    ("negative", dict(living_expenses="9000000", auto="0"), 2027, dict(account="taxable", balance=D(-8586000))),
    ("wd_cap", dict(wd_p1_ira_1_amount="900000000", wd_p1_ira_1_start="65", conv_mode="none"), 2027, dict(account="IRA 1", take=D(900000), want=D(900000000))),
    ("qcd_early", dict(qcd1_source="p1_ira", qcd1_start="60", qcd1_amount="1000", qcd1_years="10"), 2027, dict(source="IRA 1", age=65, eligible=D("70.5"))),
    ("spia_skipped", dict(spia="1", spia_price="900000000", spia_purchase_age="66", spia_start_age="67", spia_income="1000"), 2028, dict(price=D(900000000), balance=D(337700), funding="taxable")),
    ("inherited_deadline", dict(inh1_balance="50000", inh1_year="2010", inh1_rule="ten_year"), 2027, dict(account="Inherited 1", balance=D(52500), deadline=2020)),
    ("taxable_min", dict(auto="1", living_expenses="9000000", taxable_minimum="1000"), 2027, dict(end=D(-7424000), minimum=D(1000))),
    (  # a QCD stream asking for more than the per-person annual limit
        "qcd_cap",
        dict(qcd1_source="p1_ira", qcd1_start="70", qcd1_amount="900000", qcd1_years="2"),
        2033,
        dict(source="IRA 1", take=D(132000), want=D(900000), limit=D(132000), bound="limit"),
    ),
    (  # the second stream is cut by what the first already used of the same owner's limit
        "qcd_cap",
        dict(qcd1_source="p1_ira", qcd1_start="70", qcd1_amount="70000", qcd1_years="2", qcd2_source="p1_ira", qcd2_start="70", qcd2_amount="70000", qcd2_years="2"),
        2033,
        dict(source="IRA 1", take=D(62000), want=D(70000), limit=D(132000), bound="limit"),
    ),
    (  # an IRA with less than the QCD, well under the limit
        "qcd_cap",
        dict(p1_ira="3000", conv_mode="none", qcd1_source="p1_ira", qcd1_start="70", qcd1_amount="5000", qcd1_years="2"),
        2033,
        dict(source="IRA 1", take=D(4200), want=D(5000), limit=D(132000), bound="balance"),
    ),
]  # fmt: skip


@pytest.mark.parametrize("kind, over, year, data", FORM_CASES, ids=[f"{c[0]}-{i}" for i, c in enumerate(FORM_CASES)])
def test_the_engine_emits_the_warning_with_its_year_and_figures(kind, over, year, data):
    w = first(built(**over).cmp.plan.warnings, kind)
    assert (w.year, dict(w.data)) == (year, data)
    assert str(w).startswith(f"{year}: ")  # the text still leads with the year


def test_a_conversion_capped_at_the_ira_also_keeps_its_text():
    w = first(built(conv_2027="900000000").cmp.plan.warnings, "conv_cap")
    assert w == "2027: conversion from IRA 1 capped at 900000 (wanted 900000000)"


def test_an_account_outside_the_withdrawal_order_is_named():
    s = built().scenario
    s = dataclasses.replace(s, withdrawal_order=("IRA 1",), auto_withdrawals=True, living_expenses=D(9000000), taxable_minimum=D(1000))
    w = first(project(s).warnings, "idle_accounts")
    assert (w.year, dict(w.data)) == (2027, dict(accounts=("Roth 1", "IRA 2", "Roth 2")))


def test_a_solve_that_does_not_settle_is_reported_with_its_pass_limit(monkeypatch):
    """Not reachable with realistic inputs: the solve settles in a few passes. Allowing a single pass runs the real
    producer, which fires when the first pass has not settled."""
    monkeypatch.setattr("flywheel.engine.core.MAX_ITER", 1)
    w = first(built(auto="1", taxable_minimum="1000000").cmp.plan.warnings, "auto_nonconv")
    assert (w.year, dict(w.data)) == (2027, dict(iterations=1))


def test_a_withdrawal_alternating_between_two_rounded_amounts_settles_at_the_larger():
    """With $100 rounding, the example couple five years younger has years (2035, 2043) whose solve alternates between
    two amounts. It settles at the larger one, so the year ends at or above the cash minimum, with no warning."""
    b = built(auto="1", p1_birth="1967", p2_birth="1969")
    assert not [w for w in b.cmp.plan.warnings if w.kind in ("auto_nonconv", "taxable_min")]
    rows = {row.year: row for row in b.cmp.plan.rows}
    assert all(rows[y].end["taxable"] >= b.scenario.taxable_minimum for y in (2035, 2043))


@pytest.mark.parametrize("kind, over, year, data", FORM_CASES, ids=[f"{c[0]}-{i}" for i, c in enumerate(FORM_CASES)])
def test_each_real_warning_is_worded_for_its_year(kind, over, year, data):
    b = built(**over)
    lines, by_year = notes.notes(b.scenario, b.cmp.plan.warnings)
    raw = str(first(b.cmp.plan.warnings, kind))
    assert by_year[year] and raw not in by_year[year] and not by_year[year][0].startswith(f"{year}:")  # reworded, not the engine's text
    assert lines
