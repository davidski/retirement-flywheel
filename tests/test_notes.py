"""Engine warnings in plain words (flywheel/app/notes.py) and on every screen that lists them (SPEC 9.4, 11.1)."""

from decimal import Decimal as D

import pytest

from flywheel.app import form, notes
from flywheel.engine.warn import Warn


def w(kind, year, **data):
    return Warn(f"{year}: {kind}", kind, year, data)


# kind, figures, the run's phrase, the year's note
CASES = [
    ("wd_cap", dict(account="IRA 1", take=D(100), want=D(900)), "the scheduled withdrawal from the IRA 1 is cut to what it holds",
     "$900 was scheduled to withdraw from the IRA 1, but only $100 is available at that point in the year, so that is withdrawn."),
    ("conv_cap", dict(account="IRA 1", take=D(100), want=D(900)), "the conversion is cut to what the IRA 1 holds",
     "$900 was set to convert from the IRA 1, but only $100 is available, so that is converted."),
    ("conv_cap", dict(account="IRA 1", take=D(0), want=D(40000)), "the conversion is cut to what the IRA 1 holds",
     "$40,000 was set to convert from the IRA 1, but it is empty, so nothing is converted."),
    ("cwd_cap", dict(account="Roth 1", take=D(50), want=D(60)), "the withdrawal from Roth 1 is cut to what it holds after the conversion",
     "$60 was set to withdraw from the Roth 1, but it holds $50 after this year's conversion, so that is withdrawn."),
    ("cwd_cap", dict(account="Roth 1", take=D(0), want=D(60)), "the withdrawal from Roth 1 is cut to what it holds after the conversion",
     "$60 was set to withdraw from the Roth 1, but it is empty after this year's conversion, so nothing is withdrawn."),
    ("wd_cap", dict(account="IRA 1", take=D(0), want=D(900)), "the scheduled withdrawal from the IRA 1 is cut to what it holds",
     "$900 was scheduled to withdraw from the IRA 1, but it is empty at that point in the year, so nothing is withdrawn."),
    ("qcd_cap", dict(source="IRA 1", take=D(0), want=D(5000), limit=D(111000), bound="balance"), "the QCD from the IRA 1 is cut to what is allowed",
     "$5,000 was set as a QCD from the IRA 1, but none can be paid: the IRA 1 is empty."),
    ("qcd_cap", dict(source="IRA 1", take=D(0), want=D(5000), limit=D(0), bound="limit"), "the QCD from the IRA 1 is cut to what is allowed",
     "$5,000 was set as a QCD from the IRA 1, but none can be paid: the owner's annual QCD limit is $0, less any QCDs already paid this year."),
    ("qcd_early", dict(source="IRA 1", age=69, eligible=D("70.5")), "the QCD from the IRA 1 is before the eligible age, so none is paid",
     "A QCD from the IRA 1 is set for this year, but its owner is 69 and QCDs start at 70½, so none is paid."),
    ("qcd_cap", dict(source="IRA 1", take=D(1000), want=D(5000), limit=D(111000), bound="limit"), "the QCD from the IRA 1 is cut to what is allowed",
     "$5,000 was set as a QCD from the IRA 1, but only $1,000 can be paid: the owner's annual QCD limit is $111,000, less any QCDs already paid this year."),
    ("qcd_cap", dict(source="IRA 1", take=D(1000), want=D(5000), limit=D(111000), bound="balance"), "the QCD from the IRA 1 is cut to what is allowed",
     "$5,000 was set as a QCD from the IRA 1, but only $1,000 can be paid: the IRA 1 holds only $1,000 for it."),
    ("roth_early", dict(accounts=("Roth 1",), amount=D(5000)), "Roth 1 is drawn before 59½; tax on Roth earnings is not modeled",
     "$5,000 was withdrawn from Roth 1 in a year that began before its owner reached 59½. Tax and penalty on Roth earnings taken out are not modeled, so they are not counted."),
    ("spia_skipped", dict(price=D(200000), balance=D(150000), funding="taxable"),
     "the annuity purchase is skipped because the account that pays for it holds less than the price",
     "The annuity costs $200,000, but the taxable account holds $150,000 at the start of the year, so it is not bought and pays nothing."),
    ("inherited_deadline", dict(account="Inherited 1", balance=D(42000), deadline=2025), "the inherited IRA Inherited 1 still holds money after its 10-year deadline",
     "The inherited IRA Inherited 1 still holds $42,000 after its 10-year deadline, the end of 2025. That is a missed RMD."),
    ("taxable_min", dict(end=D(1200), minimum=D(20000)), "the taxable account ends below its minimum",
     "The taxable account ends the year at $1,200, below its $20,000 minimum, and automatic withdrawals could not close the gap."),
    ("idle_accounts", dict(accounts=("Roth 1",)), "Roth 1 is not in the withdrawal order, so never drawn automatically",
     "Roth 1 is not in the withdrawal order, so automatic withdrawals never draw from it, although the taxable account is below its minimum."),
    ("idle_accounts", dict(accounts=("Roth 1", "Roth 2")), "Roth 1, Roth 2 are not in the withdrawal order, so never drawn automatically",
     "Roth 1, Roth 2 are not in the withdrawal order, so automatic withdrawals never draw from them, although the taxable account is below its minimum."),
    ("negative", dict(account="Roth 1", balance=D(-5)), "the Roth 1 ends the year negative",
     "The Roth 1 ends the year at -$5. More was taken than it held; check the inputs."),
    ("auto_nonconv", dict(iterations=50), "the automatic withdrawal did not settle",
     "The automatic withdrawal did not settle within 50 passes, so this year's withdrawals, tax, and balances may be slightly off."),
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
    lines, _ = notes.notes(s, [cap(2030, "IRA 1"), cap(2031, "IRA 2"), cap(2032, "IRA 1"), cap(2033, "IRA 1"), cap(2036, "IRA 1")])
    assert [(ln["year"], ln["text"].split(":")[0]) for ln in lines] == [(2030, "2030"), (2031, "2031"), (2032, "2032-2033"), (2036, "2036")]
    assert lines[2]["text"].endswith("holds (2 years)")


def test_a_warning_without_a_year_is_a_line_with_no_row():
    s = form.build(form.DEFAULTS).scenario
    lines, by_year = notes.notes(
        s, ["Plan-wide thing", w("wd_cap", 2030, account="IRA 1", take=D(1), want=D(2)), Warn("x", "no_such_kind", None)]
    )
    assert lines[0] == {"text": "Plan-wide thing", "year": None} and lines[1]["year"] is None and lines[2]["year"] == 2030
    assert by_year.keys() == {2030}
    assert notes.notes(s, ["Plan-wide thing"], notes.CONVERSION_KINDS) == ([], {})  # the conversions tab shows its own kinds only


def test_plan_wide_warnings_have_a_line_and_no_marker():
    s = form.build(form.DEFAULTS).scenario
    lines, by_year = notes.notes(s, ["Something about the whole plan"])
    assert lines == [{"text": "Something about the whole plan", "year": None}] and by_year == {}


def test_every_screen_uses_the_shared_macro():
    from pathlib import Path

    t = Path(__file__).parents[1] / "flywheel/app/templates"
    for f in ("results.html", "_conv_grid.html"):
        text = (t / f).read_text(encoding="utf-8")
        assert '{% from "_warn.html" import lines, marker %}' in text and 'class="wmark"' not in text and "popover id" not in text
