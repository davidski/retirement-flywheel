"""RPM workbook import (milestone 8). Every value is invented; workbooks are built here, never read from disk."""

from dataclasses import replace
from decimal import Decimal as D

import openpyxl
import pytest

from flywheel.app import form, rpm, store
from flywheel.app.cli import main
from flywheel.app.store import load
from flywheel.engine import Event, Spia, project
from flywheel.engine.compare import derive_baseline
from flywheel.engine.conversions import Qcd

# a synthetic couple on the v27 Setup map: method a, calculated conversions, one IRA 1 withdrawal
CELLS = {
    "E28": "y",
    "I28": 100,
    "I29": 0,
    "I30": "n",
    "I31": 0.04,
    "E39": 2030,
    "E40": 20,
    "E41": 65,
    "E42": 63,
    "E262": "m",
    "E46": 75,
    "F46": "y",
    "E47": 75,
    "F47": "s",
    "E64": 100000,
    "E65": 400000,
    "E66": 200000,
    "E67": 50000,
    "E76": "a",
    "E81": 0.04,
    "E82": 0.05,
    "E83": 0.05,
    "E84": 0.06,
    "E86": 0.06,
    "E119": 12000,
    "F119": 0.01,
    "G119": 65,
    "E127": 24000,
    "F127": 67,
    "G127": 68,
    "J127": 12,
    "E128": 15000,
    "F128": 67,
    "G128": 67,
    "E129": 0.02,
    "E173": 70000,
    "F173": 0.025,
    "E185": "y",
    "E205": 10000,
    "F205": 0,
    "G205": 70,
    "H205": 72,
    "E273": 10000,
    "E276": 8000,
    "E277": 3000,
    "E281": "percent",
    "E283": 0.03,
    "E292": "t",
    "E286": "n",
    "E287": 1,
    "E290": 1,
    "E291": 0.02,
    "E296": 2000,
    "E329": "c",
    "E332": 20000,
    "E333": 0,
    "E334": 65,
    "E335": 72,
}


def test_cells_become_the_scenario():
    s, settings, flags = rpm.scenario(CELLS.get, federal_index=0.03)
    assert flags == []
    assert [p.birth_year for p in s.people] == [1965, 1967]
    assert {a.name: (a.balance, a.owner) for a in s.accounts} == {
        "IRA 1": (400000, 0),
        "Roth 1": (50000, 0),
        "IRA 2": (200000, 1),
        "Roth 2": (0, 1),  # a couple gets all four slots, as in the editor
        "Conversion Roth": (0, 0),
    }
    ira1 = s.accounts[0]
    assert (ira1.withdrawals[0].amount, ira1.withdrawals[0].start_age, ira1.withdrawals[0].end_age) == (10000, 70, 72)
    sc = s.conversions.schedule
    assert (s.conversions.source, sc.amount, sc.start_age, sc.end_age) == ("IRA 1", 20000, 65, 72)
    assert s.qualified_share == D("0.3") and s.allocation.undistributed_share == D("0.2")
    assert [(b.owner, b.pia, b.claim_age) for b in s.ss] == [(0, 24000, 68), (1, 15000, 67)]
    st = s.states[0]
    assert (st.flat_rate, st.flat_base, dict(st.include)) == (D("0.03"), "taxable", {"ss": 0})
    assert s.medicare.irmaa_in_expenses and s.federal_index == D("0.03") and s.parity
    assert settings.discount_rate == D("0.04")
    assert len(project(s).rows) == 20


LOW = {"E173": 1000}  # living expenses that leave the taxable account able to buy the annuity
SPIA = {"E150": 50000, "E151": "t", "G150": 70, "G151": 70, "I150": 6000, "I151": 0.02, "I152": 0.4}  # bought and paid at 70


def test_unmapped_inputs_are_flagged():
    cells = {**CELLS, "E70": 5000, "D249": "y", "E29": "y"}
    _, _, flags = rpm.scenario(cells.get, version="26")
    cited = " ".join(map(str, flags))
    for ref in ("v26", "E70"):
        assert ref in cited
    assert not any(f.category == "not imported" and f.ref in ("Setup!D249", "Setup!E29") for f in flags)


