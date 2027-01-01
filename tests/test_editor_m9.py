"""Milestone 9: the editor shows what an RPM import fills (contributions, steps, temporary expenses, state tax, itemized
deduction, Social Security COLA and birth months, federal indexing, inherited IRA RMD age and schedule). Every value is invented."""

import json
import re
from dataclasses import replace
from decimal import Decimal as D

import pytest
from starlette.testclient import TestClient

from flywheel.app import form, rpm, store
from flywheel.app.web import create_app
from flywheel.engine import Expense, StateRules
from flywheel.engine.inherited import DEFAULT_SCHEDULE
from flywheel.engine.serialize import dumps, loads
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
    assert s.federal_index == D("0.032") and s.people[0].birth_month == 4 and s.people[1].birth_month == 7 and s.ss[0].cola == D("0.02")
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
        "ssp1_cola",
        "p1_birth_month",
        "itemized",
        "fed_index",
        "inh1_s10",
    ):
        assert f'name="{key}"' in page.text, key
    c.post("/s/imported/edit", data={"_tab": "setup", "years": str(s.years)})  # an edit that changes nothing
    assert c.post("/s/imported/save").status_code in (200, 204, 303)
    assert store.load("Imported", folder=c.app.folder) == (s, settings)


def test_older_files_open_unchanged():
    """A flat state on AGI with every indexing rate unset: each follows inflation and shows blank."""
    b = form.build(form.DEFAULTS)
    old = replace(b.scenario, states=(StateRules("State", flat_rate=D("0.04"), flat_base="agi"),))
    v = form.values_of(old, b.settings)
    assert (v["state_method"], v["state_rate"], v["state_base"], v["ssp1_cola"], v["fed_index"], v["state_escalation"]) == (
        "flat",
        "4",
        "agi",
        "",
        "",
        "",  # an unset escalation now follows inflation, like the COLA and indexing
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
        dict(fed_index="3.2", ssp1_cola="1.5", p1_birth_month="7", ssa2_age="66y 3m"),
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
            ssp1_cola="1",
            p1_birth_month="5",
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
    assert (s.ss[0].cola, s.people[0].birth_month, s.people[1].birth_month) == (D("0.01"), 5, 1)
    st = s.states[0]
    assert st.brackets == ((0, D("0.03")), (20000, D("0.06"))) and st.brackets_mfj is None and st.deduction == "itemized"
    assert st.escalation == s.inflation and dict(st.include) == {"ss": 0}  # a blank escalation follows inflation


def test_a_bracket_row_with_bounds_out_of_order_shows_the_error_on_that_row():
    b = form.build(form.DEFAULTS | dict(state_method="brackets", sb1_rate="2", sb2_lo="30000", sb2_rate="4", sb3_lo="20000", sb3_rate="6"))
    assert b.errors == {"sb3_lo": "Must be above the previous row"}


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
        (dict(ssp1_age="70y 1m"), "ssp1_age"),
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


# ---- the rest of milestone 9: a second state, Social Security extras, and tables that grow ---------------------------

RICH2 = {
    **RICH,
    "H283": 70,  # a move at age 70 (2035) to a bracketed state of its own
    "G299": 0.04,
    "H299": 20000,
    "G300": 0.06,
    "G286": "y",
    "G291": 0.02,
    "G296": 5000,
    "G297": 1000,
    "F127": 66,  # person 1's own FRA (792 months) and an extra benefit from 68 to 80
    "E132": 3000,
    "G132": 68,
    "H132": 80,
}


def imported2():
    s, settings, flags = rpm.scenario(RICH2.get, federal_index=0.032, schedule=SCHEDULE)
    assert not any("H283" in str(f) for f in flags)  # the move is imported now
    return s, settings


def test_a_two_state_import_with_social_security_extras_round_trips_through_the_editor():
    s, settings = imported2()
    assert [r.name for r in s.states] == ["State", "State 2"] and s.state_move_year == 2035
    assert s.states[1].brackets == ((0, D("0.04")), (20000, D("0.06")))
    assert (s.ss[0].fra_months, s.ss[0].extra, s.ss[0].extra_start, s.ss[0].extra_end) == (792, 3000, 68, 80)
    v = form.values_of(s, settings)  # not read-only
    assert (v["state_move_year"], v["m_state_method"], v["ssp1_fra"], v["ssp1_extra"], v["ssp1_extra_to"]) == (
        "2035",
        "brackets",
        "66y 0m",
        "3000",
        "80",
    )
    b = form.build(v)
    assert not b.errors and not b.problem and (b.scenario, b.settings) == (s, settings)
    assert form.values_of(b.scenario, b.settings) == v
    assert loads(dumps(b.scenario, b.settings)) == (s, settings)


def test_the_results_panel_names_the_state_method_and_year_detail_the_state(tmp_path):
    s, settings = imported2()
    c = TestClient(create_app(tmp_path / "scn"), base_url="http://127.0.0.1:8765")
    store.save("Imported", s, settings, folder=c.app.folder)
    assert "can't be edited here yet" not in c.get("/s/imported/setup").text
    results = c.get("/s/imported/results").text
    assert (
        "brackets, with a top rate of 7% from $60,000" in results and "from 2035, brackets, with a top rate of 6% from $20,000" in results
    )
    row = lambda y: re.search(r"<th scope=\"row\">State</th><td>([^<]*)</td>", c.get(f"/s/imported/detail?y={y}").text)[1]
    assert (row(2034), row(2035)) == ("State", "State 2")
    one = form.build(form.DEFAULTS)  # a plan with no move names no state per year
    store.save("One", one.scenario, one.settings, folder=c.app.folder)
    assert '<th scope="row">State</th>' not in c.get("/s/one/detail").text


def test_a_flat_rate_is_named_on_results_and_a_second_flat_state_round_trips(tmp_path):
    over = dict(state_move_year="2035", m_state_method="flat", m_state_rate="0", m_state_base="taxable", m_state_inc_ss="0")
    b = form.build(form.DEFAULTS | over)
    assert not b.errors and [r.flat_rate for r in b.scenario.states] == [D("0.04"), D(0)] and b.scenario.state_move_year == 2035
    v = form.values_of(b.scenario, b.settings)
    assert v["m_state_base"] == "taxable" and v["m_state_inc_ss"] == "0" and form.build(v).scenario == b.scenario
    c = TestClient(create_app(tmp_path / "scn"), base_url="http://127.0.0.1:8765")
    store.save("Moves", b.scenario, b.settings, folder=c.app.folder)
    assert "a flat 4% of state AGI; from 2035, a flat 0% of state taxable income." in c.get("/s/moves/results").text


def test_the_move_year_and_second_state_are_checked_where_they_are_entered():
    assert form.build(form.DEFAULTS | dict(state_move_year="2020")).errors == {"state_move_year": "The move is before the start year"}
    assert "state_move_year" in form.build(form.DEFAULTS | dict(state_method="none", state_move_year="2035")).errors
    assert "state_move_year" in form.build(form.DEFAULTS | dict(state_move_year="soon")).errors
    bad = dict(
        state_move_year="2035",
        m_state_method="brackets",
        m_sb1_rate="2",
        m_sb2_lo="30000",
        m_sb2_rate="4",
        m_sb3_lo="20000",
        m_sb3_rate="6",
    )
    assert form.build(form.DEFAULTS | bad).errors == {"m_sb3_lo": "Must be above the previous row"}
    assert not form.build(form.DEFAULTS | bad | dict(state_move_year="")).errors  # no move: the second state is hidden and not read
    assert form.build(form.DEFAULTS).scenario.states[0].name == "State" and form.build(form.DEFAULTS).scenario.state_move_year is None


SS_OVER = dict(
    ssp1_cola="1.5",
    ssp1_fra="798",
    ssp1_extra="2400",
    ssp1_extra_from="66",
    ssp1_extra_to="75",
    ssp2_cola="0",
    ssa1_extra="500",
    ssa2_fra="804",
    ssa2_age="66y 6m",
)


def test_social_security_cola_fra_and_extra_benefit_round_trip_per_person():
    b = form.build(form.DEFAULTS | SS_OVER)
    assert not b.errors and not b.problem, (b.errors, b.problem)
    p1, p2 = b.scenario.ss
    assert (p1.cola, p1.fra_months, p1.extra, p1.extra_start, p1.extra_end) == (D("0.015"), 798, 2400, 66, 75)
    assert (p2.cola, p2.fra_months, p2.extra_end) == (0, None, None)  # a COLA of 0 is a COLA; blank follows inflation
    assert (
        b.scenario.ss_alt[1].fra_months == 804
        and (b.scenario.ss_alt[1].claim_age, b.scenario.ss_alt[1].claim_months) == (66, 6)
        and b.scenario.ss_alt[0].extra == 500
        and b.scenario.ss[1].cola != b.scenario.ss[0].cola
    )
    v = form.values_of(b.scenario, b.settings)
    assert (v["ssp1_cola"], v["ssp2_cola"], v["ssa1_cola"], v["ssp1_extra_from"], v["ssp2_extra_to"]) == ("1.5", "0", "", "66", "")
    again = form.build(v)
    assert (again.scenario, again.settings) == (b.scenario, b.settings) and form.values_of(again.scenario, again.settings) == v


@pytest.mark.parametrize(
    "over,key",
    [
        (dict(ssp1_fra="743"), "ssp1_fra"),
        (dict(ssp1_fra="805"), "ssp1_fra"),
        (dict(ssp1_cola="60"), "ssp1_cola"),
        (dict(ssa2_extra="-1"), "ssa2_extra"),
        (dict(ssp1_extra="100", ssp1_extra_from="70", ssp1_extra_to="65"), "ssp1_extra_to"),
    ],
)
def test_social_security_extras_name_the_input_that_is_wrong(over, key):
    assert key in form.build(form.DEFAULTS | over).errors


def test_lists_longer_than_the_starting_rows_stay_editable():
    steps = tuple((60 + i, D("0.01")) for i in range(form.STEP_SLOTS + 2))
    temps = tuple(Expense(D(100 + i), 2030 + i, 2031 + i) for i in range(form.TEMP_SLOTS + 2))
    base = form.build(form.DEFAULTS)
    tax = StateRules("State", brackets=tuple((D(1000 * i), D(i + 1) / 100) for i in range(form.BRACKET_ROWS + 2)))
    s = replace(base.scenario, steps=steps, temporary_expenses=temps, states=(tax,))
    v = form.values_of(s, base.settings)  # not read-only
    assert form.rows(v, "step") == 6 and form.rows(v, "temp") == 6 and form.rows(v, "sb") == 14 and form.rows(v, "sm") == 12
    b = form.build(v)
    assert not b.errors and b.scenario == s and form.values_of(b.scenario, b.settings) == v
    assert form.build(v | {"step6_pct": ""}).errors.keys() == {"step6_pct"}  # the new rows are read like the first ones


def test_add_row_grows_one_table_up_to_a_limit():
    v = dict(form.DEFAULTS)
    assert form.add_row(v, "step") == "step5_age" and form.rows(v, "step") == 5 and form.rows(v, "temp") == form.TEMP_SLOTS
    assert form.add_row(v, "m_sb") == "m_sb13_lo" and form.rows(v, "m_sb") == 13 and form.rows(v, "sb") == form.BRACKET_ROWS
    assert not form.build(v).errors  # a blank row is left out
    while form.add_row(v, "temp"):
        pass
    assert form.rows(v, "temp") == form.MAX_ROWS
    assert form.accepts("step9_age") and form.accepts("m_sm14_rate") and form.accepts("temp40_end")
    assert not any(form.accepts(k) for k in ("step41_age", "step9_amount", "temp0_end", "xx3_lo", "m_step3_age", "step_age"))


def test_the_add_row_button_adds_a_row_to_the_page(tmp_path):
    s, settings = imported()
    c = TestClient(create_app(tmp_path / "scn"), base_url="http://127.0.0.1:8765")
    store.save("Imported", s, settings, folder=c.app.folder)
    page = c.get("/s/imported/setup").text
    assert 'name="step5_age"' not in page and 'hx-post="/s/imported/addrow?add=step"' in page
    r = c.post("/s/imported/addrow?add=step", data={})
    assert r.headers["HX-Redirect"] == "/s/imported/setup#f-step5_age"
    assert not c.app.drafts["Imported"].dirty  # a blank row is not an unsaved change
    page = c.get("/s/imported/setup").text
    assert 'name="step5_age"' in page and 'name="step6_age"' not in page and 'name="temp5_end"' not in page
    assert c.post("/s/imported/addrow?add=nope").status_code == 422 and c.post("/s/imported/addrow").status_code == 422
    # a value typed into the new row is read, and saves with the scenario
    c.post("/s/imported/edit", data={"_tab": "setup", "step5_age": "85", "step5_pct": "-10"})
    assert c.post("/s/imported/save").status_code in (200, 204, 303)
    assert store.load("Imported", folder=c.app.folder)[0].steps[-1] == (85, D("-0.1"))


def test_remove_row_moves_later_rows_up_and_never_goes_below_the_start():
    v = dict(form.DEFAULTS) | {"step1_age": "70", "step2_age": "75", "step3_age": "80", "step4_age": "85"}
    form.add_row(v, "step")
    v["step5_age"] = "90"
    assert form.remove_row(v, "step", 2) and form.rows(v, "step") == 5 - 1
    assert [v[f"step{i}_age"] for i in range(1, 5)] == ["70", "80", "85", "90"] and "step5_age" not in v
    assert form.remove_row(v, "step", 1) and form.rows(v, "step") == form.STEP_SLOTS  # at the start: the last row is cleared
    assert [v[f"step{i}_age"] for i in range(1, 5)] == ["80", "85", "90", ""]
    assert not form.remove_row(v, "step", 5) and not form.remove_row(v, "step", 0)
    v["sb2_lo"] = "10000"
    form.remove_row(v, "sb", 1)
    assert v["sb1_lo"] == "0"  # the first bracket still starts at 0


def test_remove_is_offered_only_where_it_changes_the_table():
    v = dict(form.DEFAULTS) | {f"step{i}_{f}": "" for i in range(1, 5) for f in ("age", "pct")} | {"step2_age": "75"}
    assert [form.removable(v, "step", i) for i in range(1, 5)] == [True, True, False, False]  # rows 3 and 4 are blank to the end
    form.add_row(v, "step")
    assert form.removable(v, "step", 5)  # past the starting rows a row really goes
    assert not form.removable(dict(form.DEFAULTS), "sb", 1)  # a blank bracket table: its fixed first bound does not count


def test_the_remove_button_deletes_a_row_and_a_blank_one_leaves_a_clean_draft_clean(tmp_path):
    s, settings = imported()
    c = TestClient(create_app(tmp_path / "scn"), base_url="http://127.0.0.1:8765")
    store.save("Imported", s, settings, folder=c.app.folder)
    page = c.get("/s/imported/setup").text
    assert (
        'aria-label="Remove step 1"' in page
        and "removerow?remove=temp&amp;row=1" in page
        and 'aria-label="Remove step 2"' not in page  # blank to the end: Remove would change nothing
        and 'aria-label="Remove AGI adjustment 1"' not in page
    )
    c.post("/s/imported/addrow?add=step", data={})
    r = c.post("/s/imported/removerow?remove=step&row=5", data={})
    assert r.headers["HX-Refresh"] == "true"
    assert r.headers["HX-Redirect"] == "/s/imported/setup#f-step4_pct" and not c.app.drafts["Imported"].dirty
    r = c.post("/s/imported/removerow?remove=temp&row=1", data={"_tab": "setup", "temp1_amount": "5", "temp2_amount": "7"})
    d = c.app.drafts["Imported"]
    assert d.values["temp1_amount"] == "7" and d.values["temp2_amount"] == "" and d.dirty  # row 2 moved up; a real change
    for q in ("remove=nope&row=1", "remove=step", "remove=step&row=x", "remove=step&row=9"):
        assert c.post(f"/s/imported/removerow?{q}", data={}).status_code == 422


def test_add_row_applies_the_fields_sent_with_it(tmp_path):
    s, settings = imported()
    c = TestClient(create_app(tmp_path / "scn"), base_url="http://127.0.0.1:8765")
    store.save("Imported", s, settings, folder=c.app.folder)
    c.get("/s/imported/setup")
    c.post(
        "/s/imported/addrow?add=temp",
        data={"_tab": "setup", "living_expenses": "91000", "temp5_amount": "7", "temp5_start": "2031", "temp5_end": "2032"},
    )
    d = c.app.drafts["Imported"]
    assert d.values["living_expenses"] == "91000" and d.values["temp5_amount"] == "7" and d.built.scenario.living_expenses == 91000
    assert d.dirty  # an edit that came with the click is a real change


def test_a_scenario_with_other_state_names_stays_editable_and_keeps_them(tmp_path):
    b = form.build(form.DEFAULTS)
    s = replace(b.scenario, states=(StateRules("A", flat_rate=D("0.05")), StateRules("B", flat_rate=D("0.06"))), state_move_year=2035)
    v = form.values_of(s, b.settings)
    assert (v["state_name"], v["m_state_name"]) == ("A", "B")
    assert form.build(v).scenario == s
    assert form.build(form.DEFAULTS | dict(state_move_year="2035")).scenario.states[1].name == "State 2"


def test_an_extra_benefit_needs_a_benefit():
    assert form.build(form.DEFAULTS | dict(ssp1_pia="0", ssp1_extra="5000")).errors == {"ssp1_extra": "Needs a benefit entered"}


def test_add_row_buttons_name_their_table_and_go_at_the_limit(tmp_path):
    s, settings = imported()
    c = TestClient(create_app(tmp_path / "scn"), base_url="http://127.0.0.1:8765")
    store.save("Imported", s, settings, folder=c.app.folder)
    page = c.get("/s/imported/setup").text
    assert 'aria-label="Add row: Expense steps"' in page and 'aria-label="Add row: Married filing jointly, second state"' in page
    for _ in range(form.MAX_ROWS):
        c.post("/s/imported/addrow?add=step", data={})
    assert 'addrow?add=step"' not in c.get("/s/imported/setup").text


# ---- benefits already started, one-off adjustments and the year the tax on Social Security ends ------------------------


def test_a_social_security_benefit_already_started_round_trips_per_person_and_set():
    over = dict(ssp1_current="2500", ssp2_pia="0", ssp2_current="0", ssa1_current="1500.5", p1_birth_month="6")
    b = form.build(form.DEFAULTS | over)
    assert not b.errors and not b.problem, (b.errors, b.problem)
    p1, p2 = b.scenario.ss
    assert (p1.current, p2.current, p2.pia, b.scenario.ss_alt[0].current, b.scenario.ss_alt[1].current) == (30000, 0, 0, D("18006"), None)
    v = form.values_of(b.scenario, b.settings)
    assert (v["ssp1_current"], v["ssp2_current"], v["ssa1_current"], v["ssa2_current"]) == ("2500", "0", "1500.5", "")
    again = form.build(v)
    assert (again.scenario, again.settings) == (b.scenario, b.settings) and form.values_of(again.scenario, again.settings) == v
    assert loads(dumps(b.scenario, b.settings)) == (b.scenario, b.settings)
    assert b.cmp.plan_summary is not None


def test_a_started_benefit_needs_no_claiming_age_check_or_pia_and_a_bad_one_names_its_input():
    late = dict(p1_birth="1950", ssp1_age="62", ssp1_pia="0", ssp1_current="24000", ssa1_pia="0")  # past 62 in the first year, no pia
    assert not form.build(form.DEFAULTS | late).errors
    assert "ssp1_age" in form.build(form.DEFAULTS | late | dict(ssp1_current="", ssp1_pia="1000")).errors  # not started: the age is checked
    assert "ssp1_current" in form.build(form.DEFAULTS | dict(ssp1_current="-1")).errors
    assert "ssp1_current" in form.build(form.DEFAULTS | dict(ssp1_current="x")).errors
    assert not form.build(form.DEFAULTS | dict(ssp1_pia="0", ssp1_current="1000", ssp1_extra="500")).errors  # the extra needs a benefit


def test_one_off_adjustments_round_trip_with_negative_amounts_in_the_order_entered():
    over = dict(xadj1_year="2030", xadj1_amount="-2,500", xadj2_year="2028", xadj2_amount="1234.5", aadj1_year="2029", aadj1_amount="-900")
    b = form.build(form.DEFAULTS | over)
    assert not b.errors and not b.problem, (b.errors, b.problem)
    assert b.scenario.expense_adjustments == ((2030, D(-2500)), (2028, D("1234.5"))) and b.scenario.agi_adjustments == ((2029, D(-900)),)
    v = form.values_of(b.scenario, b.settings)
    assert (v["xadj1_amount"], v["xadj2_year"], v["aadj1_amount"], v["aadj2_year"]) == ("-2500", "2028", "-900", "")
    again = form.build(v)
    assert (again.scenario, again.settings) == (b.scenario, b.settings) and form.values_of(again.scenario, again.settings) == v
    assert loads(dumps(b.scenario, b.settings)) == (b.scenario, b.settings)
    assert b.scenario.expense_adjustments and b.cmp.plan_summary != form.build(form.DEFAULTS).cmp.plan_summary  # and they reach the engine


@pytest.mark.parametrize(
    "over,key",
    [
        (dict(xadj1_year="2030"), "xadj1_amount"),
        (dict(aadj1_amount="5"), "aadj1_year"),
        (dict(xadj1_year="2030", xadj1_amount="1", xadj2_year="2030", xadj2_amount="2"), "xadj2_year"),
        (dict(aadj1_year="2030.5", aadj1_amount="1"), "aadj1_year"),
        (dict(xadj1_year="2030", xadj1_amount="lots"), "xadj1_amount"),
    ],
)
def test_one_off_adjustments_name_the_input_that_is_wrong(over, key):
    assert key in form.build(form.DEFAULTS | over).errors
    assert not form.build(
        form.DEFAULTS | dict(xadj1_year="2030", xadj1_amount="1", aadj1_year="2030", aadj1_amount="1")
    ).errors  # one per list


def test_adjustment_tables_grow_by_add_row_and_longer_lists_stay_editable():
    v = dict(form.DEFAULTS)
    assert form.add_row(v, "xadj") == "xadj3_year" and form.rows(v, "xadj") == 3 and form.rows(v, "aadj") == form.ADJ_SLOTS
    assert form.accepts("aadj40_amount") and not form.accepts("aadj41_amount") and not form.accepts("xadj1_age")
    base = form.build(form.DEFAULTS)
    s = replace(base.scenario, agi_adjustments=tuple((2027 + i, D(-i)) for i in range(5)))
    v = form.values_of(s, base.settings)
    assert form.rows(v, "aadj") == 5 and form.build(v).scenario == s


def test_the_year_federal_tax_on_social_security_ends_round_trips_and_older_files_open_unchanged():
    b = form.build(form.DEFAULTS | dict(ss_tax_ends="2040"))
    assert not b.errors and b.scenario.ss_tax_ends == 2040
    v = form.values_of(b.scenario, b.settings)
    assert v["ss_tax_ends"] == "2040" and form.build(v).scenario == b.scenario
    assert form.build(form.DEFAULTS).scenario.ss_tax_ends is None  # blank: never
    assert "ss_tax_ends" in form.build(form.DEFAULTS | dict(ss_tax_ends="soon")).errors
    old = form.build(form.DEFAULTS)  # a file saved before these fields: none of them set
    assert form.values_of(old.scenario, old.settings) == form.DEFAULTS


def test_an_import_with_the_tax_end_year_round_trips_and_the_editor_shows_the_new_fields(tmp_path):
    s, settings, _ = rpm.scenario((RICH | {"E135": 2040}).get, federal_index=0.032, schedule=SCHEDULE)
    assert s.ss_tax_ends == 2040
    v = form.values_of(s, settings)
    b = form.build(v)
    assert (b.scenario, b.settings) == (s, settings) and form.values_of(b.scenario, b.settings) == v
    c = TestClient(create_app(tmp_path / "scn"), base_url="http://127.0.0.1:8765")
    store.save("Imported", s, settings, folder=c.app.folder)
    page = c.get("/s/imported/setup").text
    assert "can't be edited here yet" not in page and re.search(r'name="ss_tax_ends" value="2040"', page)
    for key in ("xadj1_year", "xadj2_amount", "aadj1_year", "ssp1_current", "ssa2_current"):
        assert f'name="{key}"' in page, key
    assert 'hx-post="/s/imported/addrow?add=xadj"' in page and 'hx-post="/s/imported/addrow?add=aadj"' in page
    c.post("/s/imported/edit", data={"_tab": "setup", "xadj1_year": "2031", "xadj1_amount": "-500", "ssp1_current": "1750"})
    assert c.post("/s/imported/save").status_code in (200, 204, 303)
    saved = store.load("Imported", folder=c.app.folder)[0]
    assert saved.expense_adjustments == ((2031, D(-500)),) and saved.ss[0].current == 21000 and saved.ss_tax_ends == 2040


def test_the_single_filing_year_round_trips_and_must_follow_the_first_death():
    v = form.DEFAULTS | dict(p1_death="80", p2_death="95")
    first = min(int(v["p1_birth"]) + 80, int(v["p2_birth"]) + 95)
    b = form.build(v | dict(single_year=str(first + 2)))
    assert not b.errors and b.scenario.single_year == first + 2
    assert form.build(form.values_of(b.scenario, b.settings)).scenario == b.scenario
    assert form.build(v | dict(single_year=str(first))).errors == {"single_year": f"Must be after the first death ({first})"}
    assert form.build(form.DEFAULTS | dict(p1_death="", p2_death="", single_year="2050")).errors == {"single_year": "Needs a death age"}
    assert form.build(form.DEFAULTS | dict(people="1", single_year="2050")).scenario.single_year is None


def test_a_custom_or_partial_withdrawal_order_round_trips_and_the_default_stays_default():
    assert form.build(form.DEFAULTS).scenario.withdrawal_order is None
    for order in (("Roth 1", "IRA 2", "IRA 1"), ("IRA 1", "IRA 2", "Roth 1"), ()):  # reordered, one account left out, none drawn
        s = replace(form.build(form.DEFAULTS).scenario, withdrawal_order=order)
        v = form.values_of(s, form.build(form.DEFAULTS).settings)  # not read-only
        b = form.build(v)
        assert not b.errors and not b.problem and b.scenario == s
        assert form.values_of(b.scenario, b.settings) == v
        assert loads(dumps(b.scenario, b.settings)) == (s, b.settings)
    b = form.build(form.DEFAULTS | dict(wo_custom="1", wo1="Roth 1", wo3="IRA 1"))  # a blank slot is skipped
    assert b.scenario.withdrawal_order == ("Roth 1", "IRA 1")
    assert form.build(form.DEFAULTS | dict(wo1="Roth 1")).scenario.withdrawal_order is None  # slots are ignored while the box is off


def test_the_withdrawal_order_refuses_a_repeat_or_an_account_not_in_the_plan():
    v = form.DEFAULTS | dict(wo_custom="1", wo1="IRA 1", wo2="Roth 1", wo3="IRA 1")
    assert form.build(v).errors == {"wo3": "IRA 1 is listed twice"}
    assert form.build(v | dict(wo3="Inherited 1")).errors == {"wo3": "Inherited 1 is not in the plan"}
    hidden = form.DEFAULTS | dict(auto="0", people="1", wo_custom="1", wo1="Roth 2", wo2="Roth 1", wo3="IRA 2", wo4="IRA 1", wo5="Roth 1")
    b = form.build(hidden)  # hidden with automatic withdrawals off: bad slots are dropped, the valid ones kept in order
    assert not b.errors and b.scenario.withdrawal_order == ("Roth 1", "IRA 1")


def test_a_scenario_with_a_custom_withdrawal_order_opens_editable_with_the_order_shown(tmp_path):
    b = form.build(form.DEFAULTS)
    s = replace(b.scenario, withdrawal_order=("Roth 1", "IRA 1"))
    c = TestClient(create_app(tmp_path / "scn"), base_url="http://127.0.0.1:8765")
    store.save("Ordered", s, b.settings, folder=c.app.folder)
    page = c.get("/s/ordered/setup").text
    assert "can't be edited here yet" not in page
    assert re.search(r'id="f-wo_custom"[^>]*checked', page) and re.search(r'<option value="Roth 1" selected>', page)


WD = form.DEFAULTS | {"wd_p1_ira_1_amount": "20000", "wd_p1_ira_2_amount": "5000", "wd_p1_ira_2_start": "75", "wd_p2_ira_1_amount": "9000"}


def test_base_withdrawal_adjustments_round_trip_and_blank_stays_empty():
    assert form.build(WD).scenario.base_withdrawal_adjust == ()
    v = WD | {"wd_p1_ira_1_badj": "-4,000", "wd_p1_ira_2_badj": "0", "wd_p2_ira_1_badj": "1500"}
    b = form.build(v)
    assert not b.errors and b.scenario.base_withdrawal_adjust == (("IRA 1", 0, D(-4000)), ("IRA 1", 1, D(0)), ("IRA 2", 0, D(1500)))
    again = form.build(form.values_of(b.scenario, b.settings))  # not read-only
    assert again.scenario == b.scenario
    assert loads(dumps(b.scenario, b.settings)) == (b.scenario, b.settings)
    swapped = replace(b.scenario, base_withdrawal_adjust=b.scenario.base_withdrawal_adjust[::-1])  # the engine ignores order
    saved = form.build(form.values_of(swapped, b.settings)).scenario  # opens editable, saved in the form's order
    assert saved == b.scenario and set(saved.base_withdrawal_adjust) == set(swapped.base_withdrawal_adjust)


def test_base_withdrawal_adjustments_are_refused_on_the_field_like_the_engine_does():
    assert form.build(WD | {"wd_p1_ira_1_badj": "abc"}).errors == {"wd_p1_ira_1_badj": "Enter a number"}
    no_second = WD | {"wd_p2_ira_2_badj": "100"}  # IRA 2 has only its first withdrawal
    assert form.build(no_second).errors == {"wd_p2_ira_2_badj": "This IRA has no such withdrawal"}
    assert form.build(form.DEFAULTS | {"wd_p1_ira_1_badj": "100"}).errors == {"wd_p1_ira_1_badj": "This IRA has no such withdrawal"}
    assert form.build(WD | {"wd_p1_ira_1_change": "abc", "wd_p1_ira_2_badj": "100"}).errors == {"wd_p1_ira_1_change": "Enter a number"}
    assert form.build(WD | {"wd_p1_ira_1_amount": "x", "wd_p1_ira_1_badj": "100"}).errors == {"wd_p1_ira_1_amount": "Enter a number"}
    one = form.build(WD | {"people": "1", "wd_p2_ira_1_badj": "100"})  # person 2's rows are hidden and not read
    assert not one.errors and one.scenario.base_withdrawal_adjust == ()
    assert "wd_p1_roth_1_badj" not in form.DEFAULTS and "wd_inh1_1_badj" not in form.DEFAULTS  # no field for Roths or inherited IRAs


def test_a_scenario_with_base_withdrawal_adjustments_opens_editable_with_them_shown(tmp_path):
    b = form.build(WD | {"wd_p1_ira_1_badj": "-4000"})
    c = TestClient(create_app(tmp_path / "scn"), base_url="http://127.0.0.1:8765")
    store.save("Adjusted", b.scenario, b.settings, folder=c.app.folder)
    page = c.get("/s/adjusted/setup").text
    assert "can't be edited here yet" not in page
    assert re.search(r'name="wd_p1_ira_1_badj" value="-4,?000"', page) and 'name="wd_p1_roth_1_badj"' not in page


@pytest.mark.parametrize(
    "text,months",
    [
        ("798", 798),
        ("66y 6m", 798),
        ("66 6", 798),
        ("66 yrs 6 mos", 798),
        ("66:6", 798),
        ("66.5", 798),
        ("67", 804),
        ("67y", 804),
        ("62y 0m", 744),
    ],
)
def test_full_retirement_age_takes_months_or_years_and_months(text, months):
    b = form.build(form.DEFAULTS | dict(ssp1_fra=text))
    assert not b.errors and b.scenario.ss[0].fra_months == months
    assert form.values_of(b.scenario, b.settings)["ssp1_fra"] == f"{months // 12}y {months % 12}m"


@pytest.mark.parametrize("text", ["66y 12m", "66.3", "61", "68", "sixty", "66 6 1", "66.5y 2m"])
def test_full_retirement_age_rejects_what_it_cannot_read(text):
    assert "ssp1_fra" in form.build(form.DEFAULTS | dict(ssp1_fra=text)).errors


def _nudges(key, default):
    """Values to try in place of `default`: the other choices of a select, else the flipped checkbox and nearby numbers."""
    if key in form.CHOICES:
        return [c for c in form.CHOICES[key] if c != default]
    out = [{"0": "1", "1": "0"}[default]] if default in ("0", "1") else []
    try:
        d = D(default)
        return out + [str(d + 1), str(d + 10), str(d * 2 + 1), str(d - 1)]
    except ArithmeticError:
        return out + ["1", "50", "2030", "75"]


def test_every_field_that_changes_the_scenario_reopens_with_that_change(monkeypatch):
    """A field build() reads but values_of() forgets makes a saved scenario open read-only, and only once someone sets that
    field. Nudge each field from a few starting plans; whenever the nudge changes the scenario on its own, the reopened
    values must build the same scenario."""
    monkeypatch.setattr(form, "compare", lambda *a, **k: True)  # only the scenario matters here, not its projection
    toggled = dict(
        fill="1", aca="1", aca_bench1="9000", aca_bench2="9000", wo_custom="1", conv_target="conv", conv_balance="1000",
        inh1_balance="50000", inh2_balance="50000", inh1_rule="stretch", ss_case="alternate", p1_death="80", p2_death="90",
        state_method="brackets", state_same="0", sb1_rate="2", sm1_rate="1",
        **{f"ctb_{slug}_amount": "1000" for slug, _, _ in form.ACCOUNT_SLOTS},
    )  # fmt: skip
    starts = [form.DEFAULTS, form.EXAMPLE, form.EXAMPLE | toggled, form.EXAMPLE | dict(conv_mode="schedule", fill="1", fill_kind="irmaa")]
    checked, lost = set(), []
    for start in starts:
        b0 = form.build(start)
        assert not b0.errors and not b0.problem, (b0.errors, b0.problem)
        for key, default in start.items():
            for x in [] if key in checked else _nudges(key, default):
                try:
                    b = form.build(start | {key: x})
                except KeyError:  # a value the page cannot post
                    continue
                if b.errors or b.problem or (b.scenario, b.settings) == (b0.scenario, b0.settings):
                    continue
                try:
                    again = form.build(form.values_of(b.scenario, b.settings))
                except ValueError:  # values_of refuses what it cannot show: the scenario would open read-only
                    again = None
                if again is None or (again.scenario, again.settings) != (b.scenario, b.settings):
                    lost.append(f"{key}={x}")
                checked.add(key)
                break
    assert lost == []
    assert len(checked) >= 200  # most fields act on their own from some start; numbered rows are covered by the cases above


# ---- Social Security PIA and current benefit are typed per month and kept per year --------------------------------------


def test_pia_and_current_are_typed_per_month_and_kept_per_year():
    b = form.build(form.DEFAULTS | dict(ssp1_pia="3000", ssp1_current="1234.56", ssp1_extra="500"))
    assert not b.errors, b.errors
    p1 = b.scenario.ss[0]
    assert (p1.pia, p1.current, p1.extra) == (36000, D("14814.72"), 500)  # the extra stays yearly
    v = form.values_of(b.scenario, b.settings)
    assert (v["ssp1_pia"], v["ssp1_current"], v["ssp1_extra"]) == ("3000", "1234.56", "500")
    assert form.build(v).scenario == b.scenario
    assert (form.DEFAULTS["ssp1_pia"], form.DEFAULTS["ssp2_pia"]) == ("3000", "2000")
    assert [x.pia for x in form.build(form.DEFAULTS).scenario.ss] == [36000, 24000]  # the example's yearly amounts are unchanged


@pytest.mark.parametrize("yearly", [D(25000), D("36000.50"), D("18000.50")])
def test_a_yearly_amount_that_is_not_whole_cents_a_month_survives_opening_unchanged(yearly):
    b = form.build(form.DEFAULTS)
    odd = replace(b.scenario, ss=(replace(b.scenario.ss[0], pia=yearly, current=yearly),), ss_alt=(replace(b.scenario.ss[0], pia=yearly),))
    v = form.values_of(odd, b.settings)
    assert v["ssp1_pia"] == form.txt(form._monthly(yearly)) and v["ssp1_pia_y"] == form.txt(yearly)
    again = form.build(v)
    assert (again.scenario.ss[0].pia, again.scenario.ss[0].current, again.scenario.ss_alt[0].pia) == (yearly, yearly, yearly)
    assert again.scenario == odd
    assert form.build(v | dict(ssp1_pia="2100", ssp1_current="2100")).scenario.ss[0].pia == 25200  # an edit is monthly x 12
    assert form.build(v | dict(ssp1_current="2100")).scenario.ss[0].pia == yearly  # the other input keeps its exact amount


def test_the_exact_yearly_field_is_ignored_once_stale_or_invalid():
    v = form.DEFAULTS | dict(ssp1_pia="2083.33", ssp1_pia_y="25000")
    assert form.build(v).scenario.ss[0].pia == 25000
    for y in ("30000", "-5", "x", "1e999", "NaN", ""):  # not what the monthly input shows, or not a valid amount
        assert form.build(v | dict(ssp1_pia_y=y)).scenario.ss[0].pia == D("2083.33") * 12, y


def test_an_rpm_style_import_keeps_a_yearly_amount_that_is_not_whole_cents_a_month():
    s, settings, _ = rpm.scenario(
        (RICH | {"E127": 30500}).get, federal_index=0.032, schedule=SCHEDULE
    )  # rpm.scenario rebuilds through the form
    assert s.ss[0].pia == 30500
    v = form.values_of(s, settings)
    assert v["ssp1_pia"] == "2541.67" and v["ssp1_pia_y"] == "30500"
    assert form.build(v).scenario == s


def test_a_web_open_and_save_of_a_saved_file_keeps_its_yearly_amount(tmp_path):
    c = TestClient(create_app(tmp_path / "scn"), base_url="http://127.0.0.1:8765")
    b = form.build(form.DEFAULTS)
    odd = replace(b.scenario, ss=(replace(b.scenario.ss[0], pia=D(25000)),) + b.scenario.ss[1:])
    store.save("Odd", odd, b.settings, folder=c.app.folder)
    page = c.get("/s/odd/setup").text
    assert 'name="ssp1_pia" value="2083.33"' in page and 'name="ssp1_pia_y" value="25000"' in page
    c.post("/s/odd/edit", data={"_tab": "setup", "ssp1_age": "68"})  # touch something else, as the page posts every field
    assert c.post("/s/odd/save").status_code in (200, 303)
    assert store.load("Odd", folder=c.app.folder)[0].ss[0].pia == 25000
    c.post("/s/odd/edit", data={"_tab": "setup", "ssp1_pia": "2100"})
    assert c.post("/s/odd/save").status_code in (200, 303)
    assert store.load("Odd", folder=c.app.folder)[0].ss[0].pia == 25200


def test_a_bad_monthly_amount_names_its_own_input():
    errs = form.build(form.DEFAULTS | dict(ssp1_pia="x", ssa2_current="-1")).errors
    assert "ssp1_pia" in errs and "ssa2_current" in errs


def test_the_social_security_table_has_the_monthly_labels_the_order_and_the_copy_buttons(tmp_path):
    c = TestClient(create_app(tmp_path / "scn"), base_url="http://127.0.0.1:8765")
    b = form.build(form.DEFAULTS)
    store.save("Demo", b.scenario, b.settings, folder=c.app.folder)
    page = c.get("/s/demo/setup").text
    assert (
        page.index("PIA, per month $")
        < page.index("Current benefit, per month, already started $")
        < page.index(">Claiming age<")
        < page.index("Cost-of-living adjustment %")
    )
    assert "Your monthly benefit at standard monthly benefit age (full retirement age), from your SSA statement." in page
    assert "Already receiving benefits? Use Current benefit below instead." in page
    assert 'data-ss-copy="p:a"' in page and "Copy primary to alternate" in page
    assert 'data-ss-copy="a:p"' in page and "Copy alternate to primary" in page
    assert page.count('type="hidden" name="ssa2_pia_y"') == 1 and page.count('name="ssp1_current_y"') == 1
    assert 'name="ssp1_pia" value="3000"' in page
    c.post("/s/demo/edit", data={"_tab": "setup", "ssp1_pia": "3100", "ssa1_current": "1234.56"})
    assert c.post("/s/demo/save").status_code in (200, 303)
    saved = store.load("Demo", folder=c.app.folder)[0]
    assert (saved.ss[0].pia, saved.ss_alt[0].current) == (37200, D("14814.72"))
    page = c.get("/s/demo/setup").text
    assert 'name="ssp1_pia" value="3100"' in page and 'name="ssa1_current" value="1234.56"' in page


def test_opening_an_old_file_says_when_its_alternate_claiming_age_was_held(tmp_path):
    def old_file(alt_months):  # the default scenario as saved before claiming ages took months, person 1 claiming at 70
        b = form.build(form.DEFAULTS | dict(ssp1_age="70", ssa1_age="70"))
        doc = json.loads(dumps(b.scenario, b.settings))["scenario"]
        for p in doc["people"]:
            del p["birth_month"]
        for key, m in (("ss", 9), ("ss_alt", alt_months)):
            for x in doc[key]:
                x["first_months"] = m
                del x["claim_months"]
        return json.dumps(
            {
                "format": "flywheel-scenario",
                "version": 1,
                "scenario": doc,
                "settings": json.loads(dumps(b.scenario, b.settings))["settings"],
            }
        )

    c = TestClient(create_app(tmp_path / "scn"), base_url="http://127.0.0.1:8765")
    (tmp_path / "scn").mkdir()
    (tmp_path / "scn" / "Old.json").write_text(old_file(6), encoding="utf-8")
    page = c.get("/s/old/setup").text
    assert "Person 1&#39;s alternate claiming age is 70y 0m" in page and 'name="p1_birth_month"' in page
    (tmp_path / "scn" / "Fine.json").write_text(old_file(9), encoding="utf-8")
    assert "alternate claiming age is" not in c.get("/s/fine/setup").text
