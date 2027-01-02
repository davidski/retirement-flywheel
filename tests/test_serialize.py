"""Scenario JSON (SPEC 11): round trip of every Scenario field type, and the load boundary."""

import dataclasses
import json
import typing
from decimal import Decimal as D
from pathlib import Path

import pytest

from flywheel.app import store
from flywheel.engine import (
    AcaConfig,
    Account,
    Allocation,
    ClassReturns,
    Event,
    IncomeStream,
    Inherited,
    LawChange,
    MedicareConfig,
    Mix,
    Person,
    Scenario,
    Spia,
    SSBenefit,
    StateRules,
    Withdrawal,
    derive_baseline,
    project,
)
from flywheel.engine.compare import Settings
from flywheel.engine.conversions import Contribution, Conversions, Fill, Qcd, Schedule
from flywheel.engine.core import Expense
from flywheel.engine.income import first_benefit
from flywheel.engine.serialize import dumps, from_data, loads, to_data

NAMES = ["ira1", "ira2", "roth1", "conv", "inh1", "inh2"]
MIX = Mix(D("0.5"), D("0.25"))
TAXABLE_MIX = Mix(D("0.4"), D("0.2"), D("0.1"))  # tax-exempt bonds: the taxable account only
SINK = Scenario(
    start_year=2026,
    years=20,
    round_to=D("0.01"),
    federal_index=D("0.025"),
    parity=True,
    exclude_taxes=True,
    single_year=2046,
    people=(Person(1962, rmd_start_age=75, qcd_offset=D("123.45"), birth_month=4), Person(1965, death_age=80)),
    accounts=(
        Account(
            "ira1",
            "ira",
            D("100000.10"),
            D("0.05"),
            withdrawals=(Withdrawal(D(1000), D("0.03"), 65, 80), Withdrawal(D(500), D(0), 70)),
            contribution=Contribution(D(2000), D("0.01"), 60, 64),
            spouse_birth_year=1965,
        ),
        Account("ira2", "ira", D(50000), D("0.04"), owner=1),
        Account("roth1", "roth", D(30000), D("0.06"), contribution=Contribution(D(500))),
        Account("conv", "roth", D(1000), D("0.06"), withdrawals=(Withdrawal(D(100)),)),
        Account(
            "inh1",
            "ira",
            D(20000),
            D("0.03"),
            inherited=Inherited(2024, "ten_year", None, (D("0.05"),) * 9 + (D(1),)),
            withdrawals=(Withdrawal(D(300), D(0), 64, 70),),
        ),
        Account(
            "inh2", "ira", D(10000), D("0.03"), owner=1, inherited=Inherited(2030), include=False
        ),  # default 1/10 .. 1/1 schedule; switched off
    ),
    taxable_balance=D(250000),
    taxable_basis=D(180000),
    taxable_return=D("0.035"),
    qualified_share=D("0.4"),
    living_expenses=D(60000),
    inflation=D("0.02"),
    steps=((70, D("-0.1")), (80, D("-0.05"))),
    temporary_expenses=(Expense(D(12000), 2026, 2030),),
    expense_adjustments=((2027, D("-1500.5")),),
    agi_adjustments=((2028, D(2500)), (2029, D(-300))),
    auto_withdrawals=True,
    taxable_minimum=D(10000),
    withdrawal_order=("ira2", "ira1", "roth1"),
    ss=(SSBenefit(0, D(30000), 67, 3, 800, D("0.02"), None, D(1200), 62, 70), SSBenefit(1, D(20000), current=D(18000))),
    ss_spousal=True,
    ss_cut=(D("0.2"), 2034),
    ss_tax_ends=2040,
    incomes=(
        IncomeStream("pension", D(12000), D("0.01"), 65, 90, 0, D("0.5")),
        IncomeStream("pension", D(1)),
        IncomeStream("other", D(500), D("-0.02"), owner=1),
        IncomeStream("other", D(7)),
        IncomeStream("earned", D(40000), D(0), 60, 64),
    ),
    states=(
        StateRules(
            "Statia",
            flat_rate=D("0.05"),
            flat_base="taxable",
            deduction="itemized",
            include=(("ss", D(0)), ("pension1", D("0.5"))),
            agi_adjustments=((2027, D(1000)),),
        ),
        StateRules(
            "Otherland",
            brackets=((D(0), D("0.02")), (D(20000), D("0.04"))),
            brackets_mfj=((D(0), D("0.02")), (D(40000), D("0.04"))),
            standard_deduction=D(5000),
            exemption=D(1000),
            escalation=D("0.02"),
        ),
    ),
    state_move_year=2032,
    conversions=Conversions("ira1", "conv", entered=((2026, D("1000.5")), (2027, D(2000))), withdrawals=((2030, D(500)),)),
    qcds=(Qcd("ira1", 71, D(1000), 3, include=False),),
    medicare=MedicareConfig((D(1), D(2)), True, D(30), True, False, ((2030, D(100)),)),
    aca=AcaConfig((D(9000), D(0)), D("0.05"), ((2030, 0, D(11000)),), True),
    spia=Spia(D(20000), "ira2", 70, 71, D(1500), 90, D("0.02"), D(0), 1, D("0.5")),
    events=(Event(70, 1, D(5000), D(1000), D(200), "gift"), Event(75, include=False)),
    itemized=D(30000),
    itemized_change=D("0.01"),
    itemized_end_year=2040,
    allocation=Allocation(
        "c",
        "r-t",
        ClassReturns(D("0.07"), D("0.03"), D("0.02"), D("0.01")),
        {"taxable": TAXABLE_MIX, **{n: MIX for n in NAMES}},
        D("0.6"),
        70,
        {n: Mix(D("0.3")) for n in ["taxable", *NAMES]},
        D("0.4"),
        D("0.1"),
        D("0.2"),
    ),
    base_withdrawal_adjust=(("ira1", 0, D(-500)),),
    ss_alt=(SSBenefit(0, D(24000), 70),),
    ss_alt_cut=(D("0.2"), 2032),
    ss_case="alternate",
    law_change=LawChange(
        2030, (D("0.1"),) * 7, tuple(D(i * 10000) for i in range(1, 7)), tuple(D(i * 20000) for i in range(1, 7)), D(12000), D(24000)
    ),
)
SINK2 = dataclasses.replace(  # the other conversion form, a stretch inherited IRA, a taxable-funded SPIA
    SINK,
    conversions=Conversions(
        "ira1", "conv", schedule=Schedule(D(5000), D("0.1"), 65, 75), fills=(Fill("agi", D(90000), 66, 74, D("0.02")),)
    ),
    accounts=SINK.accounts[:4] + (dataclasses.replace(SINK.accounts[4], inherited=Inherited(2024, "stretch", 65)),) + SINK.accounts[5:],
    spia=Spia(D(20000), "taxable", 70, 71, D(1500), exclusion_ratio=D("0.3")),
)
SETTINGS = Settings(
    D("0.025"),
    D("0.22"),
    D("16.5"),
    (("taxable", D("0.04")), ("ira1", D("0.05"))),
    heirs_pattern="rmd",
    heirs_discount=D("0.015"),
    heirs_age=45,
)


