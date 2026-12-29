"""Milestone 9: the editor shows what an RPM import fills (contributions, steps, temporary expenses, state tax, itemized
deduction, Social Security COLA and months, federal indexing, inherited IRA RMD age and schedule). Every value is invented."""

from dataclasses import replace
from decimal import Decimal as D

import pytest
from starlette.testclient import TestClient

from app import form, rpm, store
from app.web import create_app
from engine import StateRules
from engine.inherited import DEFAULT_SCHEDULE
from engine.serialize import dumps, loads
from tests.test_rpm_import import CELLS

# the base synthetic couple plus every input milestone 9 adds, on the v27 Setup map
RICH = {
    **CELLS,
    "E199": 6000,  # contributions: IRA 1, IRA 2, Roth 1
    "F199": 0.02,
    "G199": 66,
    "H199": 68,
    "E200": 3000,
    "E201": 1500,
    "G201": 67,
    "G173": 75,  # an expense step, a temporary expense and an itemized deduction
    "H173": -0.2,
    "E177": 8000,
    "F177": 66,
    "G177": 70,
    "E267": 20000,
    "E268": 0.01,
    "E269": 78,
    "E281": "bracket",  # state brackets, with the state's own base, deduction, exemption and escalation
    "E299": 0.03,
    "F299": 15000,
    "E300": 0.05,
    "F300": 60000,
    "E301": 0.07,
    "E295": "i",
    "E297": 1200,
    "E291": 0.015,
    "E286": "y",
    "E287": 0.5,
    "E289": 1,
    "J127": 9,  # Social Security's first-year months and its own COLA (E129 is 2% in CELLS)
    "J128": 6,
    "E241": "y",  # an inherited IRA with its own first RMD age
    "E243": 80000,
    "E244": 64,
    "E245": "s",
    "E48": 70,
}
SCHEDULE = tuple(D(x) for x in ("0.05", "0.05", "0.1", "0.1", "0.1", "0.1", "0.1", "0.15", "0.15", "0.1"))


def imported():
    s, settings, _ = rpm.scenario(RICH.get, federal_index=0.032, schedule=SCHEDULE)
    return s, settings


def test_an_imported_workbook_round_trips_through_the_editor():
    s, settings = imported()
    assert s.accounts[0].contribution and s.steps and s.temporary_expenses and s.itemized and len(s.states[0].brackets) == 3
    assert s.federal_index == D("0.032") and s.ss[0].first_months == 9 and s.ss[0].cola == D("0.02")
    inh = next(a for a in s.accounts if a.inherited).inherited
    assert (inh.first_rmd_age, inh.schedule) == (70, SCHEDULE)
    v = form.values_of(s, settings)  # not read-only
    b = form.build(v)
    assert not b.errors and not b.problem
    assert (b.scenario, b.settings) == (s, settings)
    assert form.values_of(b.scenario, b.settings) == v  # and the values are stable
    assert loads(dumps(b.scenario, b.settings)) == (s, settings)  # saved and reloaded


def test_the_editor_form_posts_an_imported_scenario_back_unchanged(tmp_path):
    s, settings = imported()
    c = TestClient(create_app(tmp_path / "scn"), base_url="http://127.0.0.1:8765")
    store.save("Imported", s, settings, folder=c.app.folder)
    page = c.get("/s/imported/setup")
    assert page.status_code == 200 and "can't be edited here yet" not in page.text
    for key in (
        "ctb_p1_ira_amount",
        "step1_age",
        "temp1_end",
        "sb3_rate",
        "state_inc_ss",
        "ss_cola",
        "ssp1_months",
        "itemized",
        "fed_index",
        "inh1_s10",
    ):
        assert f'name="{key}"' in page.text, key
    c.post("/s/imported/edit", data={"_tab": "setup", "years": str(s.years)})  # an edit that changes nothing
    assert c.post("/s/imported/save").status_code in (200, 303)
    assert store.load("Imported", folder=c.app.folder) == (s, settings)


def test_older_files_open_unchanged():
    """A flat state on AGI, a COLA and indexing equal to inflation: how every file saved before milestone 9 looks."""
    b = form.build(form.DEFAULTS)
    old = replace(b.scenario, states=(StateRules("State", flat_rate=D("0.04"), flat_base="agi"),))
    v = form.values_of(old, b.settings)
    assert (v["state_method"], v["state_rate"], v["state_base"], v["ss_cola"], v["fed_index"], v["state_escalation"]) == (
        "flat",
        "4",
        "agi",
        "",
        "",
        "0",  # the old form's escalation
    )
    assert form.build(v).scenario == old
    none = form.values_of(replace(b.scenario, states=()), b.settings)
    assert none["state_method"] == "none" and form.build(none).scenario.states == ()


