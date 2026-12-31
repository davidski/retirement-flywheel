"""A scheduled federal tax-law change (SPEC 8 step 6): replaced figures, indexing from them, plan and baseline, loading, editor."""

import dataclasses
import json
from decimal import Decimal as D

import pytest

from flywheel.app import form
from flywheel.engine import Account, LawChange, Person, Scenario, Withdrawal, compare, project, year_data
from flywheel.engine.serialize import dumps, loads

CENT = D("0.01")
# Invented sunset: seven rates, six tops a status, new standard deductions, from 2028 (after the last data file, 2027).
LAW = LawChange(
    2028,
    rates=tuple(D(r) for r in ("0.10", "0.15", "0.25", "0.28", "0.33", "0.35", "0.396")),
    tops_single=(D(10000), D(40000), D(90000), D(190000), D(400000), D(410000)),
    tops_mfj=(D(20000), D(80000), D(150000), D(230000), D(400000), D(450000)),
    deduction_single=D(8000),
    deduction_mfj=D(16000),
)
# One person, 60 in 2026 (no 65+ addition, no RMD), taking 60,000 a year from an IRA into a taxable account that earns nothing.
S = Scenario(
    start_year=2026,
    years=5,
    people=(Person(1966),),
    accounts=(Account("IRA 1", "ira", D(2_000_000), D(0), withdrawals=(Withdrawal(D(60000)),)),),
    taxable_balance=D(1_000_000),
    taxable_return=D(0),
    qualified_share=D(0),
    federal_index=D("0.03"),
    round_to=CENT,
)
SUNSET = dataclasses.replace(S, law_change=LAW)


def tax(s, year):
    return next(r.tax for r in project(s).rows if r.year == year)


def test_tax_before_and_after_the_change_year():
    # 2026 and 2027 are reference years: taxable income 60,000 - 16,100 = 43,900 (10% to 12,400, 12% above) and 60,000 - 16,600 = 43,400.
    assert tax(SUNSET, 2026).ordinary_tax == D(1240 + 3780) == tax(S, 2026).ordinary_tax
    assert tax(SUNSET, 2027).ordinary_tax == D(1280 + 3672) == tax(S, 2027).ordinary_tax
    # 2028: standard deduction 8,000, taxable 52,000: 10% of 10,000, 15% of the next 30,000, 25% of the last 12,000
    t = tax(SUNSET, 2028)
    assert (t.deduction, t.taxable_income, t.ordinary_tax) == (D(8000), D(52000), D(1000 + 4500 + 3000))
    assert tax(S, 2028).ordinary_tax != t.ordinary_tax  # without the change: the 2027 figures indexed


def test_figures_after_the_change_index_by_the_federal_rate_from_the_changed_values():
    # 2029: deduction 8,000 x 1.03 = 8,240, to $50 = 8,250; tops 10,300 and 41,200
    t = tax(SUNSET, 2029)
    assert (t.deduction, t.ordinary_tax) == (D(8250), D("1030.00") + D("4635.00") + D("2637.50"))  # 51,750 taxable
    # 2030: deduction 8,250 x 1.03 = 8,497.5, to $50 = 8,500; tops 10,609 and 42,436 (each year from the last rounded)
    t = tax(SUNSET, 2030)
    assert (t.deduction, t.ordinary_tax) == (D(8500), D("1060.90") + D("4774.05") + D("2266.00"))  # 51,500 taxable
    assert year_data(2030, D("0.03"), CENT, LAW)["federal"]["brackets"]["single"][2][0] == D(42436)


def test_a_zero_rate_freezes_the_changed_figures():
    d = year_data(2031, D(0), CENT, LAW)["federal"]
    assert d["standard_deduction"] == {"single": 8000, "mfj": 16000} and d["brackets"]["mfj"][3] == [D(150000), D("0.28")]