def classes(t, out):
    """Dataclasses reachable through the annotations of `t`."""
    if dataclasses.is_dataclass(t):
        if t not in out:
            out.add(t)
            for h in typing.get_type_hints(t).values():
                classes(h, out)
    else:
        for a in typing.get_args(t):
            classes(a, out)
    return out


def touched(v, out):
    """(class, field) pairs of `v` holding a non-default value."""
    if dataclasses.is_dataclass(v):
        for f in dataclasses.fields(v):
            x, d = (
                getattr(v, f.name),
                f.default
                if f.default is not dataclasses.MISSING
                else (f.default_factory() if f.default_factory is not dataclasses.MISSING else dataclasses.MISSING),
            )
            if x != d:
                out.add((type(v).__name__, f.name))
            touched(x, out)
    elif isinstance(v, (tuple, list)):
        for x in v:
            touched(x, out)
    elif isinstance(v, dict):
        for x in v.values():
            touched(x, out)


def test_sink_sets_every_field():
    """The fixtures below only prove a round trip for the fields they set: all of them are set."""
    seen = set()
    for x in (SINK, SINK2, SETTINGS):
        touched(x, seen)
    want = {(c.__name__, f.name) for c in classes(Scenario, set()) | classes(Settings, set()) for f in dataclasses.fields(c)}
    assert sorted(want - seen) == []