@pytest.mark.parametrize(
    "over",
    [
        dict(
            ctb_p1_ira_amount="5000",
            ctb_p1_ira_change="2",
            ctb_p1_ira_start="60",
            ctb_p1_ira_end="66",
            ctb_p2_roth_amount="0",
            ctb_p2_roth_start="65",
        ),
        dict(step1_age="70", step1_pct="-15", step2_age="80", step2_pct="10"),
        dict(temp1_amount="12000", temp1_start="2030", temp1_end="2032", temp2_amount="500", temp2_start="2040", temp2_end="2040"),
        dict(itemized="30000", itemized_change="2", itemized_end="2040"),
        dict(itemized="30000", state_method="flat", state_deduction="itemized"),
        dict(fed_index="3.2", ss_cola="1.5", ssp1_months="7", ssa2_months="3"),
        dict(state_method="none"),
        dict(state_method="flat", state_rate="5", state_base="taxable", state_std="4000", state_exempt="900", state_escalation="0"),
        dict(
            state_method="brackets",
            sb1_rate="2",
            sb2_lo="10000",
            sb2_rate="4.5",
            sb3_lo="40000",
            sb3_rate="9.3",
            state_std="5000",
            state_escalation="2",
        ),
        dict(state_method="brackets", state_same="0", sb1_rate="2", sm1_rate="1", sm2_lo="20000", sm2_rate="4"),
        dict(state_inc_ss="0", state_inc_ira="50", state_inc_exempt_interest="100", state_inc_pension2="25"),
        dict(inh1_balance="50000", inh1_rule="stretch", inh1_first="72", **{f"inh1_s{j}": "10" for j in range(1, 11)}),
        dict(inh2_balance="50000", inh2_year="2020", inh2_first="0"),
    ],
)
def test_new_fields_round_trip(over):
    b = form.build(form.DEFAULTS | over)
    assert not b.errors and not b.problem, (b.errors, b.problem)
    v = form.values_of(b.scenario, b.settings)
    again = form.build(v)
    assert (again.scenario, again.settings) == (b.scenario, b.settings)
    assert form.values_of(again.scenario, again.settings) == v


def test_new_fields_build_the_engine_inputs():
    s = form.build(
        form.DEFAULTS
        | dict(
            ctb_p2_roth_amount="2000",
            step1_age="70",
            step1_pct="-10",
            temp1_amount="900",
            temp1_start="2030",
            temp1_end="2031",
            itemized="25000",
            itemized_end="2035",
            fed_index="3",
            ss_cola="1",
            ssp1_months="8",
            state_method="brackets",
            sb1_rate="3",
            sb2_lo="20000",
            sb2_rate="6",
            state_deduction="itemized",
            state_inc_ss="0",
        )
    ).scenario
    assert s.accounts[3].contribution.amount == 2000 and s.steps == ((70, D("-0.1")),)
    assert [(e.amount, e.start_year, e.end_year) for e in s.temporary_expenses] == [(900, 2030, 2031)]
    assert (s.itemized, s.itemized_end_year, s.federal_index) == (25000, 2035, D("0.03"))
    assert (s.ss[0].cola, s.ss[0].first_months, s.ss[1].first_months) == (D("0.01"), 8, 12)
    st = s.states[0]
    assert st.brackets == ((0, D("0.03")), (20000, D("0.06"))) and st.brackets_mfj is None and st.deduction == "itemized"
    assert st.escalation == s.inflation and dict(st.include) == {"ss": 0}  # a blank escalation follows inflation


def test_a_bracket_row_with_bounds_out_of_order_shows_the_error_on_that_row():
    b = form.build(form.DEFAULTS | dict(state_method="brackets", sb1_rate="2", sb2_lo="30000", sb2_rate="4", sb3_lo="20000", sb3_rate="6"))
    assert b.errors == {"sb3_lo": "Must be above the row before"}


def test_a_bracket_row_with_one_field_filled_is_an_error_and_an_empty_row_is_ignored():
    b = form.build(form.DEFAULTS | dict(state_method="brackets", sb1_rate="2", sb2_lo="30000", sb3_rate="6", sb4_lo="", sb4_rate=""))
    assert set(b.errors) == {"sb2_rate", "sb3_lo"}
    assert form.build(form.DEFAULTS | dict(state_method="brackets", sb1_rate="")).errors.keys() == {"sb1_rate"}  # the first row is needed


def test_hidden_state_fields_do_not_block_the_plan():
    junk = dict(sb2_lo="x", sb2_rate="", sm1_rate="abc", state_rate="4")
    assert not form.build(form.DEFAULTS | junk | dict(state_method="flat")).errors  # brackets hidden
    assert not form.build(form.DEFAULTS | junk | dict(state_method="none", state_rate="x")).errors
    assert "state_rate" in form.build(form.DEFAULTS | dict(state_rate="x")).errors  # shown under a flat rate


def test_other_field_errors_name_the_input():
    for over, key in (
        (dict(step1_age="70"), "step1_pct"),
        (dict(temp1_amount="5", temp1_start="2031", temp1_end="2030"), "temp1_end"),
        (dict(temp1_amount="5", temp1_start="2031"), "temp1_end"),
        (dict(ctb_p1_ira_amount="5", ctb_p1_ira_start="70", ctb_p1_ira_end="60"), "ctb_p1_ira_end"),
        (dict(itemized_end="2020"), "itemized_end"),
        (dict(ssp1_months="13"), "ssp1_months"),
        (dict(inh1_balance="9", inh1_s3="10"), "inh1_s1"),  # a partly filled schedule
        (dict(inh1_balance="9", inh1_s1="101", **{f"inh1_s{j}": "1" for j in range(2, 11)}), "inh1_s1"),
    ):
        assert key in form.build(form.DEFAULTS | over).errors, (over, key)


def test_a_conversion_target_roth_takes_no_contribution():
    assert "ctb_p1_roth_amount" in form.build(form.DEFAULTS | dict(ctb_p1_roth_amount="2000")).errors  # Roth 1 is the default target
    assert not form.build(form.DEFAULTS | dict(ctb_p1_roth_amount="2000", conv_target="conv")).errors


def test_a_blank_schedule_is_the_default_one():
    s = form.build(form.DEFAULTS | dict(inh1_balance="50000")).scenario
    assert next(a for a in s.accounts if a.inherited).inherited.schedule == DEFAULT_SCHEDULE
