"""The cash lines of the summary strip (SPEC 11.1): taxable negative, out of money, taxable below its minimum."""

import dataclasses
from decimal import Decimal as D

from flywheel.app import form, store
from flywheel.app.views import cash_flags
from flywheel.engine import Account, Person, Scenario, compare

# One person, no growth, no conversions, so the plan and its baseline match. The first plan year is 2026.
BASE = Scenario(
    start_year=2026,
    years=5,
    people=(Person(1966),),
    accounts=(Account("ira", "ira", D(500000), D(0)),),
    taxable_balance=D(0),
    taxable_return=D(0),
    qualified_share=D(0),
    round_to=D("0.01"),
)


def line(case, level, years, text):
    return {"case": case, "level": level, "year": int(years[:4]), "years": years, "text": text}


def test_a_plan_with_enough_cash_has_no_line():
    assert cash_flags(compare(dataclasses.replace(BASE, living_expenses=D(10000), auto_withdrawals=True))) == []


def test_taxable_short_years_before_running_out_shows_both_lines():
    # automatic withdrawals off: spending comes out of an empty taxable account from 2026,
    # while the 500,000 IRA keeps the total above 0 until 2028
    s = dataclasses.replace(BASE, living_expenses=D(200000))
    assert cash_flags(compare(s)) == [
        line("Plan and baseline", "short", "2026-2030", "taxable account negative"),
        line("Plan and baseline", "short", "2028-2030", "out of money"),
    ]


def test_running_out_in_the_first_short_year_shows_only_that():
    s = dataclasses.replace(BASE, accounts=(Account("ira", "ira", D(10000), D(0)),), living_expenses=D(80000))
    assert cash_flags(compare(s)) == [line("Plan and baseline", "short", "2026-2030", "out of money")]


def test_taxable_below_its_minimum_is_a_caution():
    # 2027: automatic withdrawals empty the 50,000 IRA and leave taxable at 68,266.66, under the 80,000 minimum but positive
    s = dataclasses.replace(
        BASE,
        years=2,
        accounts=(Account("ira", "ira", D(50000), D(0)),),
        taxable_balance=D(100000),
        living_expenses=D(40000),
        auto_withdrawals=True,
        taxable_minimum=D(80000),
    )
    assert cash_flags(compare(s)) == [line("Plan and baseline", "low", "2027", "taxable account below its minimum")]


def example(**changes):
    """The app's example couple (with Roth conversions) with some inputs changed."""
    b = form.build({**form.DEFAULTS, **changes})
    assert not b.errors, b.errors
    return b


def test_plan_and_baseline_keep_their_own_lines_when_they_differ():
    # the conversions' tax comes out of taxable, so the plan goes short a year sooner; the baseline recovers after 2050
    b = example(living_expenses="120000", auto="0")
    assert cash_flags(b.cmp) == [
        line("Plan", "short", "2031-2056", "taxable account negative"),
        line("Baseline", "short", "2032-2050", "taxable account negative"),
    ]


def test_the_line_is_on_every_tab_and_survives_an_edit(tmp_path):
    from starlette.testclient import TestClient

    from flywheel.app.web import create_app

    c = TestClient(create_app(tmp_path / "scn"), base_url="http://127.0.0.1:8765")
    b = example(living_expenses="120000", auto="0")
    store.save("Short", b.scenario, b.settings, folder=c.app.folder)
    for tab in ("setup", "results"):
        page = c.get(f"/s/short/{tab}").text
        assert 'href="/s/short/results#yr-2031">2031-2056</a>' in page, tab
        assert "Baseline: taxable account negative in 2032-2050" in page, tab
    edited = c.post("/s/short/edit", data={"_tab": "setup", "living_expenses": "200000"}).text
    assert 'id="strip"' in edited and "out of money in" in edited