def test_the_baseline_uses_the_law_change_too():
    s = dataclasses.replace(SUNSET, accounts=(dataclasses.replace(SUNSET.accounts[0], withdrawals=(Withdrawal(D(60000)),)),))
    c = compare(s)
    assert c.baseline.rows[2].tax.ordinary_tax == D(8500) == c.plan.rows[2].tax.ordinary_tax  # 2028
    assert compare(S).baseline.rows[2].tax.ordinary_tax != D(8500)


def test_the_baseline_differs_from_the_plan_only_by_what_the_plan_changes():
    from flywheel.engine.conversions import Conversions, Schedule

    s = dataclasses.replace(
        SUNSET,
        accounts=SUNSET.accounts + (Account("Conversion Roth", "roth", D(0), D(0)),),
        conversions=Conversions("IRA 1", "Conversion Roth", schedule=Schedule(D(10000), D(0), 62, 62)),
    )
    c = compare(s)
    base, plan = c.baseline.rows[2].tax, c.plan.rows[2].tax  # 2028: 60,000 and 70,000 of ordinary income
    assert base.ordinary_tax == D(8500) and plan.taxable_income == D(62000)
    assert plan.ordinary_tax == D(1000 + 4500 + 25 * 220)  # 25% of 22,000 above 40,000


def test_only_the_replaced_figures_change():
    rates_only = year_data(2028, D("0.03"), CENT, LawChange(2028, rates=LAW.rates))["federal"]
    ref = year_data(2028, D("0.03"), CENT)["federal"]
    assert [lo for lo, _ in rates_only["brackets"]["single"]] == [lo for lo, _ in ref["brackets"]["single"]]  # tops indexed as ever
    assert [r for _, r in rates_only["brackets"]["mfj"]] == list(LAW.rates)
    assert rates_only["standard_deduction"] == ref["standard_deduction"]
    one = year_data(2028, D("0.03"), CENT, LawChange(2028, deduction_single=D(9000)))["federal"]
    assert one["standard_deduction"] == {"single": 9000, "mfj": ref["standard_deduction"]["mfj"]} and one["brackets"] == ref["brackets"]
    assert year_data(2027, D("0.03"), CENT, LAW) == year_data(2027, D("0.03"), CENT)  # before its year: the reference data


def test_a_change_inside_the_data_years_indexes_the_next_data_year():
    law = LawChange(2026, deduction_single=D(8000))
    assert [year_data(y, D("0.03"), CENT, law)["federal"]["standard_deduction"]["single"] for y in (2026, 2027, 2028)] == [8000, 8250, 8500]
    assert year_data(2027, D("0.03"), CENT, law)["federal"]["standard_deduction"]["mfj"] == 33200


@pytest.mark.parametrize(
    "law",
    [
        dataclasses.replace(LAW, year=2025),  # before the plan
        dataclasses.replace(LAW, year=2031),  # after its last year (2030)
        dataclasses.replace(LAW, rates=LAW.rates[:6]),
        dataclasses.replace(LAW, rates=(D(1),) * 7),
        dataclasses.replace(LAW, tops_single=LAW.tops_single[:5]),
        dataclasses.replace(LAW, tops_mfj=(D(20000), D(20000)) + LAW.tops_mfj[2:]),
        dataclasses.replace(LAW, tops_single=(D(0),) + LAW.tops_single[1:]),
        dataclasses.replace(LAW, deduction_mfj=D(-1)),
    ],
)
def test_an_invalid_law_change_is_refused(law):
    with pytest.raises(ValueError):
        dataclasses.replace(S, law_change=law)


def test_files_without_a_law_change_still_load_and_the_law_change_round_trips():
    doc = json.loads(dumps(S))
    assert doc["scenario"].pop("law_change") is None  # a file from before the field
    assert loads(json.dumps(doc))[0] == S
    assert loads(dumps(SUNSET))[0] == SUNSET


