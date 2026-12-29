"""Engine warnings in plain words (app/notes.py) and on every screen that lists them (SPEC 9.4, 11.1)."""

from decimal import Decimal as D

import pytest

from app import form, notes
from engine.warn import Warn


def w(kind, year, **data):
    return Warn(f"{year}: {kind}", kind, year, data)


# kind, figures, the run's phrase, the year's note
CASES = [
    ("wd_cap", dict(account="P1 IRA", take=D(100), want=D(900)), "the scheduled withdrawal from the P1 IRA is cut to what it holds",
     "$900 was scheduled to withdraw from the P1 IRA, but only $100 is available at that point in the year, so that is withdrawn."),
    ("qcd_early", dict(source="P1 IRA", age=69, eligible=D("70.5")), "the QCD from the P1 IRA is before the eligible age, so none is paid",
     "A QCD from the P1 IRA is set for this year, but its owner is 69 and QCDs start at 70½, so none is paid."),
    ("qcd_cap", dict(source="P1 IRA", take=D(1000), want=D(5000), limit=D(111000)), "the QCD from the P1 IRA is cut to what is allowed",
     "$5,000 was set as a QCD from the P1 IRA, but only $1,000 can be paid: the annual limit is $111,000, and the IRA must hold the rest."),
    ("spia_skipped", dict(price=D(200000), balance=D(150000), funding="taxable"),
     "the annuity purchase is skipped, because the account that pays for it holds less than the price",
     "The annuity costs $200,000, but the taxable account holds $150,000 at the start of the year, so it is not bought and pays nothing."),
    ("inherited_deadline", dict(account="Inherited 1", balance=D(42000), deadline=2025), "the inherited IRA Inherited 1 still holds money after its 10-year deadline",
     "The inherited IRA Inherited 1 still holds $42,000 after its 10-year deadline, the end of 2025. That is a missed RMD."),
    ("taxable_min", dict(end=D(1200), minimum=D(20000)), "the taxable account ends below its minimum",
     "The taxable account ends the year at $1,200, below its $20,000 minimum, and automatic withdrawals could not close the gap."),
    ("idle_accounts", dict(accounts=("P1 Roth",)), "P1 Roth is not in the withdrawal order, so never drawn automatically",
     "P1 Roth is not in the withdrawal order, so automatic withdrawals never draw from it, although the taxable account is below its minimum."),
    ("idle_accounts", dict(accounts=("P1 Roth", "P2 Roth")), "P1 Roth, P2 Roth are not in the withdrawal order, so never drawn automatically",
     "P1 Roth, P2 Roth are not in the withdrawal order, so automatic withdrawals never draw from them, although the taxable account is below its minimum."),
    ("negative", dict(account="P1 Roth", balance=D(-5)), "the P1 Roth ends the year negative",
     "The P1 Roth ends the year at -$5. More was taken than it held; check the inputs."),
    ("auto_nonconv", dict(iterations=50), "the automatic withdrawal did not settle",
     "The automatic withdrawal did not settle within 50 passes, so this year's withdrawals, tax and balances may be slightly off."),
]  # fmt: skip


@pytest.mark.parametrize("kind, data, phrase, note", CASES)
def test_each_kind_has_a_plain_line_and_a_note_with_figures(kind, data, phrase, note):
    s = form.build(form.DEFAULTS).scenario
    lines, by_year = notes.notes(s, [w(kind, 2030, **data), w(kind, 2031, **data)])
    assert lines == [{"text": f"2030-2031: {phrase} (2 years)", "year": 2030}]
    assert by_year == {2030: [note], 2031: [note]}


def test_a_run_needs_consecutive_years_and_the_same_account():
    s = form.build(form.DEFAULTS).scenario
    cap = lambda y, a: w("wd_cap", y, account=a, take=D(1), want=D(2))
    lines, _ = notes.notes(s, [cap(2030, "P1 IRA"), cap(2031, "P2 IRA"), cap(2032, "P1 IRA"), cap(2033, "P1 IRA"), cap(2036, "P1 IRA")])
    assert [(ln["year"], ln["text"].split(":")[0]) for ln in lines] == [(2030, "2030"), (2031, "2031"), (2032, "2032-2033"), (2036, "2036")]
    assert lines[2]["text"].endswith("holds (2 years)")


def test_a_warning_without_a_year_is_a_line_with_no_row():
    s = form.build(form.DEFAULTS).scenario
    lines, by_year = notes.notes(
        s, ["Plan-wide thing", w("wd_cap", 2030, account="P1 IRA", take=D(1), want=D(2)), Warn("x", "no_such_kind", None)]
    )
    assert lines[0] == {"text": "Plan-wide thing", "year": None} and lines[1]["year"] is None and lines[2]["year"] == 2030
    assert by_year.keys() == {2030}
    assert notes.notes(s, ["Plan-wide thing"], notes.CONVERSION_KINDS) == ([], {})  # the conversions tab shows its own kinds only


# Each engine warning comes with its figures: provoke them in the real plan.
PROVOKE = {
    "wd_cap": dict(wd_p1_ira_1_amount="900000000", wd_p1_ira_1_start="65"),
    "qcd_early": dict(qcd1_source="p1_ira", qcd1_start="60", qcd1_amount="1000", qcd1_years="10"),
    "qcd_cap": dict(qcd1_source="p1_ira", qcd1_start="70", qcd1_amount="900000000", qcd1_years="2"),
    "spia_skipped": dict(spia="1", spia_price="900000000", spia_purchase_age="66", spia_start_age="67", spia_income="1000"),
    "inherited_deadline": dict(inh1_balance="50000", inh1_year="2010", inh1_rule="ten_year"),
    "taxable_min": dict(auto="1", living_expenses="9000000", taxable_minimum="1000"),
}


@pytest.mark.parametrize("kind", PROVOKE)
def test_the_engine_emits_each_kind_with_figures_and_unchanged_text(kind):
    b = form.build({**form.DEFAULTS, **PROVOKE[kind]})
    assert not b.errors and b.cmp, (b.errors, b.problem)
    got = [x for x in b.cmp.plan.warnings if getattr(x, "kind", None) == kind]
    assert got, kind
    assert all(x.startswith(f"{x.year}: ") and isinstance(x.data, dict) and x.data for x in got)
    lines, by_year = notes.notes(b.scenario, b.cmp.plan.warnings)
    assert all(by_year[x.year] for x in got) and lines


def test_plan_wide_warnings_have_a_line_and_no_marker():
    s = form.build(form.DEFAULTS).scenario
    lines, by_year = notes.notes(s, ["Something about the whole plan"])
    assert lines == [{"text": "Something about the whole plan", "year": None}] and by_year == {}


def test_every_screen_uses_the_shared_macro():
    from pathlib import Path

    t = Path(__file__).parents[1] / "app/templates"
    for f in ("results.html", "_conv_grid.html"):
        text = (t / f).read_text()
        assert '{% from "_warn.html" import lines, marker %}' in text and 'class="wmark"' not in text and "popover id" not in text