def test_flags_get_one_category_each():
    cells = {
        **CELLS,
        **SPIA,
        "E262": "s",
        "E70": 5000,
    }  # a SPIA, a filing status that disagrees with the spouse age, an inherited balance
    _, _, flags = rpm.scenario(cells.get, version="26")
    assert {f.ref: f.category for f in flags} == {
        "Readme!E1": "check",
        "Setup!E262": "changed",
        "Setup!E70": "not imported",
        "Setup!I150": "changed",
    }
    assert [(c, len(g)) for c, g in rpm.grouped(flags)] == [("not imported", 1), ("changed", 2), ("check", 1)]


def test_an_inherited_withdrawal_without_its_ira_is_flagged():
    _, _, flags = rpm.scenario({**CELLS, "E216": 1000}.get)
    assert [(f.ref, f.category) for f in flags] == [("Setup!E216:H216", "not imported")]


ADJ = {
    **CELLS,
    "F47": "y",
    "E206": 3000,
    "G206": 71,
    "E208": 4000,
    "E221": -2500,
    "G221": 70,
    "H221": 72,
    "E222": 500,
    "G222": 71,
    "E224": 700,
}  # schedules match the plan


def test_base_adjustments_import_onto_the_plan_withdrawals_and_ignore_their_own_schedule():
    s, _, flags = rpm.scenario({**ADJ, "F221": 0.03, "G221": 60, "H221": 99}.get)
    assert sorted(s.base_withdrawal_adjust) == [("IRA 1", 0, D(-2500)), ("IRA 1", 1, D(500)), ("IRA 2", 0, D(700))]
    assert [(f.ref, f.category) for f in flags] == [("Setup!E221:H221", "changed")]
    assert "follows the plan withdrawal's growth and ages" in flags[0].message


def test_base_adjustment_schedule_equal_to_the_plan_withdrawal_is_not_flagged():
    _, _, flags = rpm.scenario(ADJ.get)
    assert flags == []


def test_a_blank_adjustment_schedule_differs_from_a_plan_withdrawal_with_growth():
    for blank in ("F221", "G221", "H221"):  # RPM reads a blank as 0 growth, start age 0, no end age
        _, _, flags = rpm.scenario({**ADJ, "F205": 0.02, "F221": 0.02, blank: None}.get)
        assert [(f.ref, f.category) for f in flags] == [("Setup!E221:H221", "changed")], blank


def test_a_base_adjustment_without_its_plan_withdrawal_is_flagged_and_left_out():
    s, _, flags = rpm.scenario({**CELLS, "E222": 500}.get)  # no E206
    assert s.base_withdrawal_adjust == ()
    assert [(f.ref, f.category) for f in flags] == [("Setup!E222:H222", "not imported")]


def test_a_base_adjustment_indexes_past_an_empty_plan_row():
    s, _, _ = rpm.scenario({**CELLS, "E205": 0, "E206": 3000, "E222": 500}.get)  # row 206 is the account's first withdrawal
    assert s.base_withdrawal_adjust == (("IRA 1", 0, D(500)),)


def test_automatic_withdrawals_with_a_base_adjustment_get_one_check():
    _, _, flags = rpm.scenario({**ADJ, "I30": "y"}.get)
    assert [(f.ref, f.category) for f in flags] == [("Setup!E221:E224", "check")]
    _, _, flags = rpm.scenario({**CELLS, "I30": "y"}.get)
    assert flags == []


def test_the_baseline_withdrawal_is_the_plan_amount_plus_the_adjustment():
    plan, _, _ = rpm.scenario(ADJ.get)
    base = derive_baseline(plan)
    amounts = {a.name: [w.amount for w in a.withdrawals] for a in base.accounts}
    assert amounts["IRA 1"] == [D(7500), D(3500)] and amounts["IRA 2"] == [D(4700)]
    plan_w = {a.name: a.withdrawals for a in plan.accounts}
    assert [(w.change, w.start_age, w.end_age) for w in base.accounts[0].withdrawals] == [
        (w.change, w.start_age, w.end_age) for w in plan_w["IRA 1"]
    ]