@pytest.mark.parametrize("obj", [SINK, SINK2])
def test_round_trip_scenario(obj):
    text = dumps(obj, SETTINGS)
    back, settings = loads(text)
    assert back == obj and settings == SETTINGS
    assert dumps(back, settings) == text  # stable
    # every Decimal came back as the same digits, not merely an equal value
    assert repr(back.accounts[0].balance) == "Decimal('100000.10')"
    assert back.accounts[5].inherited.schedule == obj.accounts[5].inherited.schedule
    assert [repr(x) for x in back.accounts[5].inherited.schedule] == [repr(x) for x in obj.accounts[5].inherited.schedule]


def test_include_is_written_only_when_off_and_a_file_without_it_loads_included():
    doc = json.loads(dumps(SINK))["scenario"]["accounts"]
    assert ["include" in a for a in doc] == [False] * 5 + [True] and doc[5]["include"] is False
    on = dataclasses.replace(SINK, accounts=tuple(dataclasses.replace(a, include=True) for a in SINK.accounts))
    assert not any("include" in a for a in json.loads(dumps(on))["scenario"]["accounts"])  # old and new files are byte-compatible
    assert all(a.include for a in loads(dumps(on))[0].accounts)


def test_a_qcd_stream_writes_include_only_when_off():
    doc = json.loads(dumps(SINK))["scenario"]
    assert [x["include"] for x in doc["qcds"]] == [False] and loads(dumps(SINK))[0] == SINK
    on = dataclasses.replace(SINK, qcds=tuple(dataclasses.replace(q, include=True) for q in SINK.qcds))
    assert not any("include" in x for x in json.loads(dumps(on))["scenario"]["qcds"])  # as before the switch
    assert all(q.include for q in loads(dumps(on))[0].qcds)


def test_an_event_writes_include_only_when_off():
    doc = json.loads(dumps(SINK))["scenario"]["events"]
    assert ["include" in e for e in doc] == [False, True] and doc[1]["include"] is False and loads(dumps(SINK))[0] == SINK
    on = dataclasses.replace(SINK, events=tuple(dataclasses.replace(e, include=True) for e in SINK.events))
    assert not any("include" in e for e in json.loads(dumps(on))["scenario"]["events"])  # as before the switch
    assert all(e.include for e in loads(dumps(on))[0].events)


def test_decimals_are_strings_in_the_file():
    doc = json.loads(dumps(SINK))
    assert doc["scenario"]["taxable_balance"] == "250000"
    assert doc["scenario"]["accounts"][0]["rate"] == "0.05"
    assert doc["scenario"]["parity"] is True and doc["scenario"]["ss_cut"] == ["0.2", 2034]


def doc(**over):
    d = json.loads(dumps(SINK))
    d["scenario"].update(over)
    return json.dumps(d)