# The editor: Setup, Taxes
RATES = ("10", "15", "25", "28", "33", "35", "39.6")
FIELDS = {
    "law_year": "2029",
    **{f"law_r{i}": r for i, r in enumerate(RATES, 1)},
    **{f"law_ts{i}": str(i * 10000) for i in range(1, 7)},
    **{f"law_tm{i}": str(i * 20000) for i in range(1, 7)},
    "law_std_s": "8000",
    "law_std_m": "",
}


def values(**kw):
    return {**form.DEFAULTS, **kw}


def test_no_law_change_by_default():
    assert form.build(form.DEFAULTS).scenario.law_change is None


def test_the_editor_builds_a_law_change_and_opens_it_editable():
    b = form.build(values(**FIELDS))
    assert b.errors == {} and b.scenario.law_change == LawChange(
        2029,
        tuple(D(r) / 100 for r in RATES),
        tuple(D(i * 10000) for i in range(1, 7)),
        tuple(D(i * 20000) for i in range(1, 7)),
        D(8000),
        None,
    )
    v = form.values_of(b.scenario, b.settings)
    assert {k: v[k] for k in FIELDS} == FIELDS
    assert form.build(v).scenario == b.scenario


@pytest.mark.parametrize(
    "keep",
    [
        ("law_std_m",),
        ("law_r1", "law_r2", "law_r3", "law_r4", "law_r5", "law_r6", "law_r7"),
        ("law_ts1", "law_ts2", "law_ts3", "law_ts4", "law_ts5", "law_ts6"),
    ],
)
def test_each_kind_of_figure_can_change_alone(keep):
    only = {"law_year": "2029", **{k: ("5000" if k == "law_std_m" else FIELDS[k]) for k in keep}}
    b = form.build(values(**only))
    assert b.errors == {}
    assert form.build(form.values_of(b.scenario, b.settings)).scenario == b.scenario


def test_a_law_change_alters_the_editors_projection():
    plain, sunset = form.build(form.DEFAULTS), form.build(values(**FIELDS))
    year = lambda b, y: next(r for r in b.cmp.plan.rows if r.year == y).tax
    assert year(plain, 2028) == year(sunset, 2028)
    assert year(plain, 2029).ordinary_tax != year(sunset, 2029).ordinary_tax  # a joint couple: the brackets, not the single deduction
    base = lambda b: sum(r.tax.ordinary_tax for r in b.cmp.baseline.rows if r.year >= 2029)
    assert base(plain) != base(sunset)  # the baseline too


@pytest.mark.parametrize(
    "over, key",
    [
        ({"law_year": ""}, "law_year"),  # figures without a year
        ({"law_year": "2029", **{k: "" for k in FIELDS if k != "law_year"}}, "law_year"),  # a year without figures
        ({"law_year": "soon"}, "law_year"),
        ({"law_year": "2026"}, "law_year"),  # before the plan starts (2027)
        ({"law_year": "2057"}, "law_year"),  # after it ends
        ({"law_r3": ""}, "law_r3"),  # all seven rates or none
        ({"law_r2": "abc"}, "law_r2"),
        ({"law_r2": "100"}, "law_r2"),
        ({"law_r2": "-1"}, "law_r2"),
        ({"law_ts4": ""}, "law_ts4"),
        ({"law_tm2": "5000"}, "law_tm2"),  # not above the bracket before (20,000)
        ({"law_ts1": "0"}, "law_ts1"),
        ({"law_std_s": "-5"}, "law_std_s"),
        ({"law_std_m": "lots"}, "law_std_m"),
    ],
)
def test_law_change_errors_name_the_field(over, key):
    assert key in form.build(values(**{**FIELDS, **over})).errors