def test_a_missing_first_year_is_refused():
    with pytest.raises(ValueError, match="E39"):
        rpm.scenario({**CELLS, "E39": None}.get)


def book(path, version="Version 27.0 - Jan 1"):
    wb = openpyxl.Workbook()
    wb.active.title = "Readme"
    wb["Readme"]["E1"] = version
    setup = wb.create_sheet("Setup")
    for ref, v in CELLS.items():
        setup[ref] = v
    wb.create_sheet("Tax Tables")["D10"] = 0.03
    wb.save(path)
    return path


def test_cli_saves_the_imported_scenario(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FLYWHEEL_SCENARIOS", str(tmp_path / "scenarios"))
    assert main(["--import", str(book(tmp_path / "rpm.xlsx")), "Imported"]) == 0
    want = rpm.scenario(CELLS.get, federal_index=0.03)[:2]
    assert load("Imported") == want
    assert "not imported" not in capsys.readouterr().out


def test_a_workbook_that_is_not_rpm_is_refused(tmp_path):
    with pytest.raises(ValueError, match="v26 or v27"):
        rpm.read(book(tmp_path / "other.xlsx", version="Version 25.0"))


def web(tmp_path):
    from starlette.testclient import TestClient

    from flywheel.app.web import create_app

    return TestClient(create_app(tmp_path / "scn"), base_url="http://127.0.0.1:8765")


def test_web_import_saves_the_scenario_and_lists_what_was_left_out(tmp_path):
    c = web(tmp_path)
    data = book(tmp_path / "rpm.xlsx").read_bytes()
    r = c.post("/import", data={"name": "From RPM"}, files={"book": ("rpm.xlsx", data)})
    assert r.status_code == 200 and r.url.path == "/s/from_rpm/setup"
    assert "All scenarios" in r.text and ">Imported. RPM compatibility is on" in r.text and "Not imported" not in r.text
    assert 'href="/s/from_rpm/setup#f-parity"' in r.text  # the import warns that RPM quirks are on
    assert load("From RPM", folder=tmp_path / "scn") == rpm.scenario(CELLS.get, federal_index=0.03)[:2]

    wb = openpyxl.load_workbook(tmp_path / "rpm.xlsx")
    wb["Setup"]["E70"] = 5000  # an inherited balance: not imported
    wb.save(tmp_path / "inherited.xlsx")
    r = c.post("/import", data={"name": "With inherited"}, files={"book": ("inherited.xlsx", (tmp_path / "inherited.xlsx").read_bytes())})
    assert (
        'role="status"' in r.text
        and "for the engine's own rules.\n\nNot imported:\n• inherited IRA start balance is not read; enter inherited IRAs in the events section (E241:F245) (Setup!E70)"
        in r.text
        and 'role="alert"' not in r.text
    )


def test_web_import_refuses_a_file_that_is_not_a_workbook(tmp_path):
    c = web(tmp_path)
    r = c.post("/import", data={"name": "Junk"}, files={"book": ("junk.xlsx", b"not a zip")})
    assert r.url.path == "/" and "Import failed" in r.text
    assert "Junk" not in store.names(tmp_path / "scn")


def test_started_benefits_import_for_the_person_whose_start_age_is_their_age():
    s, _, flags = rpm.scenario({**CELLS, "E130": "y", "G127": 65}.get)  # person 1 is 65 in 2030
    assert [b.current for b in s.ss] == [D(24000), None] and not any(f.ref == "Setup!E130" for f in flags)
    _, _, flags = rpm.scenario({**CELLS, "E130": "y"}.get)  # nobody's start age is their age
    assert [f.category for f in flags if f.ref == "Setup!E130"] == ["check"]


def test_cash_events_are_imported():
    cells = CELLS | {
        "E42": 60,
        "F48": "s",  # a spouse inherits cash inheritance 1
        "E241": "y",
        "E242": 40000,
        "E244": 70,
        "G241": "y",
        "G242": 250000,
        "G243": "Sell the house",
        "G244": 72,
        "I241": "y",
        "I242": 30000,
        "I243": "New roof",
        "I244": 68,
        "J241": "n",
        "J242": 9000,
        "J244": 66,  # switched off
    }
    s = rpm.scenario(cells.get, federal_index=0.03)[0]
    assert s.events == (
        Event(70, 1, cash_in=D(40000)),
        Event(72, 0, cash_in=D(250000), label="Sell the house"),
        Event(68, 0, cash_out=D(30000), label="New roof"),
    )


@pytest.mark.parametrize(
    "over",
    [
        {},
        {"E130": "y", "G127": 65},  # a benefit already started
        {"E241": 5000, "E244": 70},  # a cash event
        {"E276": 1104.8302},  # undistributed share 0.88951698 -> RPM's 0.89
        {"F173": 0.03125, "E81": 0.04375},  # three-decimal percentages
        SPIA | {"G152": 85},
        {"E46": 73, "E47": 80},  # RMD start ages other than SECURE 2.0's 75 for these birth years
    ],
)
def test_imports_open_in_the_editor(over):
    """SPEC 11.2: an import round-trips through the editor, whatever precision the workbook's percentages have."""
    s, settings, _ = rpm.scenario({**CELLS, **over}.get, federal_index=0.03)
    assert form.build(form.values_of(s, settings)).scenario == s


def test_an_imported_rmd_start_age_shows_in_the_editor():
    s, settings, _ = rpm.scenario({**CELLS, "E46": 73}.get, federal_index=0.03)
    assert s.people[0].rmd_start_age == 73 and form.values_of(s, settings)["p1_rmd_age"] == "73"


def test_imported_percentages_keep_two_decimals():
    s, _, _ = rpm.scenario({**CELLS, "F173": 0.03125, "E276": 1104.8302}.get, federal_index=0.03)
    assert s.inflation == D("0.0313") and s.allocation.undistributed_share == D("0.89")


def test_a_scenario_saved_with_more_precision_opens_rounded():
    s, settings, _ = rpm.scenario(CELLS.get, federal_index=0.03)
    old = replace(s, inflation=D("0.0251234567"))  # saved before percentages kept to 2 decimals
    v = form.values_of(old, settings)
    assert v["inflation"] == "2.51" and form.build(v).scenario.inflation == D("0.0251")


def test_a_stretch_inheritance_at_the_current_age_is_held_from_the_start():
    """RPM opens a stretch IRA inherited at the current age with its balance and takes its first RMD at the entered age;
    one later arrives at the end of its year. The start is 2030 and your age 65, so age 65 is year 2030."""
    cells = CELLS | {"E241": "y", "E243": 90000, "E244": 65, "E245": "s", "E48": 66, "F241": "y", "F243": 50000, "F244": 68, "F245": "s"}
    s = rpm.scenario(cells.get, federal_index=0.03)[0]
    held, later = (a.inherited.year for a in s.accounts if a.inherited)
    assert (held, later) == (2029, 2033)
    assert project(s).rows[0].start["Inherited 1"] == 90000


def test_a_ten_year_inheritance_at_the_current_age_arrives_at_year_end():
    """RPM would pay entry 1 of 9,000 in plan year 1 and empty the account a year early (V48); the law has no
    entry in the year inherited and the deadline is 10 years on, so the import keeps year 2030."""
    cells = CELLS | {"E241": "y", "E243": 90000, "E244": 65, "E245": "t"}
    s = rpm.scenario(cells.get, federal_index=0.03)[0]
    assert [a.inherited.year for a in s.accounts if a.inherited] == [2030]
    r = project(s).rows[0]
    assert (r.start["Inherited 1"], r.inherited_rmd, r.end["Inherited 1"]) == (0, 0, 90000)


def test_an_inherited_ira_scheduled_withdrawal_imports_and_is_paid():
    """Row 217 schedules 7,000 a year, growing 10%, from your age 66 to 67 (2031-2032) on inherited IRA 2."""
    cells = CELLS | {"F241": "y", "F243": 80000, "F244": 65, "F245": "t", "E217": 7000, "F217": 0.1, "G217": 66, "H217": 67}
    s, _, flags = rpm.scenario(cells.get, federal_index=0.03)
    (inh,) = (a for a in s.accounts if a.inherited)
    assert (inh.name, [(w.amount, w.change, w.start_age, w.end_age) for w in inh.withdrawals]) == (
        "Inherited 2",
        [(7000, D("0.1"), 66, 67)],
    )
    assert not [f for f in flags if "216" in f.ref or "217" in f.ref]
    assert [r.scheduled for r in project(s).rows[:4]] == [0, 7000, 7700, 0]


def test_a_spouse_inherited_ira_is_the_spouses_with_the_spouses_first_rmd_age():
    """F48 = s makes the spouse the heir: the account is theirs, and E48 is read against the spouse's ages."""
    cells = CELLS | {"E241": "y", "E243": 90000, "E244": 65, "E245": "s", "E48": 70, "F48": "s"}
    s = rpm.scenario(cells.get, federal_index=0.03)[0]
    (inh,) = (a for a in s.accounts if a.inherited)
    assert (inh.owner, inh.inherited.first_rmd_age) == (1, 70)
    yours = rpm.scenario((cells | {"F48": "y"}).get, federal_index=0.03)[0]
    assert [a.owner for a in yours.accounts if a.inherited] == [0]


def test_automatic_spousal_benefits_import_for_a_couple():
    assert rpm.scenario((CELLS | {"E131": "y"}).get)[0].ss_spousal
    assert not rpm.scenario(CELLS.get)[0].ss_spousal


# alternative Social Security (Setup E29, rows 138-145: the primary block's layout 11 rows down)
ALT = {
    "E138": 18000,
    "F138": 67,
    "G138": 66,
    "J138": 12,
    "E139": 9000,
    "F139": 67,
    "G139": 65,
    "J139": 12,
    "E140": 0.02,
    "E141": "n",
    "E142": "n",
    "E143": 3000,
    "G143": 66,
    "H143": 69,
    "E145": 0.2,
    "F145": 2036,
}


def test_the_alternative_benefits_import_and_the_switch_picks_the_case():
    s, _, flags = rpm.scenario((CELLS | ALT | {"E29": "y"}).get)
    assert flags == []
    assert s.ss_case == "alternate"
    assert [(b.owner, b.pia, b.claim_age, b.cola) for b in s.ss_alt] == [(0, 18000, 66, D("0.02")), (1, 9000, 65, D("0.02"))]
    assert (s.ss_alt[0].extra, s.ss_alt[0].extra_start, s.ss_alt[0].extra_end) == (3000, 66, 69)
    assert s.ss_alt_cut == (D("0.2"), 2036) and s.ss_cut is None
    assert [b.pia for b in s.ss] == [24000, 15000]  # the primary set is untouched


def test_the_alternative_benefits_are_kept_when_the_switch_is_off():
    s, _, flags = rpm.scenario((CELLS | ALT | {"E29": "n"}).get)
    assert flags == [] and s.ss_case == "primary" and [b.pia for b in s.ss_alt] == [18000, 9000]
    s, _, _ = rpm.scenario(CELLS.get)  # no alternative block: nothing imported
    assert s.ss_alt == () and s.ss_alt_cut is None and s.ss_case == "primary"


def test_a_started_alternative_benefit_and_its_differences_are_flagged():
    cells = CELLS | ALT | {"E141": "y", "G138": 65, "E142": "y", "E140": 0.03}  # person 1 is 65 in 2030
    s, _, flags = rpm.scenario(cells.get)
    assert [b.current for b in s.ss_alt] == [D(18000), None]
    assert {(f.ref, f.category) for f in flags} == {("Setup!E142", "changed"), ("Setup!E143:E144", "changed")}


@pytest.mark.parametrize(("case", "spousal"), [("y", True), ("n", False)])
def test_the_spousal_setting_follows_the_set_the_plan_uses(case, spousal):
    cells = CELLS | ALT | {"E29": case, "E131": "n", "E142": "y"}
    s, _, flags = rpm.scenario(cells.get)
    assert s.ss_spousal is spousal
    assert [f.message for f in flags if f.ref == "Setup!E142"] == [
        f"automatic spousal benefits are one setting for both sets; followed {'E142' if spousal else 'E131'}"
    ]


def test_the_spousal_difference_is_not_flagged_for_one_person():
    one = {k: v for k, v in CELLS.items() if k not in ("E42", "F47")} | ALT | {"E142": "y", "E131": "n", "E262": "s"}
    assert not any(f.ref == "Setup!E142" for f in rpm.scenario(one.get)[2])


@pytest.mark.parametrize("on", ["y", "n"])
def test_imported_alternative_benefits_open_in_the_editor(on):
    s, settings, _ = rpm.scenario((CELLS | ALT | {"E29": on}).get, federal_index=0.03)
    assert form.build(form.values_of(s, settings)).scenario == s
    assert len(project(s).rows) == 20


# QCDs (Setup D249 switch; streams in columns E and F, rows 250-254)
QCD = {"D249": "y", "E250": "i1", "E251": 75, "E253": 6000, "E254": 4, "F250": "i2", "F251": 76, "F253": 2500, "F254": 3}


def test_qcd_streams_import_on():
    s, _, flags = rpm.scenario((CELLS | QCD).get)
    # IRA 2 belongs to the spouse (F47 `s`, two years younger): age 76 of yours is 74 of theirs
    assert s.qcds == (Qcd("IRA 1", 75, D(6000), 4, True), Qcd("IRA 2", 74, D(2500), 3, True))
    assert {(f.ref, f.category) for f in flags} == {("Setup!D249", "check")}
    assert len(project(s).rows) == 20


def test_qcd_streams_import_off_with_their_inputs():
    s, _, flags = rpm.scenario((CELLS | QCD | {"D249": "n"}).get)
    assert [(q.source, q.amount, q.include) for q in s.qcds] == [("IRA 1", 6000, False), ("IRA 2", 2500, False)]
    assert flags == []
    assert rpm.scenario(CELLS.get)[0].qcds == ()  # no stream entered


def test_a_qcd_from_an_inherited_ira_follows_its_heir_and_a_missing_source_is_flagged():
    cells = CELLS | QCD | {"E241": "y", "E243": 90000, "E244": 70, "E245": "t", "F48": "s", "F250": "h1", "E250": "h2"}
    s, _, flags = rpm.scenario(cells.get)
    assert [q.source for q in s.qcds] == ["Inherited 1"]  # h2 has no balance
    assert [f.category for f in flags if f.ref == "Setup!E250:E254"] == ["not imported"]


def test_a_qcd_with_a_missing_source_is_flagged_even_when_switched_off():
    s, _, flags = rpm.scenario((CELLS | QCD | {"D249": "n", "F250": "h1"}).get)  # no inherited IRA
    assert [q.source for q in s.qcds] == ["IRA 1"]
    assert [f.category for f in flags if f.ref == "Setup!F250:F254"] == ["not imported"]


@pytest.mark.parametrize("on", ["y", "n"])
def test_imported_qcds_open_in_the_editor(on):
    s, settings, _ = rpm.scenario((CELLS | QCD | {"D249": on}).get, federal_index=0.03)
    assert form.build(form.values_of(s, settings)).scenario == s


def test_an_empty_alternative_set_keeps_the_primary_spousal_setting():
    s, _, flags = rpm.scenario((CELLS | {"E29": "y", "E131": "n", "E142": "y"}).get)
    assert (s.ss_case, s.ss_alt, s.ss_spousal) == ("alternate", (), False)
    assert not [f for f in flags if f.ref == "Setup!E142"]


def test_first_year_months_become_birth_months_and_the_alternative_claiming_ages_stay():
    # primary J127 = 9 (birth month 4), J128 = 12 (January); the alternative block's 6 months are not moved into its claiming age (SPEC 9)
    cells = CELLS | ALT | {"J127": 9, "J128": 12, "J138": 6, "J139": 12, "G139": 65}
    s, _, flags = rpm.scenario(cells.get)
    assert [p.birth_month for p in s.people] == [4, 1]
    assert [(b.claim_age, b.claim_months) for b in s.ss] == [(68, 0), (67, 0)]
    assert [(b.claim_age, b.claim_months) for b in s.ss_alt] == [(66, 0), (65, 0)]
    assert [(f.ref, f.category) for f in flags] == [("Setup!J138:J139", "changed")]  # its first-year payment now follows the birth month
    _, _, flags = rpm.scenario((CELLS | ALT | {"J127": 9, "J138": 9}).get)
    assert flags == []


def test_spia_imports_from_rows_150_to_152():
    s, _, flags = rpm.scenario({**CELLS, **SPIA, **LOW, "G152": 85}.get)
    assert s.spia == Spia(D(50000), "taxable", 70, 70, D(6000), 85, D("0.02"), D("0.4"), annuitant=0, survivor=D(1))
    assert [(f.ref, f.category) for f in flags] == [("Setup!I150", "changed")]  # RPM pays on after your death
    assert project(s).rows[5].spia.purchase == D(50000)  # age 70 is the sixth plan year


@pytest.mark.parametrize("code, name", [("i", "IRA 1"), ("r", "Roth 1")])
def test_spia_funding_codes_map_to_person_1s_first_ira_and_roth(code, name):
    s, _, flags = rpm.scenario({**CELLS, **SPIA, "E151": code}.get)
    assert s.spia.funding == name and s.spia.exclusion_ratio == 0
    assert ("Setup!I152", "changed") in [(f.ref, f.category) for f in flags]  # the ratio is taxable-funded only


def test_spia_blank_end_age_is_the_horizon():
    assert rpm.scenario({**CELLS, **SPIA}.get)[0].spia.end_age is None


@pytest.mark.parametrize("off", [{"E150": 0}, {"G150": None}])
def test_spia_with_no_price_or_purchase_age_is_no_spia_and_no_flag(off):
    s, _, flags = rpm.scenario({**CELLS, **SPIA, **off}.get)
    assert s.spia is None and not flags


def test_spia_starting_before_its_purchase_is_clamped_and_flagged():
    s, _, flags = rpm.scenario({**CELLS, **SPIA, "G151": 68}.get)
    assert s.spia.start_age == 70
    assert [(f.ref, f.category) for f in flags if "G151" in f.ref] == [("Setup!G151", "changed")]


def test_spia_ending_before_it_starts_is_left_out():
    s, _, flags = rpm.scenario({**CELLS, **SPIA, "G152": 69}.get)
    assert s.spia is None and ("Setup!G152", "not imported") in [(f.ref, f.category) for f in flags]


def test_imported_spia_keeps_paying_after_person_1_dies():
    s, _, _ = rpm.scenario({**CELLS, **SPIA, **LOW, "F41": 72}.get)  # person 1 dies at 72
    alive = rpm.scenario({**CELLS, **SPIA, **LOW}.get)[0]
    rows = project(s).rows
    assert not rows[-1].household.alive[0] and rows[-1].spia.payment > 0
    assert [r.spia.payment for r in rows] == [r.spia.payment for r in project(alive).rows]  # the full payment, as if alive


def test_spia_parity_quirk_p20_excludes_the_ratio_of_every_payment_with_no_cap():
    """P20: a 5,000 price, 6,000 a year, 40%: the fixed 2,400 stops at the price (third year: 200); parity keeps excluding."""
    spia = Spia(D(5000), "taxable", 70, 70, D(6000), exclusion_ratio=D("0.4"))
    s = replace(rpm.scenario({**CELLS, **SPIA, **LOW}.get)[0], spia=spia)
    taxable = lambda parity: [r.spia.taxable for r in project(replace(s, parity=parity)).rows[5:9]]
    assert taxable(True) == [D(3600)] * 4
    assert taxable(False) == [D(3600), D(3600), D(5800), D(6000)]


def test_spia_parity_quirk_p20_excludes_the_ratio_of_a_payment_grown_by_the_cola():
    s = replace(
        rpm.scenario({**CELLS, **SPIA, **LOW}.get)[0],
        spia=Spia(D(90000), "taxable", 70, 70, D(6000), cola=D("0.1"), exclusion_ratio=D("0.5")),
    )
    rows = project(replace(s, parity=True)).rows[5:7]
    assert [(r.spia.payment, r.spia.taxable) for r in rows] == [(D(6000), D(3000)), (D(6600), D(3300))]


def test_spia_funded_from_a_spouse_owned_ira_is_left_out_and_flagged():
    cells = {**CELLS, **SPIA, **LOW, "E151": "i", "F46": "s"}  # IRA 1 is person 2's; RPM's ages are person 1's
    s, _, flags = rpm.scenario(cells.get)
    assert s.spia is None and ("Setup!E151", "not imported") in [(f.ref, f.category) for f in flags]
    assert not any(f.ref == "Setup!I150" for f in flags)
    assert rpm.scenario({**cells, "F46": "y"}.get)[0].spia.funding == "IRA 1"  # person 1's own IRA still imports


def test_spia_blank_start_age_is_the_purchase_age_with_no_flag():
    s, _, flags = rpm.scenario({**CELLS, **SPIA, "G151": None}.get)
    assert s.spia.start_age == 70 and not any(f.ref == "Setup!G151" for f in flags)


def test_spia_is_left_out_when_person_1_dies_before_the_purchase_age():
    s, _, flags = rpm.scenario({**CELLS, **SPIA, **LOW, "F41": 69}.get)  # bought at 70
    assert s.spia is None and [(f.ref, f.category) for f in flags if "F41" in f.ref] == [("Setup!F41", "not imported")]
    assert not any(f.ref == "Setup!I150" for f in flags)
    assert rpm.scenario({**CELLS, **SPIA, **LOW, "F41": 70}.get)[0].spia is not None  # dies at the end of the purchase year


@pytest.mark.parametrize(
    "ref, value",
    [("E150", -1), ("G150", -5), ("I150", -1), ("I151", -1), ("I151", -2), ("I152", 1.1), ("I152", -0.1)],
)
def test_spia_cells_the_engine_refuses_leave_it_out_instead_of_stopping_the_import(ref, value):
    s, _, flags = rpm.scenario({**CELLS, **SPIA, ref: value}.get)
    assert s.spia is None and (f"Setup!{ref}", "not imported") in [(f.ref, f.category) for f in flags]
    assert not any(f.ref == "Setup!I150" and f.category == "changed" for f in flags)


def test_shares_outside_zero_to_one_are_clamped_and_flagged():
    net = D(str(CELLS["E273"])) - D(str(CELLS.get("E274") or 0))
    s, _, flags = rpm.scenario({**CELLS, "E276": float(net * D("1.38")), "E277": float(net * 2)}.get)
    assert s.allocation is None and s.qualified_share == 1  # 0 undistributed, no tax-exempt -> no allocation
    assert {(f.ref, f.category) for f in flags} == {("Setup!E276", "changed"), ("Setup!E277", "changed")}


def test_entered_conversions_and_withdrawals_import_to_the_cent():
    """RPM's entered amounts are often formula results (150573.97344); the import keeps cents."""
    s = rpm.scenario({**CELLS, "E329": "e", "C344": 9000.61534, "C345": 9000.4, "D344": 1500.005}.get)[0]
    assert s.conversions.entered[:2] == ((s.start_year, D("9000.62")), (s.start_year + 1, D("9000.40")))
    assert s.conversions.withdrawals[0] == (s.start_year, D("1500.01"))