@pytest.mark.parametrize(
    "text, msg",
    [
        ("not json", "not valid JSON"),
        ("[1]", "not a Retirement Flywheel"),
        ('{"format": "other", "version": 1, "scenario": {}}', "not a Retirement Flywheel"),
        (doc().replace('"version": 1', '"version": 2'), "version"),
        (doc().replace('"version": 1', '"version": true'), "version"),  # True == 1 in Python
        (doc().replace('"version": 1', '"version": 1.0'), "version"),
        (doc(taxable_balance=250000), "taxable_balance: expected a decimal string"),  # a JSON number is never exact
        (doc(taxable_balance="1e999"), "out of range"),
        (doc(taxable_balance="NaN"), "out of range"),
        (doc(taxable_balance="1" * 70), "decimal longer than 64 characters"),
        (doc(start_year=True), "start_year: expected an integer"),
        (doc(start_year="2026"), "start_year: expected an integer"),
        (doc(parity=1), "parity: expected bool"),
        (doc(surprise=1), "unknown fields"),
        (doc(years=0), "invalid scenario: years: 1 to 40$"),  # the rule named, not the scenario dumped
        (doc(years=None), "years: expected an integer"),
        (doc(people=[]), "invalid scenario"),
        (doc(ss_cut=["0.2"]), "expected 2 items"),
        (doc(accounts={}), "expected a list"),
        (doc(accounts=[{"name": "x"}]), "invalid Account"),  # required fields missing
        ('{"format": "flywheel-scenario", "version": 1, "scenario": {"years": 1, "years": 2}}', "duplicate keys"),
        ('{"format": "flywheel-scenario", "version": 1, "scenario": {"inflation": NaN}}', "not allowed"),
        ("[" * 5000, "not valid JSON"),
    ],
)
def test_load_rejects(text, msg):
    with pytest.raises(ValueError, match=msg):
        loads(text)


def test_load_defaults_and_settings_are_optional():
    d = json.loads(dumps(SINK))
    del d["settings"], d["scenario"]["inflation"]
    s, settings = loads(json.dumps(d))
    assert s.inflation == 0 and settings == Settings()
    d["extra"] = 1
    with pytest.raises(ValueError, match="exactly"):
        loads(json.dumps(d))


def test_old_settings_without_the_heirs_projection_fields_load_with_defaults():
    """Files saved before milestone 7 carry only the four original settings; the rest default (SPEC 9.3)."""
    d = json.loads(dumps(SINK, SETTINGS))
    d["settings"] = {"discount_rate": "0.025", "heirs_rate": "0.22", "heirs_divisor": "16.5", "heirs_returns": [["taxable", "0.04"]]}
    _, settings = loads(json.dumps(d))
    assert settings == Settings(D("0.025"), D("0.22"), D("16.5"), (("taxable", D("0.04")),))
    assert (settings.heirs_pattern, settings.heirs_discount, settings.heirs_age) == ("even", None, 50)


def test_dump_rejects_nonfinite():
    with pytest.raises(ValueError, match="finite"):
        to_data(D("NaN"))
    with pytest.raises(TypeError):
        from_data(float, 1.0)


def test_store_save_load_names(tmp_path):
    assert store.names(tmp_path) == []
    path = store.save("Our plan 1", SINK, SETTINGS, tmp_path)
    assert path == tmp_path / "Our plan 1.json" and not list(tmp_path.glob("*.tmp"))
    assert store.load("Our plan 1", tmp_path) == (SINK, SETTINGS)
    store.save("Our plan 1", SINK2, folder=tmp_path)  # replaces
    assert store.load("Our plan 1", tmp_path) == (SINK2, Settings())
    store.save("another", SINK, folder=tmp_path)
    (tmp_path / "junk name!.json").write_text("{}", encoding="utf-8")
    assert store.names(tmp_path) == ["another", "Our plan 1"]  # case ignored