def test_a_partial_law_group_says_so_once_and_still_checks_the_values_given():
    blanks = {f"law_r{i}": "" for i in range(2, 8)}
    errors = form.build(values(**{**FIELDS, **blanks, "law_r1": "11"})).errors
    assert [k for k in errors if k.startswith("law_r")] == ["law_r2"] and "Enter all 7, or none" in errors[
        "law_r2"
    ]  # not on all six blanks
    errors = form.build(values(**{**FIELDS, "law_r1": "wrong", "law_ts1": "oops", "law_ts2": ""})).errors
    assert "Enter a number" in errors["law_r1"] and "Enter a number" in errors["law_ts1"]  # bad values are marked on their own cells
    assert "Enter all 6, or none" in errors["law_ts2"] and not any(k in errors for k in ("law_ts3", "law_ts4", "law_tm2"))


def test_the_setup_page_shows_the_law_change_and_keeps_it_through_an_edit_and_a_bad_value(tmp_path):
    from starlette.testclient import TestClient

    from flywheel.app import store
    from flywheel.app.web import create_app

    b = form.build(values(**FIELDS))
    c = TestClient(create_app(tmp_path / "scn"), base_url="http://127.0.0.1:8765")
    store.save("Mine", b.scenario, b.settings, folder=c.app.folder)
    page = c.get("/s/mine/setup").text
    assert "can't be edited here yet" not in page
    for key in FIELDS:
        assert f'name="{key}"' in page, key
    assert 'name="law_r7" value="39.6"' in page
    c.post("/s/mine/edit", data={"_tab": "setup", "law_r7": "x"})
    assert "Enter a number" in c.get("/s/mine/setup").text
    c.post("/s/mine/edit", data={"_tab": "setup", "law_r7": "40"})
    assert c.post("/s/mine/save").status_code in (200, 303)
    assert store.load("Mine", folder=c.app.folder)[0].law_change.rates[-1] == D("0.4")


def test_a_bracket_fill_the_law_change_removes_is_a_field_error_on_the_fill():
    sunset = {k: v for k, v in FIELDS.items() if k in ("law_year", *[f"law_r{i}" for i in range(1, 8)])}
    ok = form.build(values(**sunset, fill="1", fill_kind="bracket", fill_bracket="24"))
    assert (
        "fill_bracket" in ok.errors
        and "2029" in ok.errors["fill_bracket"]
        and "Change in tax law" in ok.errors["fill_bracket"]
        and "has no 24% bracket" in ok.errors["fill_bracket"]
    )
    assert form.build(values(**sunset, fill="1", fill_kind="bracket", fill_bracket="10")).errors == {}  # 10% survives it
    assert form.build(values(fill="1", fill_kind="bracket", fill_bracket="24")).errors == {}  # no law change: as before
    assert form.build(values(**sunset, fill="1", fill_kind="agi", fill_agi="90000", fill_bracket="24")).errors == {}  # hidden: not read


@pytest.mark.parametrize("rate, ok", [("99.99", True), ("99.994", False), ("100", False)])
def test_a_law_change_rate_may_be_up_to_99_99_percent(rate, ok):
    b = form.build(values(**{**FIELDS, "law_r7": rate}))
    assert (b.errors == {}) is ok
    if ok:
        assert b.scenario.law_change.rates[-1] == D("0.9999") and form.build(form.values_of(b.scenario, b.settings)).scenario == b.scenario


def test_the_law_change_section_is_collapsed_until_it_has_values_or_a_message(tmp_path):
    from starlette.testclient import TestClient

    from flywheel.app import store
    from flywheel.app.web import create_app

    c = TestClient(create_app(tmp_path / "scn"), base_url="http://127.0.0.1:8765")
    plain = form.build(form.DEFAULTS)
    store.save("Plain", plain.scenario, plain.settings, folder=c.app.folder)
    page = c.get("/s/plain/setup").text
    assert '<details class="sect" id="s-law">' in page and 'id="sum-law">no change<' in page
    b = form.build(values(**FIELDS))
    store.save("Mine", b.scenario, b.settings, folder=c.app.folder)
    page = c.get("/s/mine/setup").text
    assert '<details class="sect" id="s-law" open>' in page and 'id="sum-law">brackets from 2029<' in page