@pytest.mark.parametrize(
    "name", ["", ".hidden", "../x", "a/b", "a\\b", "x" * 65, "a\nb", " lead", "CON", "nul", "Com1", "lpt9.notes", "aux.x"]
)
def test_store_rejects_names(tmp_path, name):
    with pytest.raises(ValueError, match="invalid scenario name"):
        store.save(name, SINK, folder=tmp_path)
    with pytest.raises(ValueError, match="invalid scenario name"):
        store.load(name, tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_store_refuses_huge_or_bad_files(tmp_path):
    (tmp_path / "big.json").write_text(" " * (store.MAX_BYTES + 1), encoding="utf-8")
    (tmp_path / "bad.json").write_text("{", encoding="utf-8")
    with pytest.raises(ValueError, match="too large"):
        store.load("big", tmp_path)
    with pytest.raises(ValueError, match="not valid JSON"):
        store.load("bad", tmp_path)
    with pytest.raises(FileNotFoundError):
        store.load("missing", tmp_path)


def test_store_default_dir_from_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("FLYWHEEL_SCENARIOS", str(tmp_path / "mine"))
    store.save("s", SINK)
    assert (tmp_path / "mine" / "s.json").exists() and store.names() == ["s"]


UNSAVABLE = [  # Decimals that `loads` refuses: a float's 68 digits, an exponent past 15
    dataclasses.replace(SINK, inflation=D(0.0001)),
    dataclasses.replace(SINK, living_expenses=D("1E16")),
]


@pytest.mark.parametrize("bad", UNSAVABLE)
def test_dumps_refuses_what_loads_refuses(bad):
    with pytest.raises(ValueError, match="cannot save"):
        dumps(bad)
    with pytest.raises(ValueError, match="cannot save"):
        dumps(SINK, Settings(heirs_returns=(("taxable", D(0.0001)),)))


@pytest.mark.parametrize("bad", UNSAVABLE)
def test_store_keeps_the_good_file_when_save_is_refused(tmp_path, bad):
    path = store.save("keep", SINK, folder=tmp_path)
    before = path.read_text(encoding="utf-8")
    with pytest.raises(ValueError, match="cannot save"):
        store.save("keep", bad, folder=tmp_path)
    assert path.read_text(encoding="utf-8") == before and store.load("keep", tmp_path)[0] == SINK
    assert [p.name for p in tmp_path.iterdir()] == ["keep.json"]  # no temp file left


def test_store_refuses_symlinks(tmp_path):
    out, folder = tmp_path / "outside", tmp_path / "scenarios"
    out.mkdir()
    folder.mkdir()
    secret = store.save("secret", SINK, folder=out)
    (folder / "link.json").symlink_to(secret)
    (folder / "dangling.json.tmp").symlink_to(out / "nowhere")
    with pytest.raises(ValueError, match="not a plain file"):
        store.load("link", folder)
    before = secret.read_text(encoding="utf-8")
    with pytest.raises(ValueError, match="not a plain file"):
        store.save("link", SINK2, folder=folder)  # would otherwise be replaced or written through
    with pytest.raises(ValueError, match="not a plain file"):
        store.save("dangling", SINK, folder=folder)  # its temp file is a symlink
    assert secret.read_text(encoding="utf-8") == before and not (out / "nowhere").exists()
    assert store.names(folder) == []  # a symlink is not a scenario
    store.save("plain", SINK, folder=folder)  # the folder still works
    assert store.names(folder) == ["plain"]


def test_store_folder_may_itself_be_a_symlink(tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    (tmp_path / "alias").symlink_to(real)
    store.save("s", SINK, folder=tmp_path / "alias")
    assert store.load("s", tmp_path / "alias")[0] == SINK and (real / "s.json").exists()


def test_store_refuses_a_scenario_too_large_to_load(tmp_path):
    path = store.save("big", SINK, folder=tmp_path)
    before = path.read_text(encoding="utf-8")
    huge = dataclasses.replace(SINK, steps=((70, D("0.0123456789")),) * 30000)
    with pytest.raises(ValueError, match="cannot save"):
        store.save("big", huge, folder=tmp_path)
    assert path.read_text(encoding="utf-8") == before and [p.name for p in tmp_path.iterdir()] == ["big.json"]


def test_default_dir_follows_xdg(tmp_path, monkeypatch):
    from flywheel.app.store import default_dir

    monkeypatch.setattr(store.sys, "platform", "linux")
    for k in ("FLYWHEEL_SCENARIOS", "XDG_DATA_HOME"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    new = tmp_path / ".local" / "share" / "flywheel" / "scenarios"
    assert default_dir() == new
    monkeypatch.setenv("XDG_DATA_HOME", "relative/ignored")
    assert default_dir() == new
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    assert default_dir() == tmp_path / "data" / "flywheel" / "scenarios"
    monkeypatch.setenv("FLYWHEEL_SCENARIOS", str(tmp_path / "x"))
    assert default_dir() == tmp_path / "x"


def test_default_dir_on_windows_is_localappdata(tmp_path, monkeypatch):
    monkeypatch.setattr(store.sys, "platform", "win32")
    monkeypatch.delenv("FLYWHEEL_SCENARIOS", raising=False)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "ignored"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    assert store.default_dir() == tmp_path / "Local" / "flywheel" / "scenarios"
    monkeypatch.delenv("LOCALAPPDATA")
    monkeypatch.setenv("HOME", str(tmp_path))
    assert store.default_dir() == tmp_path / "AppData" / "Local" / "flywheel" / "scenarios"
    monkeypatch.setenv("FLYWHEEL_SCENARIOS", str(tmp_path / "x"))
    assert store.default_dir() == tmp_path / "x"


def test_pages_show_the_folder_with_a_tilde(tmp_path, monkeypatch):
    from pathlib import Path

    from flywheel.app.web import shown

    monkeypatch.setenv("HOME", str(tmp_path))
    assert shown(tmp_path / ".local" / "share" / "flywheel" / "scenarios") == "~/.local/share/flywheel/scenarios"
    assert shown(Path("/srv/plans")) == "/srv/plans"


def test_a_file_with_the_old_per_person_account_names_loads_renamed():
    from flywheel.app import form

    b = form.build(form.DEFAULTS)
    text = dumps(b.scenario, b.settings)
    for new, old in (("IRA 1", "P1 IRA"), ("Roth 1", "P1 Roth"), ("IRA 2", "P2 IRA"), ("Roth 2", "P2 Roth")):
        text = text.replace(f'"{new}"', f'"{old}"')  # accounts, conversion source and target, allocation keys
    assert '"P1 IRA"' in text and '"IRA 1"' not in text
    assert loads(text) == (b.scenario, b.settings)


def test_old_file_without_adjustments_loads_with_none():
    d = json.loads(dumps(SINK))
    del d["scenario"]["expense_adjustments"], d["scenario"]["agi_adjustments"]
    s, _ = loads(json.dumps(d))
    assert s.expense_adjustments == () and s.agi_adjustments == ()


# --- the dropped ss_baseline field ---------------------------------------------------------------------------

BASE_SS, PLAN_SS = (SSBenefit(0, D(30000), 65, cola=D(0)),), (SSBenefit(0, D(30000), 70, cola=D(0)),)


def old_file(**ss_fields):
    """A file as written before `ss_baseline` was dropped: the plan's benefits in `ss`, the override beside them."""
    sc = Scenario(
        start_year=2026,
        years=3,
        round_to=D(1),
        people=(Person(1962),),
        accounts=(Account("ira1", "ira", D(500000), D("0.04")),),
        taxable_balance=D(100000),
        taxable_return=D("0.02"),
        qualified_share=D(0),
        living_expenses=D(30000),
        ss=PLAN_SS,
        ss_cut=(D("0.2"), 2027),
    )
    doc = json.loads(dumps(sc, SETTINGS))
    doc["scenario"].update({"ss_baseline": to_data(BASE_SS)} | ss_fields)
    return sc, json.dumps(doc)


def test_an_old_ss_baseline_loads_as_primary_baseline_and_alternate_plan():
    sc, text = old_file()
    s, st = loads(text)
    assert (s.ss, s.ss_cut, s.ss_alt, s.ss_alt_cut, s.ss_case) == (BASE_SS, sc.ss_cut, PLAN_SS, sc.ss_cut, "alternate")
    assert not hasattr(s, "ss_baseline") and st == SETTINGS
    # the old figures: the plan on `ss`, the baseline on `ss_baseline`, both under the one cut
    old_plan = project(dataclasses.replace(sc, ss_alt=(), ss_case="primary"))
    old_base = project(derive_baseline(dataclasses.replace(sc, ss=BASE_SS)))
    assert project(s).rows == old_plan.rows and project(derive_baseline(s)).rows == old_base.rows
    assert project(s).rows != project(derive_baseline(s)).rows  # the two really differ
    assert loads(dumps(s, st)) == (s, st)  # and the file is saved in the new form


@pytest.mark.parametrize("value", [None, "same"])
def test_an_old_ss_baseline_that_is_null_or_equal_to_ss_is_just_dropped(value):
    sc, text = old_file(ss_baseline=to_data(PLAN_SS) if value else None)
    assert loads(text)[0] == sc


@pytest.mark.parametrize(
    "extra",
    [{"ss_case": "alternate"}, {"ss_case": "none"}, {"ss_alt": to_data(PLAN_SS)}, {"ss_alt_cut": ["0.1", 2030]}],
)
def test_an_old_ss_baseline_that_would_lose_data_is_refused(extra):
    with pytest.raises(ValueError, match="ss_baseline"):
        loads(old_file(**extra)[1])


def _kept(old, new, path="$"):
    """Every value in `old` is in `new` unchanged; `new` may add fields (with their defaults)."""
    if isinstance(old, dict):
        assert isinstance(new, dict), path
        for k, v in old.items():
            assert k in new, f"{path}.{k}: dropped or renamed"
            _kept(v, new[k], f"{path}.{k}")
    elif isinstance(old, list):
        assert isinstance(new, list) and len(new) == len(old), path
        for i, (a, b) in enumerate(zip(old, new)):
            _kept(a, b, f"{path}[{i}]")
    else:
        assert old == new, f"{path}: {old!r} became {new!r}"


def test_a_frozen_version_1_file_still_loads_with_every_value_kept():
    """tests/scenario_v1.json was saved once and is never regenerated. A failure here means a change breaks saved
    files: until app v1.0, add an in-place fix to serialize._upgrade_v1; after it, bump VERSION and add an UPGRADES step."""
    text = (Path(__file__).parent / "scenario_v1.json").read_text(encoding="utf-8")
    scenario, settings = loads(text)
    old, new = json.loads(text), json.loads(dumps(scenario, settings))
    # The first-year months become the birth month (SPEC 9); every claiming age stays.
    assert [b.pop("first_months") for b in old["scenario"]["ss"] + old["scenario"]["ss_alt"]] == [9, 12, 12]
    old["scenario"]["people"][0]["birth_month"], old["scenario"]["people"][1]["birth_month"] = 4, 1
    conv = old["scenario"]["conversions"]  # one fill becomes a list of one (SPEC 7.6.2)
    one = conv.pop("fill")
    conv["fills"] = [one] if one else []
    _kept(old["scenario"], new["scenario"], "scenario")
    _kept(old["settings"], new["settings"], "settings")
    # The plan uses the alternate set (12 months there, 9 in the primary set). Its first benefit year now pays 9/12 of the
    # year (born April, 70 in April 2032); every later year is what it was to the cent.
    paid = {r.year: r.household.ss[0] for r in project(scenario).rows}
    assert paid[2032] == D("20108.75")  # was 26811.67
    assert [paid[y] for y in range(2033, 2038)] == [D(x) for x in ("27347.90", "27894.86", "28452.76", "29021.82", "29602.26")]


def test_a_newer_file_names_the_app_that_saved_it():
    d = json.loads(dumps(SINK)) | {"version": 99, "app_version": "v9.9.9"}
    with pytest.raises(ValueError, match=r"saved by Retirement Flywheel v9.9.9; update this app"):
        loads(json.dumps(d))
    del d["app_version"]
    with pytest.raises(ValueError, match="saved by a newer Retirement Flywheel"):
        loads(json.dumps(d))


def test_app_version_is_written_when_given_and_ignored_on_load():
    text = dumps(SINK, SETTINGS, "v1.2.3")
    assert json.loads(text)["app_version"] == "v1.2.3" and loads(text) == (SINK, SETTINGS)
    assert "app_version" not in json.loads(dumps(SINK, SETTINGS))


# ---- files from before the claiming age took months (SPEC 9) ------------------------------------------------------


def months_file(ss, alt=(), people=2):
    """A version-1 file as saved then: whole-year claiming ages and first-year months per benefit, no birth months.
    Each benefit is (owner, claim age, months) or (owner, claim age, months, current)."""
    sc = Scenario(
        start_year=2026,
        years=4,
        round_to=D("0.01"),
        people=(Person(1962), Person(1964))[:people],
        accounts=(),
        taxable_balance=D(0),
        taxable_return=D(0),
        qualified_share=D(0),
        living_expenses=D(0),
    )
    doc = json.loads(dumps(sc))
    benefit = lambda owner, age, m, cur=None: {
        "owner": owner, "pia": "24000", "claim_age": age, "fra_months": None, "first_months": m, "cola": "0",
        "current": cur, "extra": "0", "extra_start": 0, "extra_end": None,
    }  # fmt: skip
    doc["scenario"]["ss"] = [benefit(*b) for b in ss]
    doc["scenario"]["ss_alt"] = [benefit(*b) for b in alt]
    doc["scenario"]["ss_case"] = "alternate" if alt else "primary"
    for p in doc["scenario"]["people"]:
        del p["birth_month"]
    return json.dumps(doc)


def ss_of(s, i=0):
    return [(b.owner, b.claim_age, b.claim_months) for b in (s.ss_alt if s.ss_case == "alternate" else s.ss)][i]


def test_first_year_months_become_the_birth_month_and_the_figures_stay():
    s, _ = loads(months_file([(0, 65, 9), (1, 67, 12)]))
    assert [p.birth_month for p in s.people] == [4, 1] and s.ss[0].claim_months == 0 and s.ss[0].claim_age == 65
    # born 1962 in April, 65y 0m: April 2027, 9 months of a benefit 24 months early (FRA 67): 24,000 x (1 - 24 x 5/9%) = 20,800
    assert [r.household.ss[0] for r in project(s).rows] == [0, D(15600), D(20800), D(20800)]
    assert "first_months" not in dumps(s, SETTINGS)


def test_the_birth_month_comes_from_the_alternate_set_when_only_it_holds_the_benefit():
    s, _ = loads(months_file([(0, 65, 9)], [(1, 67, 3)]))
    assert [p.birth_month for p in s.people] == [4, 10]
    assert ss_of(s) == (1, 67, 0)  # no primary benefit for person 2: nothing to move


@pytest.mark.parametrize("alt_months", [9, 6, 12, 1])
def test_an_alternate_set_keeps_its_claiming_age_and_its_first_year_follows_the_birth_month(alt_months):
    s, _ = loads(months_file([(0, 67, 9)], [(0, 67, alt_months)]))
    assert s.people[0].birth_month == 4 and ss_of(s) == (0, 67, 0)
    # born April: claiming at 67 starts in April 2029 whatever the alternate set's months were; the next year is in full
    assert first_benefit(s.people[0], s.ss_alt[0]) == (1962 + 67, 4)


def test_a_started_alternate_benefit_keeps_its_claiming_age():
    s, _ = loads(months_file([(0, 67, 9)], [(0, 70, 6, "18000")]))
    assert ss_of(s) == (0, 70, 0)


def test_a_bad_first_year_months_in_an_old_file_is_refused():
    with pytest.raises(ValueError, match="first_months"):
        loads(months_file([(0, 67, 13)]))


def test_a_closed_string_field_refuses_a_value_outside_its_set():
    sc, _ = loads((Path(__file__).parent / "scenario_v1.json").read_text())
    with pytest.raises(ValueError) as e:
        dataclasses.replace(sc, accounts=(dataclasses.replace(sc.accounts[0], kind="iras"), *sc.accounts[1:]))
    assert str(e.value) == "invalid value at scenario.accounts[0].kind: 'iras' is not one of 'ira', 'roth'"
    with pytest.raises(ValueError, match="invalid type at scenario.years: Decimal amounts and rates, int ages and years"):
        dataclasses.replace(sc, years="5")
