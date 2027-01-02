"""HTTP routes (SPEC 11.1) through Starlette's TestClient, on a temp scenario folder."""

import csv
import io
import os
import re
from dataclasses import replace
from decimal import Decimal as D
from html import unescape
from pathlib import Path

import pytest
from markupsafe import escape
from starlette.testclient import TestClient

from flywheel.app import form, store, views, web
from flywheel.app.web import EXAMPLE, create_app
from flywheel.engine import StateRules

NAME = store.slug(EXAMPLE)


@pytest.fixture
def c(tmp_path):
    return TestClient(create_app(tmp_path / "scn"), base_url="http://127.0.0.1:8765")


@pytest.fixture
def opened(c):
    c.get("/")  # first run seeds the example
    return c


def edit(c, tab="setup", **kw):
    return c.post(f"/s/{NAME}/edit", data={"_tab": tab, **kw})


def test_library_first_run_seeds_the_example_and_shows_the_notice(c):
    r = c.get("/")
    assert r.status_code == 200 and EXAMPLE in r.text and "not financial or tax advice" in r.text
    assert store.names(c.app.folder) == [EXAMPLE]
    assert "Before you start" not in r.text and "Thank you, BigFoot" in r.text  # the intro stands in for the notice
    assert r.cookies.get("flywheel_notice") == "1"  # so other pages skip it, and deleting the example does not reseed it
    s, _ = store.load(EXAMPLE, folder=c.app.folder)
    assert f"{s.start_year}–{s.start_year + s.years - 1}" in r.text


def test_results_link_down_to_downloads_and_wrap_the_year_table_for_its_export(opened):
    html = opened.get(f"/s/{NAME}/results").text
    assert '<a href="#h-dl">' in html and 'id="h-dl"' in html
    assert '<div class="tfig"><div class="scroll"><table class="years">' in html


def test_present_value_names_its_rate_and_the_chart_names_its_dollars(opened):
    html = opened.get(f"/s/{NAME}/results").text
    assert "present value at 3% a year" in html
    assert "Balances, plan minus baseline, today&#x27;s dollars" in html
    opened.post(f"/s/{NAME}/dollars", data={"mode": "nominal"})
    html = opened.get(f"/s/{NAME}/results").text
    assert "nominal dollars" in html and "present value at" not in html and "Balances, plan minus baseline, nominal dollars" in html


@pytest.mark.parametrize("tab", ["setup", "conversions", "detail", "results", "cashflow", "compare"])
def test_every_tab_renders_with_the_summary_strip(opened, tab):
    r = opened.get(f"/s/{NAME}/{tab}")
    assert r.status_code == 200
    assert 'id="strip"' in r.text and "Plan minus baseline" in r.text
    assert 'aria-current="page"' in r.text and r.text.count("<h1") == 1


@pytest.mark.parametrize("chart", list(views.CHARTS))
def test_every_chart_has_a_table_alternative(opened, chart):
    r = opened.get(f"/s/{NAME}/results?chart={chart}")
    assert r.status_code == 200 and "<svg" in r.text and "Chart data as a table" in r.text
    assert r.text.count('<th scope="row">') >= 30  # a row per year in the data table


@pytest.mark.parametrize("chart", [c for c in views.CHARTS if c not in views.BOTH])
def test_every_other_chart_can_show_the_baseline(opened, chart):
    plan = opened.get(f"/s/{NAME}/results?chart={chart}").text
    r = opened.get(f"/s/{NAME}/results?chart={chart}&show=baseline")
    assert r.status_code == 200 and 'aria-label="Baseline: ' in r.text
    assert 'href="?chart=rmds&amp;cols=overview&amp;show=baseline#charts"' in r.text or chart == "rmds"  # the picker keeps the view
    assert r.text.split("<svg", 1)[1] != plan.split("<svg", 1)[1] or chart in ("taxable_ss", "expense_share")  # baseline's own figures


def test_cash_flow_shows_the_whole_plan_or_one_year_and_follows_the_dollars_toggle(opened):
    whole = opened.get(f"/s/{NAME}/cashflow").text
    assert "Whole plan, 2027–2056" in whole and "today&#39;s dollars" in whole and "Inflation" in whole
    assert re.search(r'<svg[^>]*role="group"[^>]*aria-label="Cash flow', whole) and "start + in − out = end" in whole
    assert re.search(r'<polygon[^>]*data-tip="[^"]*Taxable to [^"]*\n[^"]*Whole plan, 2027–2056"', whole)  # an arrow's hover tip
    assert all(f'<th scope="row">{row}</th>' in whole for row in ("Taxable", "IRAs", "Roth IRAs", "Portfolio"))
    assert f'<a href="/s/{NAME}/cashflow" data-label="Cash flow" aria-current="page">Cash flow</a>' in whole
    one = opened.get(f"/s/{NAME}/cashflow?year=2031").text
    assert '<option value="2031" selected>' in one and "Whole plan, " not in one and "Inflation" not in one
    assert "Whole plan, 2027" in opened.get(f"/s/{NAME}/cashflow?year=1999").text  # an unknown year is the whole plan
    for odd in ("²", "٢٠٣١", "+2031", " 2031"):  # digits or signs int() accepts or str.isdigit() passes: not a year
        r = opened.get(f"/s/{NAME}/cashflow", params={"year": odd})
        assert r.status_code == 200 and "Whole plan, 2027" in r.text, odd
    opened.post(f"/s/{NAME}/dollars", data={"mode": "nominal", "next": f"/s/{NAME}/cashflow?year=2031"})
    assert "nominal dollars" in opened.get(f"/s/{NAME}/cashflow?year=2031").text
    assert "Inflation" not in opened.get(f"/s/{NAME}/cashflow").text


def test_cash_flow_works_for_a_read_only_scenario(opened):
    opened.get(f"/s/{NAME}/results")  # opens the draft
    opened.app.drafts[EXAMPLE].readonly = "test"
    assert opened.get(f"/s/{NAME}/cashflow").status_code == 200


def test_picker_is_a_nav_of_labelled_rows_of_links(opened):
    html = opened.get(f"/s/{NAME}/results?chart=rmds&cols=taxes").text
    nav = re.search(r'<nav aria-label="Charts".*?</nav>', html, re.S).group(0)
    assert "<select" not in nav and nav.count('role="group"') == len(views.CHART_GROUPS) >= 4
    for group, items in views.CHART_GROUPS.items():
        assert f">{group}</span>" in nav
        for k, label in items.items():
            label = escape(label)
            link = f'<a href="?chart={k}&amp;cols=taxes#charts" data-label="{label}">{label}</a>'
            assert (link in nav) == (k != "rmds")  # every chart but the current one is a link
    assert (
        nav.count("aria-current") == 1
        and '<span data-label="Required minimum distributions" aria-current="page">Required minimum distributions</span>' in nav
    )
    assert "<svg" in opened.get(f"/s/{NAME}/results?chart=bogus").text  # unknown chart falls back to the balance chart


def test_new_charts_say_what_they_show(opened):
    def get(c):
        return opened.get(f"/s/{NAME}/results?chart={c}").text

    assert "Taxable" in get("taxable_ss") and "Not taxable" in get("taxable_ss")
    assert "Share taxable" in get("taxable_ss") and re.search(r"data-tip=\"[^\"]*Share taxable: \d+%", get("taxable_ss"))
    assert "Owners&#39; IRAs" in get("rmds") and "Inherited IRAs" not in get("rmds")  # the example has no inherited IRA
    assert "Expenses as a share of investments, ages" in get("expense_share")
    assert "Taxable account balance, ages" in get("taxable_balance")
    svg = lambda c: re.search(r"<svg [^>]*class=\"chart\".*?</svg>", get(c), re.S).group(0)
    assert "Share of the portfolio by tax treatment, ages" in get("mix")
    today = {c: svg(c) for c in ("expense_share", "taxable_balance", "mix")}
    opened.post(f"/s/{NAME}/dollars", data={"mode": "nominal"})
    assert svg("expense_share") == today["expense_share"]  # a share is the same in either dollars
    assert svg("mix") == today["mix"]
    assert svg("taxable_balance") != today["taxable_balance"]


@pytest.mark.parametrize("cols", ["overview", "taxes", "income", "accounts"])
def test_column_sets(opened, cols):
    assert opened.get(f"/s/{NAME}/results?cols={cols}").status_code == 200


def test_edit_recalculates_but_does_not_save(opened):
    before = opened.get(f"/s/{NAME}/results").text
    r = edit(opened, living_expenses="120000")
    assert r.status_code == 200 and 'hx-swap-oob="true"' in r.text and "Unsaved changes" in r.text
    assert opened.get(f"/s/{NAME}/results").text != before
    s, _ = store.load(EXAMPLE, folder=opened.app.folder)
    assert s.living_expenses == 90000  # the file is untouched
    assert opened.post(f"/s/{NAME}/save", data={"next": f"/s/{NAME}/results"}).status_code == 200
    assert store.load(EXAMPLE, folder=opened.app.folder)[0].living_expenses == 120000
    assert "Saved" in edit(opened, living_expenses="120000").text


def test_save_with_nothing_changed_leaves_the_page_and_file_alone(opened):
    opened.get(f"/s/{NAME}/conversions")
    path = store._path(EXAMPLE, opened.app.folder)
    before = path.stat().st_mtime_ns
    assert opened.post(f"/s/{NAME}/save", data={"next": f"/s/{NAME}/conversions"}, follow_redirects=False).status_code == 204
    assert path.stat().st_mtime_ns == before


def test_save_refuses_to_overwrite_a_file_changed_on_disk(opened):
    edit(opened, living_expenses="120000")
    path = store._path(EXAMPLE, opened.app.folder)
    s, st = store.load(EXAMPLE, folder=opened.app.folder)
    store.save(EXAMPLE, replace(s, living_expenses=D(95000)), st, folder=opened.app.folder)
    os.utime(path, ns=(1, 1))  # a distinct mtime even on coarse-clock filesystems
    r = opened.post(f"/s/{NAME}/save", follow_redirects=False)
    assert "flywheel_error" in r.headers["set-cookie"]
    assert store.load(EXAMPLE, folder=opened.app.folder)[0].living_expenses == 95000  # the other change survives
    assert opened.app.drafts[EXAMPLE].dirty  # and so do the edits, for Save as


def test_save_as_keeps_the_edits_under_a_new_name_and_restores_the_original(opened):
    edit(opened, living_expenses="120000")
    r = opened.post(f"/s/{NAME}/save_as", data={"to": " Leaner "}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/s/leaner/setup"
    assert store.load("Leaner", folder=opened.app.folder)[0].living_expenses == 120000
    assert store.load(EXAMPLE, folder=opened.app.folder)[0].living_expenses == 90000
    assert EXAMPLE not in opened.app.drafts and "Unsaved" not in opened.get(f"/s/{NAME}/setup").text


@pytest.mark.parametrize("to", [EXAMPLE, EXAMPLE.upper(), "", "../evil"])
def test_save_as_rejects_a_taken_or_invalid_name(opened, to):
    edit(opened, living_expenses="120000")
    r = opened.post(f"/s/{NAME}/save_as", data={"to": to}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == f"/s/{NAME}/setup" and "flywheel_error" in r.headers["set-cookie"]
    assert store.names(opened.app.folder) == [EXAMPLE] and opened.app.drafts[EXAMPLE].dirty  # the edits stay for another try


def test_save_as_refuses_invalid_inputs(opened):
    edit(opened, living_expenses="lots")
    r = opened.post(f"/s/{NAME}/save_as", data={"to": "Leaner"}, follow_redirects=False)
    assert r.headers["location"] == f"/s/{NAME}/setup" and "flywheel_error" in r.headers["set-cookie"]
    assert store.names(opened.app.folder) == [EXAMPLE]


def test_a_one_person_scenario_reopens_with_person_2_blank(opened):
    edit(opened, people="1")
    opened.post(f"/s/{NAME}/save")
    opened.app.drafts.clear()
    page = opened.get(f"/s/{NAME}/setup").text
    assert 'name="p2_birth" value=""' in page and 'name="p2_ira" value="0"' in page


def test_invalid_input_gives_a_field_message_and_keeps_the_last_results(opened):
    r = edit(opened, living_expenses="lots")
    assert "innerHTML:#err-living_expenses" in r.text and "Enter a number" in r.text
    page = opened.get(f"/s/{NAME}/results")
    assert page.status_code == 200 and "last inputs that worked" in page.text
    r = opened.post(f"/s/{NAME}/save")
    assert "Fix the highlighted inputs before saving." in r.text and "error=" not in str(r.url)  # refuses to save
    assert store.load(EXAMPLE, folder=opened.app.folder)[0].living_expenses == 90000
    assert "Saved" in edit(opened, living_expenses="90000").text and "Unsaved" not in edit(opened, living_expenses="90000").text


def test_field_checks_are_specific(opened):
    r = edit(opened, ssp1_age="60", years="41", p1_birth="2040")
    for key in ("ssp1_age", "years", "p1_birth"):
        assert re.search(rf"#err-{key}\">[^<]*(<span[^>]*>[^<]*</span>)?[^<]+", r.text)
    assert form.build({**form.DEFAULTS, "years": "41"}).errors["years"]


def test_conversion_amounts_edit_per_year(opened):
    r = edit(opened, "conversions", conv_2027="0", conv_2028="75000")
    assert r.status_code == 200 and 'name="conv_2028"' in r.text and 'value="75000"' in r.text
    assert "Unsaved changes" in r.text
    assert edit(opened, "conversions", conv_2028="abc").text.count("Enter a number") >= 1


def test_conversion_mode_switch_keeps_the_calculated_amounts(opened):
    edit(opened, conv_mode="schedule", conv_amount="25000", conv_from="65", conv_to="67")
    opened.post(f"/s/{NAME}/conversions/mode", data={"mode": "entered"}, follow_redirects=False)
    d = opened.app.drafts[EXAMPLE].values
    assert d["conv_mode"] == "entered" and d["conv_2027"] == "25000" and d["conv_2029"] == "25000" and "conv_2030" not in d


def test_social_security_case_selector(opened):
    base = opened.get(f"/s/{NAME}/results").text
    edit(opened, ss_case="alternate")
    assert "Social Security: Alternate" in opened.get(f"/s/{NAME}/results").text
    cmp = opened.app.drafts[EXAMPLE].built.cmp
    assert (
        cmp.baseline.rows[10].household.ss != cmp.plan.rows[10].household.ss
        or cmp.plan.rows[-1].household.ss != cmp.baseline.rows[-1].household.ss
    )
    edit(opened, ss_case="none")
    assert sum(sum(r.household.ss) for r in opened.app.drafts[EXAMPLE].built.cmp.plan.rows) == 0
    assert base != opened.get(f"/s/{NAME}/results").text


def test_setup_always_renders_both_social_security_sets_with_the_plan_labels(opened):
    html = opened.get(f"/s/{NAME}/setup").text
    table = re.search(r'<table class="ss">.*?</table>', html, re.S).group(0)
    assert "alt-set" not in html
    for pia in ("ssp1_pia", "ssa1_pia", "ssp2_pia", "ssa2_pia"):  # both sets, even with the alternate empty
        assert f'id="f-{pia}"' in table
    assert table.count("Primary · baseline<span") == 2  # the two-person and the one-person header
    assert table.count('Alternate<span class="ss-plan-a"> · plan</span>') == 2
    assert table.count('<span class="ss-plan-p"> and plan</span>') == 2
    assert "Copying replaces the other set's values." in html


def test_dollars_toggle_is_remembered_per_scenario(opened):
    page = lambda n: unescape(opened.get(f"/s/{store.slug(n)}/results").text)
    real = '<button aria-pressed="{}">Today\'s $</button>'
    nom = '<button aria-pressed="{}">Nominal $</button>'
    assert real.format("true") in page(NAME) and nom.format("false") in page(NAME)
    opened.post(f"/s/{NAME}/dollars", data={"mode": "nominal"})
    assert real.format("false") in page(NAME) and nom.format("true") in page(NAME) and "nominal dollars" in page(NAME)
    opened.post("/new", data={"name": "Other"})
    assert real.format("true") in page("Other")
    assert "Nominal $" not in opened.get(f"/s/{NAME}/setup").text  # only where the dollars matter


def test_detail_year_and_csv(opened):
    assert "2031" in opened.get(f"/s/{NAME}/detail?y=2031").text
    assert opened.get(f"/s/{NAME}/detail?y=junk").status_code == 200
    r = opened.get(f"/s/{NAME}/year_table.csv")
    assert r.headers["content-type"].startswith("text/csv") and r.text.splitlines()[0].startswith("Year,")
    assert len(r.text.splitlines()) == 31
    head = next(csv.reader(io.StringIO(r.text)))
    want = {h for _, cs in views.column_sets(store.load(EXAMPLE, opened.app.folder)[0]).values() for _, h, _ in cs}
    assert want - {"Total"} <= set(head) and len(head) == len(set(head))  # every tab's columns, once each ("Total" = Portfolio)


def test_results_json(opened):
    r = opened.get(f"/s/{NAME}/results.json")
    assert r.headers["content-type"].startswith("application/json") and "attachment" in r.headers["content-disposition"]
    body = r.json()
    assert body["format"] == "flywheel-results" and body["dollars"] == "nominal"
    s, st = store.load(EXAMPLE, opened.app.folder)
    cmp = form.compare(s, settings=st)
    rows = body["results"]["plan"]["rows"]
    assert len(rows) == len(cmp.plan.rows) and rows[-1]["end"] == {k: str(v) for k, v in cmp.plan.rows[-1].end.items()}
    opened.post(f"/s/{NAME}/dollars", data={"mode": "nominal", "next": "/"})  # the page's dollars never change the file
    assert "Nominal dollars" in opened.get(f"/s/{NAME}/year_table.csv").text
    assert opened.get(f"/s/{NAME}/results.json").json()["results"] == body["results"]


def test_compare_with_another_scenario(opened):
    opened.post("/new", data={"name": "Second", "from": EXAMPLE})
    ok = opened.get(f"/s/{NAME}/compare?other=second")
    assert ok.status_code == 200 and "Second" in ok.text
    opened.post("/s/second/edit", data={"_tab": "setup", "years": "20"})
    opened.post("/s/second/save")
    assert "Compared over" not in ok.text  # identical windows: no note
    short = opened.get(f"/s/{NAME}/compare?other=second")
    s, _ = store.load(EXAMPLE, opened.app.folder)
    assert short.status_code == 200 and 'role="alert"' not in short.text
    assert f"Compared over {s.start_year}–{s.start_year + 19} only (shared years)" in short.text
    assert f'<th scope="row">{s.start_year + 19}</th>' in short.text and f'<th scope="row">{s.start_year + 20}</th>' not in short.text


def test_compare_couple_with_one_person_scenario(opened):
    opened.post("/new", data={"name": "Single", "from": EXAMPLE})
    opened.post("/s/single/edit", data={"_tab": "setup", "people": "1"})
    opened.post("/s/single/save")
    assert opened.get(f"/s/{NAME}/compare?other=single").status_code == 200


def test_compare_year_table_deflates_from_the_plans_start_year(opened):
    opened.post("/new", data={"name": "Later", "from": EXAMPLE})
    s, st = store.load(EXAMPLE, opened.app.folder)
    opened.post("/s/later/edit", data={"_tab": "setup", "start_year": str(s.start_year + 2)})
    opened.post("/s/later/save")
    o_s, _ = store.load("Later", opened.app.folder)
    first = s.start_year + 2  # the first shared year; the plan began two years earlier
    cmp = form.compare(s, o_s, st)
    assert cmp.first_year == first and cmp.narrowed
    row = cmp.plan.rows[0]
    html = opened.get(f"/s/{NAME}/compare?other=later").text  # today's dollars by default
    cell = re.search(rf'<th scope="row">{first}</th><td>\d+</td><td class="n">([^<]*)</td>', html).group(1)
    want = sum(row.end.values()) / (1 + s.inflation) ** 2
    assert s.inflation > 0 and cell == f"{round(want):,}"
    assert cell != f"{round(sum(row.end.values())):,}"  # not the undeflated nominal figure


def test_library_names_link_and_actions_sit_in_a_row_menu(opened):
    html = opened.get("/").text
    assert f'<a href="/s/{web.store.slug(EXAMPLE)}/setup">{EXAMPLE}</a>' in html
    assert ">Open<" not in html
    menu = re.search(r'<details class="pop menu">.*?</div></details>', html, re.S).group(0)
    assert all(w in menu for w in ("Duplicate", "Rename", "Delete", "permanently?"))


def test_year_detail_note_says_totals_may_differ_by_a_dollar(opened):
    html = opened.get(f"/s/{NAME}/detail?y=2031").text
    assert "Totals may differ by $1 from rounding." in html and "engine's own" not in html


def test_footer_version_label():
    assert web.version_label("d81d96d") == "dev | d81d96d"
    assert web.version_label("v0.7.0") == "v0.7.0" and web.version_label("dev") == "dev"


def test_compare_explains_colour_and_cash_flow_key_sits_above_the_chart(opened):
    assert "Coloured figures are worse for you than the baseline." in opened.get(f"/s/{NAME}/compare").text
    html = opened.get(f"/s/{NAME}/cashflow").text
    assert 0 < html.index('aria-label="Key to the chart"') < html.index('class="cf-bar"')


def test_library_actions(opened):
    opened.post("/new", data={"name": "Copy me", "from": EXAMPLE})
    assert "Copy me" in store.names(opened.app.folder)
    opened.post("/s/copy_me/duplicate", data={"to": "Twin"})
    opened.post("/s/twin/rename", data={"to": "Renamed"})
    assert store.names(opened.app.folder) == ["Copy me", EXAMPLE, "Renamed"]
    assert opened.get("/s/renamed/setup").status_code == 200
    opened.post("/s/renamed/delete")
    assert "Renamed" not in store.names(opened.app.folder)
    r = opened.post("/new", data={"name": "../evil"}, follow_redirects=False)
    assert r.headers["location"] == "/" and store.names(opened.app.folder).count("../evil") == 0
    assert "already exists" in opened.post("/new", data={"name": EXAMPLE}).text
    assert "too close to the existing name" in opened.post("/new", data={"name": "example_couple"}).text  # same URL
    assert "too close" not in opened.get("/").text  # the message is shown once


def test_unknown_and_unopenable_scenarios(opened):
    assert opened.get("/s/Nope/setup").status_code == 404
    assert opened.get("/s/..%2Fx/setup").status_code == 404
    (opened.app.folder / "Odd.json").write_text("{}", encoding="utf-8")
    assert opened.get("/s/odd/setup").status_code == 422
    # a valid file the form cannot show (a state AGI adjustment) opens read-only: results yes, edits no
    from dataclasses import replace

    s, st = store.load(EXAMPLE, folder=opened.app.folder)
    odd = StateRules("State", flat_rate=D("0.04"), agi_adjustments=((2027, D(5000)),))
    store.save("Adjusted", replace(s, states=(odd,)), st, folder=opened.app.folder)
    r = opened.get("/s/adjusted/setup")
    assert r.status_code == 200 and "can't be edited here yet" in r.text and "/s/adjusted/save" not in r.text
    assert opened.get("/s/adjusted/results").status_code == 200
    assert opened.post("/s/adjusted/edit", data={"_tab": "setup", "years": "5"}).status_code == 409


def test_host_and_origin_are_checked(c):
    assert TestClient(c.app, base_url="http://evil.example").get("/").status_code == 400  # DNS rebinding
    r = c.post("/new", data={"name": "X"}, headers={"origin": "http://evil.example"})
    assert r.status_code == 403
    assert c.post("/new", data={"name": "X"}, headers={"origin": "null"}).status_code == 403
    assert c.post("/new", data={"name": "X"}, headers={"origin": "http://127.0.0.1:8765"}, follow_redirects=False).status_code == 303
    assert c.post("/new", content=b"x=" + b"a" * 70_000, headers={"content-type": "application/x-www-form-urlencoded"}).status_code == 413


def test_headers_and_no_external_resources(opened):
    r = opened.get(f"/s/{NAME}/results")
    assert "script-src 'self'" in r.headers["content-security-policy"]
    loaded = set(re.findall(r'src="(https?://[^/"]+)', r.text)) | set(re.findall(r'<link[^>]*href="(https?://[^/"]+)', r.text))
    assert loaded == set()  # no outside requests: the typeface is bundled
    assert "font-src 'self'" in r.headers["content-security-policy"] and "bunny" not in r.headers["content-security-policy"]
    assert opened.get("/static/fonts/atkinson-hyperlegible-next-latin-400-normal.woff2").status_code == 200
    links = set(re.findall(r'<a [^>]*href="(https?://[^/"]+)', r.text))
    assert links == {"https://github.com", "https://www.bogleheads.org"}  # navigation only, nothing fetched
    assert opened.get("/static/htmx.min.js").status_code == 200 and opened.get("/static/app.css").status_code == 200


def test_pages_have_one_h1_and_labelled_inputs(opened):
    for tab in ("setup", "conversions"):
        html = opened.get(f"/s/{NAME}/{tab}").text
        ids = set(re.findall(r'<label[^>]*for="([^"]+)"', html))
        inputs = re.findall(r'<(?:input|select)[^>]*\bid="([^"]+)"', html)
        assert inputs and all(i in ids for i in inputs), [i for i in inputs if i not in ids]


def test_strip_shows_whether_roth_conversions_are_on(opened):
    def shown():
        return re.search(r"Roth conversions: ([^·<]*) ·", opened.get(f"/s/{NAME}/setup").text).group(1).strip()

    assert shown() == "By year"
    for mode, label in (("none", "Off"), ("schedule", "Calculated")):
        opened.post(f"/s/{NAME}/conversions/mode", data={"mode": mode})
        assert shown() == label


def test_break_even_links_from_the_strip_to_a_tagged_results_row(opened):
    html = opened.get(f"/s/{NAME}/results").text
    strip = re.search(r'<div id="strip".*?</dl>', html, re.S).group(0)
    year = re.search(rf'Break-even age</dt><dd><a href="/s/{NAME}/results#yr-(\d+)">[\d /]+ \(\1\)</a>', strip).group(1)
    tagged = re.findall(r'<tr id="yr-(\d+)"[^>]*><th scope="row">[^<]*<span class="tag">Break-even</span>', html)
    assert tagged == [year]  # one row, the one the strip links to; the tag is text
    opened.post(f"/s/{NAME}/conversions/mode", data={"mode": "none"})  # no conversions: plan equals baseline
    html = opened.get(f"/s/{NAME}/results").text
    assert "Break-even age</dt><dd>not applicable</dd>" in html and ">Break-even</span>" not in html


def test_value_chart_marks_the_break_even_year_and_has_its_table(opened):
    html = opened.get(f"/s/{NAME}/results?chart=value").text
    assert 'aria-current="page">Value of conversions</span>' in html
    svg = re.search(r'<svg[^>]*class="chart".*?</svg>', html, re.S).group(0)
    assert ">Break-even</text>" in svg and "Show the baseline" not in html  # a labelled mark; no baseline toggle
    assert '<th scope="col">Value of conversions, after all taxes' in html  # the data table alternative
    opened.post(f"/s/{NAME}/conversions/mode", data={"mode": "none"})
    assert ">Break-even</text>" not in opened.get(f"/s/{NAME}/results?chart=value").text  # nothing to mark


def test_break_even_row_on_compare_is_plain_and_never_coloured(opened):
    html = opened.get(f"/s/{NAME}/compare").text
    row = re.search(r"<tr><th scope=\"row\">Break-even age</th><td>—</td><td>—</td><td>([^<]*)</td>", html)
    assert row and re.fullmatch(r"[\d /]+ \(\d{4}\)", row.group(1))  # plain text, like the other rows


def test_strip_lead_under_parity_says_which_figures_are_in_todays_dollars(opened):
    lead = lambda: re.search(r'<p class="lead">.*?</p>', opened.get(f"/s/{NAME}/setup").text, re.S).group(0)
    assert "except the net" not in lead()
    edit(opened, parity="1")
    assert "present value at 3% a year, except the net and heirs&#39; tax avoided, in today&#39;s dollars" in lead()


def test_exclude_taxes_zeroes_every_income_tax_and_shows_in_the_strip(opened):
    from flywheel.engine.core import project

    on = project(form.build({**form.DEFAULTS, "exclude_taxes": "1"}).scenario)
    off = project(form.build(dict(form.DEFAULTS)).scenario)
    assert any(r.tax.total for r in off.rows)
    for r in on.rows:
        t = r.tax
        assert (t.total, t.ordinary_tax, t.qd_tax, t.niit, t.state.tax) == (0, 0, 0, 0, 0)
    assert on.rows[0].tax.agi == off.rows[0].tax.agi  # the return lines are still computed
    assert "Income taxes</dt>" not in opened.get(f"/s/{NAME}/setup").text
    values = {**form.values_of(*store.load(EXAMPLE, folder=opened.app.folder)), "exclude_taxes": "1"}
    edit(opened, **{k: v for k, v in values.items() if not (k in form.CHECKBOXES and v == "0")})
    assert "Income taxes</dt><dd" in opened.get(f"/s/{NAME}/setup").text


@pytest.mark.parametrize("tab", ["setup", "conversions"])
def test_password_managers_are_told_to_ignore_every_input(opened, tab):
    inputs = re.findall(r"<input [^>]*>", opened.get(f"/s/{NAME}/{tab}").text + opened.get("/").text)
    assert inputs and all("data-1p-ignore" in i and 'autocomplete="off"' in i for i in inputs)


def test_setup_has_the_returns_and_allocation_group(opened):
    html = opened.get(f"/s/{NAME}/setup").text
    assert '<summary><span>Returns and allocation</span><span class="sum"' in html
    for key in (
        "ret_method",
        "rebal",
        "cr_stocks",
        "cr_te",
        "stock_target",
        "change_age",
        "stock_target_after",
        "te_share",
        "undist_share",
    ):
        assert f'name="{key}"' in html
    assert 'name="mx_tx_te"' in html and 'name="m2_tx_te"' in html and 'name="mx_p1_roth_te"' not in html  # tax-exempt: taxable row only
    assert 'id="rest-mx_tx"' in html and 'placeholder="never"' in html  # money market remainder; a blank change age shows "never"
    assert 'id="f-ret_method"' in html and 'option value="c"' in html


def test_a_bad_mix_gives_a_field_message_and_a_live_remainder(opened):
    r = edit(opened, mx_tx_stocks="50", mx_tx_bonds="30", mx_tx_te="5")
    assert 'innerHTML:#rest-mx_tx">15<' in r.text
    assert "more than 100" not in r.text  # method a: the mix is not in use
    r = edit(opened, ret_method="c", mx_tx_stocks="70", mx_tx_bonds="30", mx_tx_te="5", rebal="t-r", stock_target="")
    assert 'innerHTML:#err-mx_tx_stocks"' in r.text and "add up to more than 100%" in r.text
    assert 'innerHTML:#rest-mx_tx">–<' in r.text and "Enter the share of the portfolio to hold in stocks" in r.text
    assert opened.get(f"/s/{NAME}/results").status_code == 200  # the last inputs that worked keep showing


def test_an_asset_class_scenario_opens_edits_and_recalculates(opened):
    from tests.test_form import GLIDE

    b = form.build({**form.DEFAULTS, **GLIDE})
    store.save("By class", b.scenario, b.settings, folder=opened.app.folder)
    page = opened.get("/s/by_class/setup").text
    assert 'value="55.5"' in page and 'value="70"' in page and 'name="rebal"' in page and re.search(r'<option value="t-r" selected', page)
    plan = opened.get("/s/by_class/results?cols=accounts")
    assert plan.status_code == 200
    before = opened.app.drafts["By class"].built.cmp.plan.rows[-1].end
    r = opened.post("/s/by_class/edit", data={"_tab": "setup", "cr_stocks": "9"})
    assert r.status_code == 200 and "Unsaved changes" in r.text
    assert opened.app.drafts["By class"].built.cmp.plan.rows[-1].end != before
    assert opened.post("/s/by_class/save").status_code == 200
    assert store.load("By class", folder=opened.app.folder)[0].allocation.returns.stocks == D("0.09")


def test_template_classes_do_not_collide_with_tailwind_utilities():
    """Tailwind generates a utility for any class name it sees (grid, sticky, inline...); utilities win over our rules."""
    from pathlib import Path

    css = Path("flywheel/app/static/app.css").read_text(encoding="utf-8")
    utilities = set(re.findall(r"\.([a-z][a-z0-9-]*)\{", css[css.index("@layer utilities") :]))
    used = set()
    for f in Path("flywheel/app/templates").glob("*.html"):
        for cl in re.findall(r'class="([^"{]*)', f.read_text(encoding="utf-8")):
            used |= set(cl.split())
    assert used & utilities <= {"sr-only"}


def test_appearance_switch_overrides_the_system_setting(opened):
    assert 'data-theme="system"' in opened.get(f"/s/{NAME}/setup").text
    r = opened.post(
        "/theme", data={"theme": "dark"}, headers={"referer": f"http://testserver/s/{NAME}/results?chart=accounts"}, follow_redirects=False
    )
    assert r.status_code == 303 and r.headers["location"] == f"/s/{NAME}/results?chart=accounts"
    page = opened.get(f"/s/{NAME}/setup").text
    assert 'data-theme="dark"' in page and 'value="dark" aria-pressed="true"' in page
    opened.post("/theme", data={"theme": "purple"})
    assert 'data-theme="system"' in opened.get("/").text
    r = opened.post("/theme", data={"theme": "light"}, headers={"referer": "http://evil.example/x"}, follow_redirects=False)
    assert r.headers["location"] == "/x"  # only the path is kept


def test_setup_has_the_heirs_settings(opened):
    html = opened.get(f"/s/{NAME}/setup").text
    for key in ("heirs_rate", "heirs_divisor", "heirs_pattern", "heirs_age", "heirs_discount"):
        assert f'name="{key}"' in html
    assert 'option value="rmd"' in html and 'class="fld when-rmd"' in html


def fill_on(c, **kw):
    return edit(c, "conversions", **{"fill_kind": "bracket", **kw})


def test_conversions_tab_has_the_fill_controls_and_the_mode_in_use(opened):
    html = opened.get(f"/s/{NAME}/conversions").text
    for key in (
        "fill_kind",
        "fill_bracket",
        "fill_irmaa",
        "fill_aca",
        "fill_agi",
        "fill_change",
        "fill_from",
        "fill_to",
        "conv_source",
        "conv_target",
    ):
        assert f'name="{key}"' in html
    assert 'name="fill"' not in html and 'aria-label="1. Minimum to convert each year"' in html
    assert "2. Top up to a target" in html
    assert 'option value="none" selected>None (only step 1)' in html and ">Federal tax bracket<" in html and ">Amounts you enter<" in html
    assert 'aria-pressed="true">Amounts you enter' in html and 'name="conv_amount"' not in html  # schedule inputs only in that mode
    opened.post(f"/s/{NAME}/conversions/mode", data={"mode": "schedule"})
    html = opened.get(f"/s/{NAME}/conversions").text
    assert 'aria-pressed="true">Calculated schedule' in html and all(f'name="conv_{k}"' in html for k in ("amount", "change", "from", "to"))


def test_the_limit_select_switches_the_fill_on_and_off(opened):
    fill_on(opened, fill_kind="aca")
    d = opened.app.drafts[EXAMPLE]
    assert (d.values["fill"], d.values["fill_kind"]) == ("1", "aca") and d.built.scenario.conversions.fills[0].kind == "aca"
    edit(opened, "conversions", fill_kind="none")
    assert d.values["fill"] == "0" and d.built.scenario.conversions.fills == ()
    assert 'option value="none" selected>' in opened.get(f"/s/{NAME}/conversions").text


def test_posting_the_conversions_form_unchanged_with_the_fill_off_leaves_the_draft_clean(opened):
    opened.get(f"/s/{NAME}/conversions")
    html = opened.get(f"/s/{NAME}/conversions").text
    assert 'option value="none" selected>' in html
    r = edit(opened, "conversions", fill_kind="none")
    d = opened.app.drafts[EXAMPLE]
    assert r.status_code == 200 and not d.dirty and (d.values["fill"], d.values["fill_kind"]) == ("0", "bracket")


def test_posting_the_whole_conversions_form_unchanged_leaves_the_draft_clean(opened):
    """A browser posts every blank per-year cell as an empty string; blank means not set, as in the stored scenario."""
    html = opened.get(f"/s/{NAME}/conversions").text
    sent = {m[1]: unescape(m[2]) for m in re.finditer(r'<input [^>]*?name="([^"]+)"[^>]*?value="([^"]*)"', html)}
    sent |= {m[1]: "" for m in re.finditer(r'<input [^>]*?name="((?:cwd|conv)_\d{4})"(?![^>]*value=)', html)}
    sent |= {m[1]: unescape(m[2]) for m in re.finditer(r'<select [^>]*?name="([^"]+)".*?<option value="([^"]*)" selected', html, re.S)}
    assert any(k.startswith("cwd_") and not v for k, v in sent.items())  # blank cells are in what the browser posts
    r = edit(opened, "conversions", **sent)
    d = opened.app.drafts[EXAMPLE]
    assert r.status_code == 200 and not d.dirty
    edit(opened, "conversions", **sent | {"cwd_2030": "5000"})
    assert d.dirty


def test_a_stale_page_posting_its_own_fill_and_fill_on_alone_still_build(opened):
    edit(opened, "conversions", fill_kind="none")
    d = opened.app.drafts[EXAMPLE]
    edit(opened, "conversions", fill="0", fill_kind="bracket")  # a page from before the Limit select: its fill is honoured
    assert d.values["fill"] == "0" and d.built.scenario.conversions.fills == ()
    edit(opened, "conversions", fill_kind="none")
    r = edit(opened, "conversions", fill="1")  # no fill_kind: the stored kind (never "none") is used
    assert r.status_code == 200 and (d.values["fill"], d.values["fill_kind"]) == ("1", "bracket") and d.built.scenario.conversions.fills[0]


def test_the_mode_buttons_sit_in_step_1_and_post_through_forms_outside_the_conversions_form(opened):
    html = opened.get(f"/s/{NAME}/conversions").text
    assert html.index('id="mode-entered"') < html.index('id="conv-form"') < html.index('form="mode-entered"')
    opened.post(f"/s/{NAME}/conversions/mode", data={"mode": "none"})
    assert 'form="mode-none" name="mode" value="none" aria-pressed="true"' in opened.get(f"/s/{NAME}/conversions").text


def test_fill_results_are_read_only_and_entered_amounts_become_floors(opened):
    r = fill_on(opened, conv_mode="none", fill_from="65", fill_to="66")
    assert 'name="conv_2027"' not in r.text and "Amount<br>you enter" not in r.text  # read-only, one column
    html = opened.get(f"/s/{NAME}/conversions").text
    assert "Fill to target" in opened.get(f"/s/{NAME}/results").text and 'name="conv_2027"' not in html
    r = fill_on(opened, conv_mode="entered")
    assert 'name="conv_2027"' in r.text and "Amount<br>you enter" in r.text and "Converted" in r.text
    row = lambda y: int(
        re.search(rf'name="conv_{y}".*?</td>\s*<td>([\d,]+)</td>', r.text, re.S).group(1).replace(",", "")
    )  # converted column
    assert row(2027) >= 40000


def test_fill_message_shows_on_the_conversions_tab_not_in_setup(opened):
    r = fill_on(opened, fill_from="70", fill_to="65")
    assert 'hx-swap-oob="innerHTML:#err-fill_to"' in r.text and "Ends before it starts" in r.text
    assert "Ends before it starts" in opened.get(f"/s/{NAME}/conversions").text
    assert "Some Roth conversion inputs need fixing" in opened.get(f"/s/{NAME}/setup").text
    assert "Ends before it starts" not in opened.get(f"/s/{NAME}/setup").text.split('id="conv-errors"')[0]


def test_fill_kinds_that_need_medicare_say_so(opened):
    edit(opened, medicare="0")
    r = fill_on(opened, fill_kind="irmaa")
    assert "needs Model Medicare IRMAA surcharges" in r.text


def test_mode_switch_with_a_fill_keeps_only_the_schedule_as_the_entered_start(opened):
    edit(
        opened,
        conv_mode="schedule",
        conv_amount="25000",
        conv_from="65",
        conv_to="66",
        fill="1",
        fill_from="65",
        fill_to="70",
        fill_bracket="24",
    )
    opened.post(f"/s/{NAME}/conversions/mode", data={"mode": "entered"}, follow_redirects=False)
    d = opened.app.drafts[EXAMPLE].values
    assert d["conv_mode"] == "entered" and d["fill"] == "1" and d["conv_2027"] == "25000" and "conv_2029" not in d


def test_setup_has_no_roth_conversions_section_or_inputs(opened):
    html = opened.get(f"/s/{NAME}/setup").text
    assert 'id="s-conversions"' not in html and "Edit on the Roth conversions tab" not in html
    for key in ("conv_mode", "conv_source", "conv_target", "conv_amount", "conv_change", "conv_from", "conv_to"):
        assert f'name="{key}"' not in html


def test_income_owner_choices_say_person_2_is_out_with_one_person(opened):
    two = opened.get(f"/s/{NAME}/setup").text
    assert "Person 2 (out)" not in two[two.index('id="s-income"') : two.index('id="s-ss"')]
    edit(opened, people="1")
    one = opened.get(f"/s/{NAME}/setup").text
    assert one[one.index('id="s-income"') : one.index('id="s-ss"')].count("Person 2 (out)") == 4  # the four owner selects


def test_setup_has_health_insurance_with_before_and_from_65(opened):
    html = opened.get(f"/s/{NAME}/setup").text
    assert "Health insurance" in html and "Before 65: ACA" in html and "From 65: Medicare" in html and "Spending, Medicare" not in html
    for key in ("aca", "aca_bench1", "aca_bench2", "aca_growth", "aca_expenses", "medicare", "magi_1"):
        assert f'name="{key}"' in html
    assert html.index("Before 65") < html.index("From 65")


def aca_on(c, **kw):
    return edit(c, aca="1", aca_expenses="1", **kw)


def test_aca_shows_in_year_by_year_year_detail_and_compare(opened):
    off = opened.get(f"/s/{NAME}/results?cols=health").text  # the eligibility flags show without an ACA estimate
    assert "ACA eligible" in off and "ACA premium tax credit" not in off and "ACA" not in opened.get(f"/s/{NAME}/detail").text
    aca_on(opened)
    html = opened.get(f"/s/{NAME}/results?cols=health").text
    assert "ACA premium tax credit" in html and "ACA net premium" in html and "Health insurance" in html
    det = opened.get(f"/s/{NAME}/detail?y=2027").text
    assert "ACA benchmark premium" in det and "ACA premium tax credit" in det and "ACA net premium (paid as an expense)" in det
    assert "ACA premium tax credit, lifetime" in opened.get(f"/s/{NAME}/compare").text
    assert 'name="aca"' in opened.get(f"/s/{NAME}/setup").text
    edit(opened, aca_expenses="0")
    assert "(reported only)" in opened.get(f"/s/{NAME}/detail?y=2027").text


def test_year_detail_shows_basis_and_gain(opened):
    assert "Taxable account cost basis" in opened.get(f"/s/{NAME}/detail?y=2027").text  # blank: the opening balance
    edit(opened, taxable_basis="100000")
    html = opened.get(f"/s/{NAME}/detail?y=2027").text
    assert "Taxable account cost basis" in html and "Gain realized on sales" in html
    assert 'value="100000"' in opened.get(f"/s/{NAME}/setup").text.replace("100,000", "100000")


def test_aca_net_premium_is_a_money_out_line_that_keeps_the_year_adding_up(opened):
    aca_on(opened)
    s, cmp = opened.app.drafts[EXAMPLE].built.scenario, opened.app.drafts[EXAMPLE].built.cmp
    dol = views.Dollars(True, s.inflation)
    plan = views.figs(s, cmp.plan.rows, dol)
    det = views.detail(s, cmp.plan.rows, plan, 0, dol)
    paid = dict(det["out"])["ACA net premium"]
    assert paid == cmp.plan.rows[0].aca.premium > 0
    assert abs(det["total_in"] - det["total_out"] - det["net"]) <= 2  # rounding only, as the page says


def test_aca_marks_draw_on_the_conversion_bars_only_while_someone_is_under_65(opened):
    assert "bar-aca" not in opened.get(f"/s/{NAME}/conversions").text
    aca_on(opened)
    s, cmp = opened.app.drafts[EXAMPLE].built.scenario, opened.app.drafts[EXAMPLE].built.cmp
    rows = views.conversion_rows(s, cmp.plan.rows)
    assert rows[0]["aca_marks"] and all(0 <= x <= 1 for x, _ in rows[0]["aca_marks"])  # person 2 is 63 in 2027
    assert rows[-1]["aca_marks"] == []  # both on Medicare
    assert (
        'class="bar-aca"' in opened.get(f"/s/{NAME}/conversions").text and "poverty guideline" in opened.get(f"/s/{NAME}/conversions").text
    )


def test_aca_works_with_the_medicare_model_off(opened):
    r = edit(opened, aca="1", aca_expenses="1", medicare="0")
    d = opened.app.drafts[EXAMPLE]
    assert "needs the medicare" not in r.text.lower() and d.built.scenario.medicare is None and d.built.scenario.aca is not None
    health = opened.get(f"/s/{NAME}/results?cols=health").text
    assert "ACA premium tax credit" in health and "IRMAA" not in health
    assert "ACA benchmark premium" in opened.get(f"/s/{NAME}/detail?y=2027").text
    assert 'class="bar-aca"' in opened.get(f"/s/{NAME}/conversions").text
    assert "needs Model Medicare IRMAA surcharges" not in opened.get(f"/s/{NAME}/setup").text


def test_compare_labels_the_ten_year_heirs_tax(opened):
    html = unescape(opened.get(f"/s/{NAME}/compare").text)
    assert "Heirs' tax on the IRAs, drawn over 10 years after the plan, present value" in html and "Results and comparison" in html
    edit(opened, parity="1")
    assert "one-year estimate (RPM parity)" in unescape(opened.get(f"/s/{NAME}/compare").text)
    setup = unescape(opened.get(f"/s/{NAME}/setup").text)
    assert "Heirs' tax rate" in setup and "10 years after the plan" in setup and "heirs' tax is one year of tax" in setup


# ---- sweep (SPEC 9.5) ---------------------------------------------------------------------------------------------


def sweep(c, **kw):
    return c.post(f"/s/{NAME}/sweep", data=kw)


def use(c, data, **kw):
    """Add a tested row as the page does: with the fingerprint of the draft it was tested on (the draft as it is now, unless given)."""
    c.get(f"/s/{NAME}/conversions")  # opens the draft if nothing has yet
    return c.post(f"/s/{NAME}/sweep/use", data={"fp": web.fingerprint(c.app.drafts[EXAMPLE]), **data}, **kw)


def test_the_test_targets_address_leads_to_the_conversions_tab_which_keeps_the_whole_plan_test_collapsed(opened):
    r = opened.get(f"/s/{NAME}/sweep", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == f"/s/{NAME}/conversions"
    page = opened.get(f"/s/{NAME}/conversions").text
    box = page.split('id="sweep-box"')[1].split("</details>")[0]
    assert (
        '<details class="sweepbox" id="sweep-box">' in page and "Test one target by itself" in box and "<svg" not in box
    )  # closed, not run
    body = sweep(opened).text  # what the form posts: the default ages and targets
    assert 'class="mbar' in body and "Replace all conversion settings" not in body
    assert body.count(">Add<span") == 0 and "To use a target in your plan, add a target or open" in body  # the example has amounts
    edit(opened, tab="conversions", conv_mode="none", fill="0")
    body = sweep(opened).text  # no conversions: each target can be added; "No conversions" is the plan as it stands
    assert body.count(">Add<span") == 6 and "To use a target in your plan" not in body


def test_sweep_runs_on_post_with_a_chart_per_measure_and_a_row_per_target(opened):
    r = sweep(opened)
    body = r.text
    # the example has Medicare inputs but no ACA block: four measures (no "years without the ACA credit")
    assert r.status_code == 200 and len(set(re.findall(r'class="mbar m-(\w+)"', body))) == 4 and "Years without the ACA credit" not in body
    assert body.count(">Add<span") == 0 and "current plan" in body and ">best<" in body
    assert re.search(r'id="m-net" value="net" checked', body) and 'id="m-ending"' not in body  # net is the default
    assert not opened.app.drafts[EXAMPLE].dirty  # a sweep leaves the draft alone
    assert body.count("<tr") == 1 + 1 + 7  # header, the plan as it stands (entered amounts), 7 targets
    assert body.count("IRMAA tier") == 0 and "IRMAA tier" in sweep(opened, irmaa="1").text


def test_sweep_offers_the_aca_limits_only_with_an_aca_block(opened):
    body = lambda **kw: sweep(opened, **kw).text
    assert 'name="aca"' not in opened.get(f"/s/{NAME}/conversions").text and "ACA income at" not in body(aca="1")
    aca_on(opened)
    assert "Also try the ACA limits" in opened.get(f"/s/{NAME}/conversions").text
    plain, aca = body(), body(aca="1")
    assert "ACA income at" not in plain and "Years without the ACA credit" in plain  # unchecked: the default targets only
    for pct in (150, 200, 250, 300, 400):
        assert f"ACA income at {pct}% of the poverty guideline" in aca
    edit(opened, medicare="0")  # the ACA estimate does not need the Medicare model
    assert (
        "Also try the ACA limits" in opened.get(f"/s/{NAME}/conversions").text
        and "Also try the IRMAA tiers" not in opened.get(f"/s/{NAME}/conversions").text
    )
    assert "ACA income at 250%" in body(aca="1")


def test_add_as_target_1_sets_the_aca_and_agi_fill_fields(opened):
    edit(opened, tab="conversions", conv_mode="none", fill="0")
    use(opened, {"target": "aca:2.5", "from": "60", "to": "64"})
    d = opened.app.drafts[EXAMPLE]
    assert (d.values["fill"], d.values["fill_kind"], d.values["fill_aca"], d.values["fill_from"], d.values["fill_to"]) == (
        "1",
        "aca",
        "250",
        "60",
        "64",
    )
    f = d.built.scenario.conversions.fills[0]
    assert (f.kind, f.value, f.start_age, f.end_age) == ("aca", D("2.5"), 60, 64)
    # the plan's own AGI target is a row of the sweep, but a plan with a target has no row to add
    edit(
        opened,
        tab="conversions",
        fill="1",
        fill_kind="agi",
        fill_agi="90000",
        fill_change="2",
        fill_from="60",
        fill_to="64",
        conv_mode="none",
    )
    body = sweep(opened, **{"from": "62", "to": "66"}).text
    assert "AGI at $90,000 (the plan&#39;s own amount)" in body or "AGI at $90,000 (the plan's own amount)" in body
    assert body.count(">Add<span") == 0
    edit(opened, tab="conversions", fill="0")
    assert "AGI at $90,000" not in sweep(opened, **{"from": "62", "to": "66"}).text  # no target, no AGI row
    use(opened, {"target": "agi:90000", "from": "62", "to": "66"})
    f = d.built.scenario.conversions.fills[0]
    assert (f.kind, f.value, f.start_age, f.end_age) == ("agi", D(90000), 62, 66)
    assert use(opened, {"target": "agi:abc"}).status_code == 200  # a target now: refused
    edit(opened, tab="conversions", fill="0")
    assert use(opened, {"target": "agi:abc"}).status_code == 404
    for bad in ("agi:NaN", "agi:Infinity", "agi:sNaN", "aca:9"):
        assert use(opened, {"target": bad}).status_code == 404


def test_sweep_ages_are_checked(opened):
    assert "From age: enter a whole number" in sweep(opened, **{"from": "x"}).text
    assert "To age is before From age" in sweep(opened, **{"from": "70", "to": "65"}).text


def test_add_as_target_1_makes_the_draft_the_tested_plan_and_only_from_a_draft_with_no_conversions(opened):
    refused = use(opened, {"target": "bracket:0.22", "from": "65", "to": "74"}, follow_redirects=False)
    d = opened.app.drafts[EXAMPLE]
    assert (
        refused.status_code == 303 and "conversions%20set" in refused.headers["set-cookie"] and d.values["fill"] != "1"
    )  # entered amounts
    assert d.values["conv_mode"] == "entered" and not d.dirty
    edit(opened, tab="conversions", conv_mode="none", fill="0")
    r = use(opened, {"target": "bracket:0.22", "from": "65", "to": "74"}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].endswith("/conversions")
    got = {k: d.values[k] for k in ("conv_mode", "fill", "fill_kind", "fill_bracket", "fill_from", "fill_to")}
    assert got == dict(conv_mode="none", fill="1", fill_kind="bracket", fill_bracket="22", fill_from="65", fill_to="74")
    c = d.built.scenario.conversions
    assert c.fills[0].value == D("0.22") and not c.entered and c.schedule is None  # nothing acts as a floor
    assert 'option value="bracket" selected>Federal tax bracket' in opened.get(f"/s/{NAME}/conversions").text
    marked = sweep(opened, **{"from": "65", "to": "74"}).text  # the plan is now the 22% fill over these ages: that row is marked
    assert marked.count("current plan") == 1 and "The plan as it stands" not in marked and ">Add<span" not in marked
    before = dict(d.values)
    use(opened, {"target": "irmaa:2", "from": "66", "to": ""})  # it has a target now: refused
    assert d.values == before
    edit(opened, tab="conversions", fill="0")
    assert use(opened, {"target": "none"}).status_code == 404  # no conversions is the plan, not a target
    assert use(opened, {"target": "bracket:0.99"}).status_code == 404
    use(opened, {"target": "irmaa:2", "from": "66", "to": ""})
    assert (d.values["fill_kind"], d.values["fill_irmaa"], d.values["fill_to"]) == ("irmaa", "2", "") and d.built.cmp


def test_sweep_table_has_a_fill_warnings_column(opened):
    body = sweep(opened).text
    assert "Fill warnings" in body
    rows = re.findall(r"<tr[^>]*>(.*?)</tr>", body, re.S)
    assert all('<td class="n">' in r for r in rows[1:])


# ---- comparing targets for one limit (SPEC 9.5.1) ----------------------------------------------------------------


def compare(c, limit, **kw):
    return c.post(f"/s/{NAME}/conversions/compare?limit={limit}", data=kw)


def fp_of(r):
    return re.search(r'data-fp="(\w+)"', r.text)[1]


def apply_(c, r, limit, **kw):
    return c.post(f"/s/{NAME}/conversions/apply", data={"fp": fp_of(r), "limit": str(limit), **kw}, follow_redirects=False)


def one_limit(c, **kw):
    edit(c, tab="conversions", conv_mode="none", fill="1", fill_kind="bracket", fill_bracket="22", fill_from="65", fill_to="74", **kw)


def test_compare_with_no_limit_lists_each_target_against_the_draft_and_offers_to_add_it(opened):
    edit(opened, tab="conversions", conv_mode="none", fill="0")
    r = compare(opened, 0)
    assert r.status_code == 200 and "Your draft · Step 1 only" in r.text and "Without target" not in r.text
    assert r.text.count(">Add<span") == 6 + 5  # the six brackets and, with the example's Medicare inputs, the five IRMAA tiers
    assert all(
        h in r.text for h in ("Change in value", "Change in tax incl. Medicare surcharges", "Change in heirs' tax", "Years with warnings")
    )
    assert "positive tax change means you pay more" in r.text


def test_compare_for_a_limit_keeps_the_rest_of_the_plan_and_folds_the_drafts_own_target_into_its_row(opened):
    one_limit(opened)
    r = compare(opened, 1)
    body = re.sub(r"\s+", " ", r.text)
    assert "Target 1 · age 65 to 74" in body and "Your draft · 22% bracket" in body
    assert '<th scope="row">22% bracket' not in body and body.count(">Use<span") == 5 + 5  # the 5 other brackets, the 5 IRMAA tiers
    assert "Without target 1" in body and body.count(">Remove<span") == 1 and body.count('<span class="sr-only"> target 1</span>') == 1
    assert body.count("highest projected value") <= 1
    draft_row = re.search(r'<tr class="cur">(.*?)</tr>', body)[1]
    assert re.findall(r'<td class="n">([^<]*)</td>', draft_row)[:3] == ["0", "0", "0"]  # the draft is the reference
    assert 'aria-controls="cmp"' in opened.get(f"/s/{NAME}/conversions").text


def test_use_for_a_limit_changes_only_that_limits_target_and_remove_moves_the_later_ones_up(opened):
    one_limit(opened, fill2_kind="irmaa", fill2_irmaa="1", fill2_from="70", fill2_to="80")
    d = opened.app.drafts[EXAMPLE]
    before = dict(d.values)
    r = compare(opened, 2)
    assert "Target 2 · age 70 to 80" in r.text and "Your draft · IRMAA tier 1" in r.text
    out = apply_(opened, r, 2, target="bracket:0.32")
    assert out.status_code == 303 and out.headers["location"].endswith("/conversions")
    changed = {k for k in d.values if d.values[k] != before[k]}
    assert changed == {"fill2_kind", "fill2_bracket"} and (d.values["fill2_kind"], d.values["fill2_bracket"]) == ("bracket", "32")
    assert d.dirty and [(f.kind, f.value, f.start_age, f.end_age) for f in d.built.scenario.conversions.fills][1] == (
        "bracket",
        D("0.32"),
        70,
        80,
    )
    r = compare(opened, 1)  # remove limit 1: limit 2 becomes the first
    apply_(opened, r, 1, remove="1")
    assert [(f.kind, f.start_age) for f in d.built.scenario.conversions.fills] == [("bracket", 70)] and d.values["fill2_kind"] == "none"


def test_add_as_limit_1_uses_the_span_shown_and_clears_limits_kept_behind_a_none(opened):
    edit(opened, tab="conversions", conv_mode="none", fill="0", fill2_kind="aca", fill_from="60", fill_to="")
    r = compare(opened, 0)
    apply_(opened, r, 0, target="bracket:0.24")
    d = opened.app.drafts[EXAMPLE]
    fills = d.built.scenario.conversions.fills
    assert [(f.kind, f.value) for f in fills] == [("bracket", D("0.24"))] and d.values["fill2_kind"] == "none"


def test_a_comparison_is_refused_once_the_draft_has_changed_and_nothing_is_applied(opened):
    one_limit(opened)
    r = compare(opened, 1)
    edit(opened, tab="conversions", fill_to="75")
    d = opened.app.drafts[EXAMPLE]
    before = dict(d.values)
    out = apply_(opened, r, 1, target="bracket:0.32")
    assert out.status_code == 303 and "changed%20since%20this%20comparison" in out.headers["set-cookie"] and d.values == before
    assert apply_(opened, r, 1, remove="1").status_code == 303 and d.values == before


def test_an_edit_reports_the_drafts_fingerprint_so_a_shown_comparison_can_go_stale(opened):
    one_limit(opened)
    fp = fp_of(compare(opened, 1))
    same = edit(opened, tab="conversions", fill_to="74")
    assert same.headers["X-Draft"] == fp  # an edit that changes nothing leaves the comparison as it is
    assert edit(opened, tab="conversions", fill_to="75").headers["X-Draft"] != fp
    assert (
        "Your plan changed since this comparison" in compare(opened, 1).text.replace("\n", " ") and "data-stale" in compare(opened, 1).text
    )


def test_compare_applies_pending_form_edits_first_and_points_to_a_field_with_a_problem(opened):
    one_limit(opened)
    r = compare(opened, 1, _tab="conversions", fill_to="70")
    assert "Target 1 · age 65 to 70" in r.text and opened.app.drafts[EXAMPLE].values["fill_to"] == "70"
    bad = compare(opened, 1, fill_from="x")
    assert (
        "Fix the highlighted input before comparing" in bad.text
        and 'href="/s/example_couple/conversions#f-fill_from"' in bad.text
        and "data-fp" not in bad.text
    )
    assert compare(opened, 4).status_code == 422
    assert (
        opened.post(f"/s/{NAME}/conversions/apply", data={"limit": "1"}, follow_redirects=False).status_code == 303
    )  # no fingerprint: refused


def test_each_limit_has_its_own_compare_button_and_the_whole_plan_test_is_a_collapsed_details(opened):
    page = opened.get(f"/s/{NAME}/conversions").text
    for n in (1, 2, 3):
        assert (
            f'data-compare="{n}" aria-expanded="false" aria-controls="cmp"' in page
            and f">Compare other targets for target {n}</button>" in page
        )
    assert ">Compare targets for the whole plan</button>" in page and '<section id="cmp" class="cmp" aria-live="polite"></section>' in page
    assert re.search(r"<details class=\"sweepbox\" id=\"sweep-box\">\s*<summary>Test one target by itself</summary>", page)


# ---- review round 1 ---------------------------------------------------------------------------------------------


def cells_of(html, name):
    """The three difference cells of the comparison row headed `name`."""
    m = re.search(rf'<th scope="row">{re.escape(name)}(?: <span[^>]*>[^<]*</span>)?</th>(.*?)</tr>', unescape(html), re.S)
    cells = re.findall(r'<td class="n[^"]*">(.*?)</td>', m[1])[:3]
    return [
        re.sub(r"<[^>]*>", "", re.sub(r"<span.*?</span>", "", c)).strip() for c in cells
    ]  # the best row's figure carries a "highest" beside it


def built_outcome(b):
    from flywheel.engine import project
    from flywheel.engine import sweep as engine_sweep

    return engine_sweep.outcome(b.scenario, project(b.scenario), b.settings)


def applied_cells(c, r, limit, before, **kw):
    """What the row's button produces: the three differences of the plan it leaves in the draft against the plan before."""
    from flywheel.app import views

    o0 = built_outcome(before)
    apply_(c, r, limit, **kw)
    o1 = built_outcome(c.app.drafts[EXAMPLE].built)
    return [views.signed(o1.net - o0.net), views.signed(o1.taxes - o0.taxes), views.signed(o1.heirs_tax - o0.heirs_tax)]


def test_a_rows_figures_are_those_of_the_plan_its_button_leaves_with_conversions_off_and_a_conversion_roth(opened):
    edit(opened, tab="conversions", conv_mode="none", fill="0", conv_target="conv", conv_balance="50000", conv_return="4")
    r = compare(opened, 0)
    before = opened.app.drafts[EXAMPLE].built
    assert "Your draft · Step 1 only" in r.text
    for name, key in (("12% bracket", "bracket:0.12"), ("IRMAA tier 2", "irmaa:2")):
        got = cells_of(r.text, name)
        edit(opened, tab="conversions", conv_mode="none", fill="0", conv_target="conv", conv_balance="50000", conv_return="4")
        r = compare(opened, 0)
        assert got == applied_cells(opened, r, 0, before, target=key), name


def test_without_limit_is_the_plan_remove_leaves_including_the_conversion_roth(opened):
    edit(
        opened,
        tab="conversions",
        conv_mode="none",
        conv_target="conv",
        conv_balance="50000",
        conv_return="4",
        fill="1",
        fill_kind="bracket",
        fill_bracket="22",
        fill_from="65",
        fill_to="74",
    )
    r = compare(opened, 1)
    before = opened.app.drafts[EXAMPLE].built
    assert cells_of(r.text, "Without target 1") == applied_cells(opened, r, 1, before, remove="1")
    assert opened.app.drafts[EXAMPLE].built.scenario.conversions is None


def test_a_use_row_leaves_exactly_the_plan_it_measured_with_two_limits(opened):
    one_limit(opened, fill2_kind="irmaa", fill2_irmaa="1", fill2_from="70", fill2_to="80")
    r = compare(opened, 2)
    before = opened.app.drafts[EXAMPLE].built
    assert cells_of(r.text, "32% bracket") == applied_cells(opened, r, 2, before, target="bracket:0.32")


def test_an_invalid_account_selection_is_reported_not_replaced_by_other_accounts(opened):
    edit(opened, tab="conversions", conv_mode="none", fill="0", people="1", conv_source="p2_ira")
    r = compare(opened, 0)
    assert "Fix the highlighted input before comparing" in r.text and "IRA 2 is not in the plan" in r.text and "data-fp" not in r.text


def test_compare_refuses_a_limit_the_plan_does_not_have(opened):
    one_limit(opened)
    assert compare(opened, 0).status_code == 422  # a limit exists: no "add as limit 1"
    assert compare(opened, 2).status_code == 422
    edit(opened, tab="conversions", conv_mode="none", fill="0")
    assert compare(opened, 1).status_code == 422 and compare(opened, 0).status_code == 200


def test_with_no_limit_the_span_is_the_owners_first_plan_age_to_the_end_for_the_run_and_for_add(opened):
    edit(opened, tab="conversions", conv_mode="schedule", conv_amount="50000", conv_from="68", conv_to="70", fill="0")
    d = opened.app.drafts[EXAMPLE]
    s = d.built.scenario
    first = s.start_year - s.people[0].birth_year
    r = compare(opened, 0)
    assert f"Whole plan · age {first} to the end of the plan" in r.text
    apply_(opened, r, 0, target="bracket:0.24")
    assert (d.values["fill_from"], d.values["fill_to"]) == (str(first), "")


def test_the_note_says_add_also_clears_limits_two_and_three_kept_behind_a_none(opened):
    edit(opened, tab="conversions", conv_mode="none", fill="0")
    assert "also clears targets 2 and 3 kept behind a None" in compare(opened, 0).text


def test_the_edit_form_queues_edits_and_comparisons_and_can_flush_a_pending_edit(opened):
    page = opened.get(f"/s/{NAME}/conversions").text
    form_tag = re.search(r'<form id="conv-form"[^>]*>', page)[0]
    assert 'hx-trigger="input delay:300ms, flush"' in form_tag and 'hx-sync="this:queue all"' in form_tag
    assert page.count('hx-sync="closest form:queue all"') == 4 and "queue last" not in page


def test_opening_the_tab_with_conversions_off_and_a_contribution_to_roth_1_still_works(opened):
    edit(opened, tab="conversions", conv_mode="none", fill="0", ctb_p1_roth_amount="5000")
    assert opened.app.drafts[EXAMPLE].built.cmp
    r = opened.get(f"/s/{NAME}/conversions")
    assert r.status_code == 200 and 'id="sweep-box"' in r.text
    assert sweep(opened).status_code == 200  # reports or runs, never a server error


def test_the_whole_plan_tests_blank_age_placeholders_follow_edits(opened):
    edit(
        opened,
        tab="conversions",
        conv_mode="none",
        fill="1",
        fill_kind="agi",
        fill_agi="90000",
        fill_change="2",
        fill_from="60",
        fill_to="64",
    )
    out = edit(opened, tab="conversions", fill_from="61", fill_to="63").text
    assert re.search(r'id="sweep-now"[^>]*data-from="61"[^>]*data-to="63"', out) and "61 to 63" in out


def test_step_2_calls_each_block_a_target_and_its_kind_select_fill_to(opened):
    page = opened.get(f"/s/{NAME}/conversions").text
    step2 = page.split("<h3>2.")[1].split('id="sweep-box"')[0]
    assert "<h3>2. Top up to a target</h3>" in page and "<h3>1. Minimum to convert each year</h3>" in page
    assert "limit" not in re.sub(r"<[^>]*>", " ", step2).replace("ACA income limit", "")  # the word is gone from what is shown
    for n in (1, 2, 3):
        assert (
            f'<legend class="sr-only">Target {n}</legend>' in step2
            and f"<summary><span>Target {n}</span>" in step2
            and f'aria-label="Remove target {n}"' in step2
        )
    assert step2.count(">Fill to</label>") == 3 and "None (only step 1)" in step2 and "Add another target</button>" in step2
    one_limit(opened)
    assert "Where targets overlap, the lowest one sets the amount." in compare(opened, 1).text


def test_the_highest_value_row_shows_a_small_muted_highest_beside_its_figure_not_a_badge_in_the_name(opened):
    one_limit(opened)
    body = re.sub(r"\s+", " ", compare(opened, 1).text)
    assert body.count('class="hi"') == 1 and 'class="tag' not in body and 'class="btag' not in body
    row = re.search(r"<tr[^>]*>(?:(?!</tr>).)*class=\"hi\".*?</tr>", body)[0]
    assert re.search(r'<th scope="row">[^<]*</th>', row)  # the name cell holds the name only
    assert re.search(
        r'<td class="n[^"]*"><strong>[^<]+</strong> <span class="hi" aria-hidden="true">highest</span><span class="sr-only"> highest projected value</span></td>',
        row,
    )
    css = (Path(__file__).parents[1] / "flywheel/app/static/input.css").read_text(encoding="utf-8")
    assert ".hi { " in css and "white-space: nowrap" in css.split(".hi { ")[1].split("}")[0]


def test_the_comparison_says_which_rows_are_missing_for_want_of_aca_or_medicare_inputs_in_the_span(opened):
    assert (
        "ACA income limits aren't compared" not in compare(opened, 0).text
    )  # example: no ACA block, but the span (65 on) has no year before 65
    edit(opened, tab="conversions", conv_mode="none", fill="1", fill_kind="bracket", fill_bracket="22", fill_from="60", fill_to="70")
    r = compare(opened, 1).text
    assert "ACA income limits aren't compared because the plan has no ACA inputs. Add them in" in r
    assert (
        f'<a href="/s/{NAME}/setup#f-aca">Setup</a> under Health insurance.' in r and "IRMAA tiers aren't compared" not in r
    )  # has Medicare
    edit(opened, tab="conversions", fill_from="66", fill_to="70", **{"medicare": "0"})
    r = compare(opened, 1).text
    assert "ACA income limits aren't compared" not in r and "IRMAA tiers aren't compared because the plan has no Medicare inputs." in r
    assert f'<a href="/s/{NAME}/setup#f-medicare">Setup</a>' in r
    edit(opened, tab="conversions", fill_from="55", fill_to="60")  # nothing at 65 or later, and before 65
    r = compare(opened, 1).text
    assert "ACA income limits aren't compared" in r and "IRMAA tiers aren't compared" not in r
    edit(
        opened, tab="conversions", fill_from="60", fill_to="70", **{"aca": "1", "aca_expenses": "1"}
    )  # with an ACA block its rows are there
    assert "ACA income limits aren't compared" not in compare(opened, 1).text


def test_the_aca_kind_says_it_only_caps_income_when_the_plan_has_no_aca_inputs(opened):
    page = unescape(opened.get(f"/s/{NAME}/conversions").text)
    assert page.count("Without ACA inputs this only caps income. Premium credits aren't modeled. Add them in") == 3  # one per target block
    assert (
        f'<a href="/s/{NAME}/setup#f-aca">Setup</a> under Health insurance.' in page
        and '<option value="aca">ACA income limit</option>' in page
    )
    css = (Path(__file__).parents[1] / "flywheel/app/static/input.css").read_text(encoding="utf-8")
    assert ".fslot:not(:has(option[value=aca]:checked)) .k-aca" in css  # shown only while the ACA kind is chosen
    aca_on(opened)
    assert "Without ACA inputs" not in opened.get(f"/s/{NAME}/conversions").text


def test_row_buttons_read_use_remove_and_add_with_row_specific_accessible_names_and_one_width(opened):
    one_limit(opened)
    edit(opened, tab="conversions", fill_bracket="24")
    r = compare(opened, 1).text
    assert '>Use<span class="sr-only"> 22% bracket for target 1</span></button>' in r
    assert '>Remove<span class="sr-only"> target 1</span></button>' in r
    assert "Use changes only what target 1 fills to; its ages, the other targets and step 1 stay." in r
    edit(opened, tab="conversions", conv_mode="none", fill="0")
    r = compare(opened, 0).text
    assert '>Add<span class="sr-only"> 12% bracket as target 1</span></button>' in r
    assert "Add makes it the plan's first target over these ages" in r and "Use for" not in r and "Add as" not in r
    s = sweep(opened).text
    assert (
        '>Add<span class="sr-only"> Top of the 12% bracket as target 1</span></button>' in s and "<strong>Add</strong> makes that row" in s
    )
    css = (Path(__file__).parents[1] / "flywheel/app/static/input.css").read_text(encoding="utf-8")
    assert "min-width: 5.5rem; text-align: center" in css.split("table.sweeptab td button {")[1].split("}")[0]  # both tables' row buttons


# ---- review round 2 ------------------------------------------------------------------------------------------------


def sweep_fp(r):
    return re.search(r'name="fp" value="(\w+)"', r.text)[1]


def test_add_from_the_whole_plan_test_is_refused_when_the_draft_is_not_the_one_tested(opened):
    edit(opened, tab="conversions", conv_mode="none", fill="0")
    r = sweep(opened)
    fp = sweep_fp(r)
    assert 'data-fp="' + fp in r.text and "data-stale" in r.text
    d = opened.app.drafts[EXAMPLE]
    edit(opened, tab="conversions", living_expenses="95000")  # the draft moves on; it still has no conversions
    before = dict(d.values)
    out = opened.post(f"/s/{NAME}/sweep/use", data={"target": "bracket:0.22", "from": "65", "to": "74", "fp": fp}, follow_redirects=False)
    assert out.status_code == 303 and "changed%20since%20this%20test" in out.headers["set-cookie"] and d.values == before
    assert (
        opened.post(f"/s/{NAME}/sweep/use", data={"target": "bracket:0.22"}, follow_redirects=False).status_code == 303
        and d.values == before
    )  # no fp
    assert use(opened, {"target": "bracket:0.22", "from": "65", "to": "74"}).status_code == 200 and d.values["fill"] == "1"


def test_the_whole_plan_test_and_its_add_wait_on_the_edit_queue_and_go_stale_like_the_comparison(opened):
    page = opened.get(f"/s/{NAME}/conversions").text
    assert 'id="sweep-form"' in page and 'hx-sync="#conv-form:queue all"' in re.search(r'<form id="sweep-form"[^>]*>', page)[0]
    js = (Path(__file__).parents[1] / "flywheel/app/static/app.js").read_text(encoding="utf-8")
    assert "button[form=sweep-use]" in js and '"sweep-form"' in js and '"sweep-result"' in js  # flushed, gated, and marked stale


def test_the_whole_plan_test_ignores_targets_kept_behind_a_none(opened):
    edit(opened, tab="conversions", conv_mode="none", fill="0", fill2_kind="irmaa", fill2_irmaa="1", medicare="0")
    r = sweep(opened)
    assert 'class="problem"' not in r.text and r.text.count(">Add<span") == 6  # Medicare is off, and the kept IRMAA target is not read


def test_an_invalid_current_draft_blocks_the_whole_plan_test_and_its_add(opened):
    edit(opened, tab="conversions", conv_mode="none", fill="0")
    edit(opened, living_expenses="abc")
    r = sweep(opened)
    assert (
        "Fix the highlighted input before testing" in r.text
        and 'href="/s/example_couple/setup#f-living_expenses"' in r.text
        and ">Add<span" not in r.text
    )
    d = opened.app.drafts[EXAMPLE]
    before = dict(d.values)
    out = opened.post(f"/s/{NAME}/sweep/use", data={"target": "bracket:0.22", "fp": web.fingerprint(d)}, follow_redirects=False)
    assert out.status_code == 303 and "Fix%20the%20highlighted" in out.headers["set-cookie"] and d.values == before


def test_with_conversions_off_and_a_conversion_roth_no_row_claims_to_be_the_drafts_plan(opened):
    edit(opened, tab="conversions", conv_mode="none", fill="0", conv_target="conv", conv_balance="50000", conv_return="4")
    body = sweep(opened).text
    assert body.count("current plan") == 0 and "The plan as it stands" in body  # the no-conversions run has an account the draft lacks
    edit(opened, tab="conversions", conv_target="p1_roth")
    body = sweep(opened).text
    assert body.count("current plan") == 1 and "The plan as it stands" not in body  # same accounts: that row is the draft


def test_the_medicare_note_is_left_out_when_the_plan_never_reaches_65(opened):
    edit(opened, tab="conversions", conv_mode="none", fill="0", medicare="0", p1_birth="1980", p2_birth="1980", years="5")
    r = compare(opened, 0).text
    assert "ACA income limits aren't compared" in r and "IRMAA tiers aren't compared" not in r  # ages 47 to 51
    edit(opened, tab="conversions", years="30")  # to 76
    assert "IRMAA tiers aren't compared" in compare(opened, 0).text


def test_brand_links_home_and_the_outside_links_are_in_the_footer(opened):
    html = opened.get(f"/s/{NAME}/results").text
    head, foot = html.split('<footer class="foot">')
    assert '<h1><a href="/">' in head and "Retirement Flywheel</a></h1>" in head and '<a href="/" class="back">All scenarios</a>' in head
    assert not re.findall(r'<a [^>]*href="https?:', head.split("<main", 1)[0])  # no outside link in the header
    assert '<span class="tagline">a tribute to RPM</span>' in head
    assert 'href="https://github.com/davidski/retirement-flywheel"' in foot and "bogleheads.org" in foot


def test_only_the_tab_row_is_pinned_and_the_strip_holds_deltas_only(opened):
    html = opened.get(f"/s/{NAME}/setup").text
    assert 'class="pinned"' not in html and 'class="tabbar"' in html
    strip = re.search(r'<div id="strip".*?</dl>', html, re.S).group(0)
    assert re.findall(r"<dt>(.*?)</dt>", strip) == [
        "Value of conversions",
        "Break-even age",
        "Lifetime income tax",
        "Heirs&#39; tax avoided",
    ]
    assert "Roth conversions" not in strip and "Social Security" not in strip
    assert 'id="cases"' in html and "Roth conversions: By year · Social Security: Primary" in html
    css = (Path(__file__).parents[1] / "flywheel/app/static/input.css").read_text(encoding="utf-8")
    assert "scroll-padding-top: calc(var(--tabs-h)" in css and "height: var(--tabs-h)" in css  # one height drives both


def test_a_short_page_keeps_the_footer_at_the_bottom_of_the_viewport():
    css = (Path(__file__).parents[1] / "flywheel/app/static/input.css").read_text(encoding="utf-8")
    body, main = re.search(r"\bbody \{([^}]*)\}", css).group(1), re.search(r"\bmain \{([^}]*)\}", css).group(1)
    assert "display: flex" in body and "flex-direction: column" in body and "min-height: 100dvh" in body and "flex: 1" in main


def test_save_state_is_a_clear_indicator(opened):
    state = lambda text: re.search(r'<span id="save-state"[^>]*class="state (\w+)"', text).group(1)
    assert state(opened.get(f"/s/{NAME}/setup").text) == "clean"
    assert state(edit(opened, living_expenses="120000").text) == "dirty"
    assert state(edit(opened, living_expenses="abc").text) == "bad"


GROUPS = (
    ("who", "Who and when"),
    ("own", "What you own"),
    ("in", "Money in"),
    ("out", "Money out"),
    ("tax", "Taxes"),
    ("judge", "How results are valued"),
)
# the sections inside each group, in order; those not listed under "open" start collapsed
SECTIONS = {
    "who": [],
    "own": ["inherited", "returns", "contributions", "withdrawals"],
    "in": ["spia"],  # Income and Social Security are plain subheadings, always shown
    "out": ["steps", "temps", "adjs", "events", "health", "qcds"],
    "tax": ["state", "law"],
    "judge": ["comparison", "rpm"],
}
OPEN: set[str] = set()


def test_setup_has_six_groups_in_order_and_the_index_matches_them(opened):
    html = opened.get(f"/s/{NAME}/setup").text
    expected = [x for key, _ in GROUPS for x in (key, *SECTIONS[key])]
    assert re.findall(r'<details[^>]* id="s-(\w+)"', html) == expected
    assert re.findall(r'<a href="#s-(\w+)">([^<]+)</a>', html.split('class="sindex"', 1)[1].split("</nav>", 1)[0]) == list(GROUPS)
    opens = {sid: "open" in attrs for attrs, sid in re.findall(r'<details([^>]*) id="s-(\w+)"', html)}
    assert {k for k, o in opens.items() if o} == {k for k, _ in GROUPS} | OPEN  # the rest start collapsed
    assert '<span class="sum" id="sum-health">ACA off, Medicare on</span>' in html and "none</span>" in html


def test_rpm_options_are_in_one_section_at_the_end(opened):
    html = opened.get(f"/s/{NAME}/setup").text
    rpm = html[html.index('id="s-rpm"') :]
    assert 'name="parity"' in rpm and 'name="heirs_divisor"' in rpm
    assert 'name="parity"' not in html[: html.index('id="s-rpm"')] and 'name="heirs_divisor"' not in html[: html.index('id="s-rpm"')]


def test_editing_updates_the_collapsed_section_summaries(opened):
    r = edit(opened, aca="1", inh1_balance="50,000")
    assert 'hx-swap-oob="innerHTML:#sum-health">ACA on, Medicare on' in r.text and '#sum-inherited">1 inherited IRA<' in r.text


def test_dollar_inputs_are_marked_for_thousands_separators_and_commas_parse(opened):
    html = opened.get(f"/s/{NAME}/setup").text
    money = re.findall(r'<input[^>]*id="f-(\w+)"[^>]*data-money', html)
    assert {"taxable_balance", "living_expenses", "p1_ira", "pension1_amount", "ssp1_pia"} <= set(money)
    assert not any(k in money for k in ("inflation", "start_year", "p1_birth", "taxable_return"))
    assert all('inputmode="decimal"' in m for m in re.findall(r"<input[^>]*data-money[^>]*>", html))
    plain = form.build({**form.DEFAULTS, "taxable_balance": "900000", "living_expenses": "90000"}).scenario
    grouped = form.build({**form.DEFAULTS, "taxable_balance": "900,000", "living_expenses": "$90,000"}).scenario
    assert grouped == plain
    edit(opened, taxable_balance="900,000")
    assert not opened.app.drafts[EXAMPLE].built.errors


# --- scheduled withdrawals, QCDs, cash events and the annuity ----------------------------------------------------

FEATURES = dict(
    wd_p1_ira_1_amount="12000",
    wd_p1_ira_2_amount="500",
    wd_p1_ira_2_start="70",
    qcd1_amount="5000",
    qcd1_start="71",
    qcd1_years="3",
    p1_qcd_offset="1500",
    ev1_age="70",
    ev1_in="50000",
    ev1_label="Gift",
    ev2_age="75",
    ev2_out="20000",
    ev2_ltcg="3000",
    spia="1",
    spia_exclusion="30",
)


def test_setup_has_inputs_and_one_line_summaries_for_the_four_features(opened):
    html = opened.get(f"/s/{NAME}/setup").text
    for key in (
        "wd_p1_ira_1_amount",
        "wd_inh2_1_end",
        "qcd1_on",
        "qcd4_years",
        "p2_qcd_offset",
        "ev1_on",
        "ev1_person",
        "spia",
        "spia_exclusion",
    ):
        assert f'name="{key}"' in html and f'id="err-{key}"' in html, key
    assert 'name="wd_inh1_2_amount"' not in html  # one schedule per inherited IRA
    for sec in ("withdrawals", "qcds", "events", "spia"):
        assert f'id="sum-{sec}">none<' in html
    for money in ("wd_p1_ira_1_amount", "qcd1_amount", "p1_qcd_offset", "ev1_in", "spia_price", "spia_income"):
        assert re.search(rf'name="{money}"[^>]*data-money', html), money
    assert (
        re.search(r'<details class="sect[^"]*" id="s-(withdrawals|qcds|spia)">', html)
        and "<details open" not in html.split('id="s-spia"')[0][-60:]
    )


def test_a_scenario_using_the_four_features_opens_edits_saves_and_reopens_unchanged(opened):
    r = edit(opened, **FEATURES)
    assert r.status_code == 200 and "Unsaved changes" in r.text
    assert 'innerHTML:#sum-withdrawals">2 schedules<' in r.text and 'innerHTML:#sum-qcds">1 stream<' in r.text
    assert 'innerHTML:#sum-events">2 events<' in r.text and "$200,000 buys $14,000 a year from age 70" in r.text
    opened.post(f"/s/{NAME}/save")
    saved, st = store.load(EXAMPLE, folder=opened.app.folder)
    assert (len(saved.events), len(saved.qcds), saved.spia is not None) == (2, 1, True)
    opened.app.drafts.clear()
    page = opened.get(f"/s/{NAME}/setup")
    assert page.status_code == 200 and 'name="ev1_label" value="Gift"' in page.text and 'name="p1_qcd_offset" value="1500"' in page.text
    assert form.values_of(saved, st)["spia_exclusion"] == "30"
    store.save("Copy", saved, st, folder=opened.app.folder)  # a scenario saved by anything else opens too
    assert opened.get("/s/copy/setup").status_code == 200


def test_messages_for_the_four_features_show_beside_their_fields(opened):
    r = edit(opened, wd_p1_ira_2_amount="5", ev1_in="5", qcd1_amount="9", spia="1", spia_price="0")
    for key in ("wd_p1_ira_2_amount", "ev1_age", "qcd1_start", "spia_price"):
        assert f'innerHTML:#err-{key}"><span class="sr-only">Problem: </span>' in r.text, key
    assert "Fix the inputs" not in r.text and "last inputs that worked" in opened.get(f"/s/{NAME}/results").text
    assert (
        "spia_exclusion" not in form.build({**form.DEFAULTS, "spia": "1", "spia_funding": "roth", "spia_exclusion": "x"}).errors
    )  # hidden: not read


def test_the_effects_show_in_year_detail_and_year_by_year(opened):
    base = opened.get(f"/s/{NAME}/detail?y=2033").text
    for line in ("QCD", "Annuity", "Cash events"):
        assert line not in base
    edit(opened, **FEATURES)
    page = opened.get(f"/s/{NAME}/detail?y=2032").text  # person 1 is 70
    assert "Annuity payments (SPIA)" in page and "Cash events, cash in" in page and "Long-term capital gain" not in page
    page = opened.get(f"/s/{NAME}/detail?y=2037").text  # age 75
    assert (
        "Cash events, cash out" in page and "Long-term capital gain from cash events" in page and "Taxable part of annuity payments" in page
    )
    ret = page.split('id="h-tax"', 1)[1]  # Form 1040 order before the AGI
    order = [
        ret.index(x)
        for x in (
            "Taxable part of annuity",
            "Social Security received",
            "Long-term capital gain from cash",
            "Adjusted gross income",
        )
    ]
    assert order == sorted(order)
    page = opened.get(f"/s/{NAME}/detail?y=2033").text
    assert "QCDs paid to charity" in page and "RMDs paid to charity as QCDs" not in page  # no RMD yet at 71
    ret = page.split('id="h-tax"', 1)[1]
    assert (
        ret.index("Roth conversion")
        < ret.index("QCDs paid to charity")
        < ret.index("Social Security received")
        < ret.index("Adjusted gross income")
    )
    edit(opened, qcd1_start="75")
    assert "RMDs paid to charity as QCDs" in opened.get(f"/s/{NAME}/detail?y=2037").text
    table = opened.get(f"/s/{NAME}/results?cols=income").text
    assert "QCDs to charity" in table and "Annuity payments" in table and "Cash events, net" in table
    assert "Annuity payments" in opened.get(f"/s/{NAME}/results?chart=cashflow").text
    assert "Annuity payments" not in opened.get(f"/s/{NAME}/results?chart=wrate").text


def test_a_year_with_these_features_still_adds_up_on_the_page(opened):
    edit(opened, **FEATURES)
    d = opened.app.drafts[EXAMPLE].built
    s, rows = d.scenario, d.cmp.plan.rows
    dol = views.Dollars(True, s.inflation)
    plan = views.figs(s, rows, dol)
    for i in range(len(rows)):
        det = views.detail(s, rows, plan, i, dol)
        assert det["total_in"] - det["total_out"] == det["net"], i


CWD_FIELDS = {"cwd_2028": "1000", "cwd_2030": "2500", "cwd_2031": "0"}


def test_the_conversions_grid_has_a_withdraw_column_in_every_mode(opened):
    for mode, fill in (("entered", "0"), ("schedule", "0"), ("none", "0"), ("none", "1"), ("entered", "1")):
        edit(opened, conv_mode=mode, fill=fill)
        html = opened.get(f"/s/{NAME}/conversions").text
        assert "Withdraw<br>from Roth 1" in html and 'name="cwd_2027"' in html, (mode, fill)
        assert 'name="cwd_2027" value="" inputmode="decimal" spellcheck="false" data-money' in html
    edit(opened, conv_mode="entered", fill="0")
    assert re.search(r'name="conv_2027"[^>]*data-money', opened.get(f"/s/{NAME}/conversions").text)  # shown with thousands separators
    # no conversions at all (mode none, no fill, no withdrawals): the grid and its owner's balances still show
    edit(opened, conv_mode="none", fill="0")
    assert opened.app.drafts[EXAMPLE].built.scenario.conversions is None
    assert 'name="cwd_2030"' in opened.get(f"/s/{NAME}/conversions").text


def test_withdrawals_edit_per_year_and_survive_a_mode_switch(opened):
    r = edit(opened, "conversions", **CWD_FIELDS)
    assert r.status_code == 200 and 'name="cwd_2030"' in r.text and 'value="2500"' in r.text and "Unsaved changes" in r.text
    assert opened.app.drafts[EXAMPLE].built.scenario.conversions.withdrawals == ((2028, 1000), (2030, 2500), (2031, 0))
    opened.post(f"/s/{NAME}/conversions/mode", data={"mode": "schedule"})
    opened.post(f"/s/{NAME}/conversions/mode", data={"mode": "entered"})
    assert opened.app.drafts[EXAMPLE].values["cwd_2030"] == "2500"
    assert edit(opened, "conversions", cwd_2030="abc").text.count("Enter a number") >= 1
    assert "Withdrawal from Roth 1 in 2030" in opened.get(f"/s/{NAME}/conversions").text


def test_a_withdrawal_over_the_conversion_account_shows_the_engine_warning(opened):
    edit(opened, conv_mode="none", cwd_2028="900000000")
    html = opened.get(f"/s/{NAME}/conversions").text
    assert '<li><a href="#conv-2028">2028: the withdrawal from Roth 1 is cut to what it holds after the conversion</a></li>' in html
    assert "2028: scheduled withdrawal from Roth 1 capped" not in html  # no raw engine text here
    assert "2028: the withdrawal from Roth 1 is cut to what it holds after the conversion" in opened.get(f"/s/{NAME}/results").text


def test_withdrawals_show_in_year_detail_and_year_by_year(opened):
    base = opened.get(f"/s/{NAME}/results?cols=overview").text
    edit(opened, cwd_2030="4321")
    assert opened.get(f"/s/{NAME}/results?cols=overview").text != base
    page = opened.get(f"/s/{NAME}/detail?y=2030").text
    row = re.search(r"cash flow</th>((?:<td>[^<]*</td>){5})", page).group(1)
    assert re.findall(r"<td>([^<]*)</td>", row)[2].startswith("−")  # the conversion account (Roth, third) pays out, in real dollars


def test_a_scenario_with_conversion_account_withdrawals_opens_and_saves_unchanged(opened):
    edit(opened, **CWD_FIELDS)
    opened.post(f"/s/{NAME}/save")
    saved, st = store.load(EXAMPLE, folder=opened.app.folder)
    assert saved.conversions.withdrawals == ((2028, 1000), (2030, 2500), (2031, 0))
    opened.app.drafts.clear()
    page = opened.get(f"/s/{NAME}/conversions")
    assert page.status_code == 200 and 'name="cwd_2030" value="2500"' in page.text and "does not show" not in page.text
    assert opened.app.drafts[EXAMPLE].values["cwd_2030"] == "2500"
    assert form.values_of(saved, st) == opened.app.drafts[EXAMPLE].values
    assert "Saved" in edit(opened, cwd_2030="2500").text  # editing back to the saved value is clean


def test_warned_rows_get_a_marker_a_tint_and_a_popover_with_the_figures(opened):
    edit(opened, conv_mode="none", fill="1", fill_kind="agi", fill_agi="1000", cwd_2028="900000000")
    html = opened.get(f"/s/{NAME}/conversions").text
    assert "2027-2036: AGI already above your AGI target before any conversion, so nothing extra is converted (10 years)" in html
    assert (
        'href="#conv-2027"' in html and '<tr id="conv-2027" class="warned">' in html and '<tr id="conv-2037">' in html
    )  # 2037 is past the fill ages
    assert 'class="wmark" popovertarget="warn-2027" aria-label="Warning for 2027: show details"' in html
    pop = re.search(r'<div popover id="warn-2028" class="wpop" role="note">(.*?)</div>', html, re.S).group(1)
    assert re.search(r"AGI is \$[\d,]+, above the \$1,000 limit \(your AGI target\) before any conversion", pop)
    assert "$900,000,000 was set to withdraw from the Roth 1, but it holds $" in pop  # two notes in one year's popover


def test_a_clean_grid_has_no_warning_markers(opened):
    html = opened.get(f"/s/{NAME}/conversions").text
    assert 'class="wmark"' not in html and 'class="warns"' not in html and 'class="warned"' not in html


def test_warning_styles_follow_the_palette_in_both_themes():
    css = (Path(__file__).parents[1] / "flywheel/app/static/input.css").read_text(encoding="utf-8")
    assert "tr.warned" in css and ".wmark" in css and ".wpop" in css and "var(--color-bad)" in css.split(".wmark")[1].split("}")[0]


def test_the_conversions_tab_picks_source_and_target_accounts(opened):
    html = opened.get(f"/s/{NAME}/conversions").text
    assert "Withdraw<br>from Roth 1" in html and '<option value="conv"' in html
    edit(opened, conv_target="conv", tab="conversions")
    html = opened.get(f"/s/{NAME}/conversions").text
    assert 'name="conv_balance"' in html and "Withdraw<br>from Conversion Roth" in html  # RPM's separate conversion account
    edit(opened, people="1", conv_source="p2_ira", conv_target="p1_roth", cwd_2030="5", tab="conversions")  # IRA 2 is person 2's
    assert "IRA 2 is not in the plan" in opened.get(f"/s/{NAME}/conversions").text


PROVOKE_WD = dict(wd_p1_ira_1_amount="900000000", wd_p1_ira_1_start="65", wd_p1_ira_1_end="68")


def test_the_example_plan_has_no_warnings(opened):
    html = opened.get(f"/s/{NAME}/results").text
    assert 'class="wmark"' not in html and 'class="warns"' not in html and "Warnings from the plan" not in html
    assert "Warnings in" not in opened.get(f"/s/{NAME}/detail?y=2030").text


def test_results_group_the_lines_mark_the_rows_and_open_a_popover(opened):
    edit(opened, **PROVOKE_WD)
    html = opened.get(f"/s/{NAME}/results").text
    sect = html.split('id="h-warn"')[1].split("</section>")[0]
    assert re.search(r'<li><a href="#yr-\d{4}">\d{4}(-\d{4})?: the scheduled withdrawal from the IRA 1 is cut to what it holds', sect)
    assert not re.search(r"\d{4}: scheduled withdrawal from", html)  # no raw engine text
    year = int(re.search(r'<tr id="yr-(\d{4})" class="warned">', html).group(1))
    assert re.search(
        rf'<th scope="row">{year} <button type="button" class="wmark" popovertarget="warn-{year}" aria-label="Warning for {year}: show details">',
        html,
    )
    pop = re.search(rf'<div popover id="warn-{year}" class="wpop" role="note">(.*?)</div>', html, re.S).group(1)
    assert "was scheduled to withdraw from the IRA 1, but only $" in pop and "own dollars" in pop
    assert html.count('class="warned"') == html.count('class="wmark"')
    assert 'id="yr-' + str(year + 0) + '"' in opened.get(f"/s/{NAME}/results?cols=taxes").text  # every column set carries the markers
    assert 'class="wmark"' in opened.get(f"/s/{NAME}/results?cols=taxes").text


def test_year_detail_has_a_panel_for_that_year_only(opened):
    edit(opened, **PROVOKE_WD)
    html = opened.get(f"/s/{NAME}/results").text
    year = int(re.search(r'<tr id="yr-(\d{4})" class="warned">', html).group(1))
    page = opened.get(f"/s/{NAME}/detail?y={year}").text
    panel = page.split('id="h-wn"')[1].split("</section>")[0]
    assert f"Warnings in {year}" in page and "was scheduled to withdraw from the IRA 1" in panel and "own dollars" in panel
    clean = next(y for y in range(2027, 2057) if f'id="yr-{y}" class="warned"' not in html)
    assert "Warnings in" not in opened.get(f"/s/{NAME}/detail?y={clean}").text


def test_warning_popovers_wrap_inside_the_nowrap_year_table():
    css = (Path(__file__).parents[1] / "flywheel/app/static/input.css").read_text(encoding="utf-8")
    assert "white-space: normal" in css.split(".wpop {")[1].split("}")[0]  # table.years th/td are nowrap, and a popover inherits it


def test_new_blank_scenario_has_no_money(opened):
    opened.post("/new", data={"name": "Blank"})
    s, _ = store.load("Blank", folder=opened.app.folder)
    assert s.living_expenses == 0
    assert opened.get("/s/blank/setup").status_code == 200


def test_the_shipped_example_is_clearly_ahead_of_its_baseline():
    b = form.build(form.EXAMPLE)
    d = b.cmp.diff
    assert d.ending_pv > 0 and d.taxes_pv < 0 and d.after_tax_income_pv > 0 and b.cmp.heirs_benefit > 0


def test_the_strip_says_what_the_baseline_is(opened):
    strip = re.search(r'<div id="strip".*?</p>', opened.get(f"/s/{NAME}/setup").text, re.S).group(0)
    assert "baseline: this plan without conversions" in strip and "primary benefits" not in strip
    strip = re.search(r'<div id="strip".*?</p>', edit(opened, ss_case="alternate").text, re.S).group(0)
    assert "on the primary benefits" in strip


def test_results_name_their_assumptions_and_sources(opened):
    html = opened.get(f"/s/{NAME}/results").text
    panel = re.search(r'id="assumptions".*?</details>', html, re.S).group(0)
    assert html.index('id="assumptions"') < html.index('class="picker"')
    assert "setup#s-state" in panel
    assert "2026 to 2027 data files" in panel and "Years after 2027 are projected" in panel
    assert "flat 4% of state AGI" in panel and "parity mode" not in panel.split("RPM v27 quirks</a>:")[1][:40]
    assert "one-year estimate" not in panel
    edit(opened, parity="1")
    panel = re.search(r'id="assumptions".*?</details>', opened.get(f"/s/{NAME}/results").text, re.S).group(0)
    assert "RPM&#39;s one-year estimate" in panel or "RPM's one-year estimate" in panel


def test_per_account_returns_sit_in_the_returns_group(opened):
    html = opened.get(f"/s/{NAME}/setup").text
    returns = html.split('id="s-returns"', 1)[1].split("</details>", 1)[0]
    elsewhere = html.replace(returns, "")
    for key in ("taxable_return", "p1_ira_return", "p2_roth_return", "inh1_rate", "inh2_rate"):
        assert f'name="{key}"' in returns
        assert f'name="{key}"' not in elsewhere


def test_setup_groups_shares_and_inflation(opened):
    html = opened.get(f"/s/{NAME}/setup").text
    section = lambda sid: html.split(f'id="{sid}"', 1)[1].split("</details>", 1)[0]  # noqa: E731
    assert 'name="qualified_share"' in section("s-returns") and 'name="undist_share"' in section("s-returns")
    assert 'name="inflation"' in section("s-out")
    assert 'class="only-two"' not in section("s-returns").split("Mix of each account", 1)[1]


def test_discard_drops_unsaved_edits_and_reopens_the_saved_file(opened):
    state = lambda text: re.search(r'<span id="save-state"[^>]*class="state (\w+)"', text).group(1)
    page = opened.get(f"/s/{NAME}/setup").text
    saved = re.search(r'name="living_expenses" value="([^"]*)"', page).group(1)
    assert f'action="/s/{NAME}/discard"' in page
    edit(opened, living_expenses="123456")
    assert 'value="123456"' in opened.get(f"/s/{NAME}/setup").text  # a reload keeps the edit
    r = opened.post(f"/s/{NAME}/discard", data={"next": f"/s/{NAME}/results"}, follow_redirects=False)
    assert (r.status_code, r.headers["location"]) == (303, f"/s/{NAME}/results")
    page = opened.get(f"/s/{NAME}/setup").text
    assert state(page) == "clean" and f'name="living_expenses" value="{saved}"' in page


def test_withdrawal_rate_chart_says_what_it_measures(opened):
    html = opened.get(f"/s/{NAME}/results?chart=wrate").text
    assert ">Withdrawals</span>" in html and "Portfolio withdrawal rate" in html
    assert "not covered by income, as a share of the portfolio at the start of the year" in html


def test_social_security_tax_free_year_sits_with_taxes(opened):
    html = opened.get(f"/s/{NAME}/setup").text
    taxes = html.split('id="s-tax"', 1)[1].split('id="s-judge"', 1)[0]
    assert 'name="ss_tax_ends"' in taxes and "Social Security tax-free from" in taxes
    assert 'name="ss_tax_ends"' not in html.split('id="s-ss"', 1)[1].split("</details>", 1)[0]


def test_a_file_changed_on_disk_reopens_unless_the_draft_has_edits(opened):
    folder = opened.app.folder
    s, st = store.load(EXAMPLE, folder)
    store.save(EXAMPLE, s.__class__(**{**s.__dict__, "living_expenses": D(12345)}), st, folder=folder)
    assert 'name="living_expenses" value="12345"' in opened.get(f"/s/{NAME}/setup").text
    edit(opened, living_expenses="777")
    store.save(EXAMPLE, s, st, folder=folder)  # an unsaved edit is never thrown away
    assert 'name="living_expenses" value="777"' in opened.get(f"/s/{NAME}/setup").text


def test_text_fields_ask_for_a_text_keyboard_and_amounts_for_a_numeric_one(opened):
    html = opened.get(f"/s/{NAME}/setup").text

    def mode(key):
        return re.search(rf'<input[^>]*id="f-{key}"[^>]*inputmode="(\w+)"', html).group(1)

    assert mode("ev1_label") == "text" and mode("ssp1_fra") == "text" and mode("ssp1_pia") == "decimal" and mode("ev1_age") == "decimal"


def test_unit_words_are_in_the_label_and_inherited_groups_are_named(opened):
    html = opened.get(f"/s/{NAME}/setup").text
    assert re.search(r'<label for="f-inflation">Inflation<span class="sr-only"> \(percent\)</span></label>', html)
    assert re.search(r'<label for="f-taxable_balance">Taxable balance<span class="sr-only"> \(dollars\)</span></label>', html)
    assert (
        'role="group" aria-labelledby="inh1-h"><div class="evhead"><h4 id="inh1-h">Inherited IRA 1' in html
        and 'aria-labelledby="inh2-h"' in html
    )


def test_a_switched_off_qcd_stream_saves_and_reopens_editable(opened):
    r = edit(opened, **FEATURES, qcd1_on="0")
    assert 'innerHTML:#sum-qcds">none, 1 off<' in r.text
    opened.post(f"/s/{NAME}/save")
    saved, _ = store.load(EXAMPLE, folder=opened.app.folder)
    assert [q.include for q in saved.qcds] == [False]
    opened.app.drafts.clear()
    page = opened.get(f"/s/{NAME}/setup").text
    assert "can't be edited here yet" not in page and 'name="qcd1_amount" value="5000"' in page
    for key, checked in (("qcd1_on", False), ("qcd2_on", True)):
        assert (" checked" in re.search(rf'<input[^>]*type="checkbox" id="f-{key}"[^>]*>', page)[0]) is checked, key


def test_a_switched_off_event_saves_and_reopens_editable(opened):
    r = edit(opened, **FEATURES, ev1_on="0")
    assert 'innerHTML:#sum-events">1 event, 1 off<' in r.text
    opened.post(f"/s/{NAME}/save")
    saved, _ = store.load(EXAMPLE, folder=opened.app.folder)
    assert [e.include for e in saved.events] == [False, True]
    opened.app.drafts.clear()
    page = opened.get(f"/s/{NAME}/setup").text
    assert "can't be edited here yet" not in page and 'name="ev1_label" value="Gift"' in page
    for key, checked in (("ev1_on", False), ("ev2_on", True)):
        assert (" checked" in re.search(rf'<input[^>]*type="checkbox" id="f-{key}"[^>]*>', page)[0]) is checked, key


def test_there_is_no_test_targets_tab_and_the_conversions_tab_points_to_the_comparison(opened):
    import re

    r = opened.get(f"/s/{NAME}/conversions")
    labels = re.findall(
        r"<a href=\"/s/[^/]+/\w+\" data-label=\"[^\"]+\"(?: aria-current=\"page\")?>([^<]+)</a>",
        r.text.split('class="tabs"')[1].split("</nav>")[0],
    )
    assert labels == ["Setup", "Roth conversions", "Year detail", "Results", "Cash flow", "Compare"]
    for fill in ("0", "1"):
        opened.post(f"/s/{NAME}/edit", data={"fill": fill, "_tab": "conversions"})
        page = opened.get(f"/s/{NAME}/conversions").text
        assert (
            "Each target's Compare button tries others in its place, keeping the rest of your plan." in page
            and "Test targets</a>" not in page
        )
        assert '<a href="#sweep-box">test each target by itself</a>.' in page


def test_unexpected_error_renders_the_error_page(opened, monkeypatch):
    monkeypatch.setattr("flywheel.app.views.figs", lambda *a: 1 / 0)
    r = TestClient(opened.app, base_url="http://127.0.0.1:8765", raise_server_exceptions=False).get(f"/s/{NAME}/compare")
    assert r.status_code == 500 and "Something went wrong" in r.text


def test_prior_magi_boxes_name_their_years(opened):
    html = opened.get(f"/s/{NAME}/setup").text
    start = int(opened.app.drafts[EXAMPLE].values["start_year"])
    assert f">Medicare MAGI, {start - 2}<" in html and f">Medicare MAGI, {start - 1}<" in html  # the two years before the plan


def test_cash_flow_year_has_previous_and_next_like_year_detail(opened):
    first = opened.get(f"/s/{NAME}/cashflow").text
    y = opened.app.drafts[EXAMPLE].built.cmp.plan.rows[0].year
    assert "Previous year" not in first and f'href="?year={y}" aria-label="First year, {y}"' in first  # the whole plan leads to year 1
    one = opened.get(f"/s/{NAME}/cashflow?year={y}").text
    assert "Previous year" not in one and 'href="?" aria-label="Whole plan"' in one  # and year 1 back to it
    assert f'href="?year={y + 1}" aria-label="Next year, {y + 1}"' in one
    mid = opened.get(f"/s/{NAME}/cashflow?year={y + 1}").text
    assert f'href="?year={y}" aria-label="Previous year, {y}"' in mid and f'href="?year={y + 2}"' in mid


def test_results_headline_gives_the_net_and_when_the_conversions_pay_off(opened):
    html = opened.get(f"/s/{NAME}/results").text
    lede = re.search(r'<h2 class="lede">([^<]*)</h2>', html).group(1)
    assert re.fullmatch(r"With these conversions you end \$[\d,]+ better off after all taxes, and ahead from the first year\.", lede)
    net = re.search(r"Value of conversions</dt><dd>\+([\d,]+)<", html).group(1)
    assert f"${net} better off" in lede  # the same figure as the strip's headline


def test_setup_notes_are_tied_to_their_fields(opened):
    html = opened.get(f"/s/{NAME}/setup").text
    ids = set(re.findall(r'\bid="([^"]+)"', html))
    refs = {r for group in re.findall(r'aria-describedby="([^"]+)"', html) for r in group.split()}
    assert refs <= ids, refs - ids
    for key, hint in (
        ("p1_birth_month", "hint-birth-month"),
        ("p2_rmd_age", "hint-rmd-age"),
        ("ssa2_age", "hint-ss-age"),
        ("ssp1_extra", "hint-ss-extra_to"),
    ):
        assert re.search(rf'id="f-{key}"[^>]*aria-describedby="err-{key} {hint}"', html)


SLOTS_23 = dict(
    fill_kind="bracket", fill_bracket="12", fill_from="62", fill_to="64",
    fill2_kind="aca", fill2_aca="250", fill2_from="60", fill2_to="64",
    fill3_kind="agi", fill3_agi="90000", fill3_change="2", fill3_from="65", fill3_to="70",
)  # fmt: skip


def test_limits_2_and_3_save_and_load(opened):
    r = edit(opened, "conversions", conv_mode="none", **SLOTS_23)
    d = opened.app.drafts[EXAMPLE]
    assert r.status_code == 200 and d.dirty
    got = [(f.kind, f.value, f.start_age, f.end_age, f.change) for f in d.built.scenario.conversions.fills]
    assert got == [("bracket", D("0.12"), 62, 64, 0), ("aca", D("2.5"), 60, 64, 0), ("agi", D(90000), 65, 70, D("0.02"))]
    opened.post(f"/s/{NAME}/save")
    saved, st = store.load(EXAMPLE, folder=opened.app.folder)
    assert len(saved.conversions.fills) == 3
    opened.app.drafts.clear()
    html = opened.get(f"/s/{NAME}/conversions").text
    assert 'option value="aca" selected>' in html and 'option value="agi" selected>' in html
    assert 'name="fill2_aca" value="250"' in html and 'name="fill3_agi" value="90000"' in html and 'name="fill3_to" value="70"' in html
    v = form.values_of(saved, st)
    assert {k: v[k] for k in SLOTS_23 if k != "fill3_change"} == {k: s for k, s in SLOTS_23.items() if k != "fill3_change"}
    assert opened.app.drafts[EXAMPLE].values["fill"] == "1" and not opened.app.drafts[EXAMPLE].dirty  # loads as it was saved


def test_a_slot_set_to_none_is_cleared_and_slots_2_and_3_follow_slot_1(opened):
    edit(opened, "conversions", conv_mode="none", **SLOTS_23)
    d = opened.app.drafts[EXAMPLE]
    edit(opened, "conversions", fill2_kind="none")  # the second is cleared: the chain stops there, so the third is not read either
    assert [f.kind for f in d.built.scenario.conversions.fills] == ["bracket"] and d.values["fill2_kind"] == "none"
    edit(opened, "conversions", fill2_kind="aca", fill3_kind="none")
    assert [f.kind for f in d.built.scenario.conversions.fills] == ["bracket", "aca"]
    edit(opened, "conversions", fill_kind="none")  # no first limit: no limits, whatever the others hold
    assert d.values["fill"] == "0" and d.built.scenario.conversions is None and d.values["fill2_kind"] == "aca"


def test_a_bad_field_in_slot_2_shows_under_that_slot_and_a_hidden_kind_is_not_read(opened):
    edit(opened, "conversions", conv_mode="none", fill_kind="bracket", fill2_kind="aca", fill2_aca="x", fill3_kind="agi", fill3_agi="y")
    d = opened.app.drafts[EXAMPLE]
    assert set(d.built.errors) == {"fill2_aca", "fill3_agi"}
    edit(opened, "conversions", fill2_kind="none")
    assert d.built.errors == {}  # the third is behind a None second: hidden, so not read
    edit(opened, "conversions", fill2_kind="bracket", fill3_kind="none", fill_from="70", fill2_from="70", fill2_to="65")
    assert d.built.errors == {"fill2_to": "Ends before it starts"}


def test_add_as_target_1_clears_targets_2_and_3_kept_behind_a_none(opened):
    edit(opened, "conversions", conv_mode="none", fill="0", **SLOTS_23)
    d = opened.app.drafts[EXAMPLE]
    use(opened, {"target": "bracket:0.24", "from": "65", "to": "74"})
    assert (d.values["conv_mode"], d.values["fill"], d.values["fill_kind"], d.values["fill_bracket"]) == ("none", "1", "bracket", "24")
    assert (d.values["fill2_kind"], d.values["fill3_kind"]) == ("none", "none")
    assert [(f.kind, f.value) for f in d.built.scenario.conversions.fills] == [("bracket", D("0.24"))]


def test_posting_the_conversions_form_unchanged_leaves_the_draft_clean_with_several_limits(opened):
    opened.get(f"/s/{NAME}/conversions")  # no limits: the three Limit selects all show None
    assert edit(opened, "conversions", fill_kind="none", fill2_kind="none", fill3_kind="none").status_code == 200
    assert not opened.app.drafts[EXAMPLE].dirty
    edit(opened, "conversions", conv_mode="none", **SLOTS_23)
    opened.post(f"/s/{NAME}/save")
    opened.app.drafts.clear()
    opened.get(f"/s/{NAME}/conversions")
    d = opened.app.drafts[EXAMPLE]
    same = {k: d.values[k] for k in SLOTS_23}
    assert edit(opened, "conversions", **same).status_code == 200 and not d.dirty


def remove(c, n, **kw):
    return c.post(f"/s/{NAME}/removerow?remove=fill&row={n}", data={"_tab": "conversions", **kw})


def add(c, **kw):
    return c.post(f"/s/{NAME}/addrow?add=fill", data={"_tab": "conversions", **kw})


def limits(d):
    return [(f.kind, f.value, f.start_age, f.end_age) for f in d.built.scenario.conversions.fills]


def test_removing_limit_2_of_3_moves_3_up_and_clears_the_last(opened):
    edit(opened, "conversions", conv_mode="none", **SLOTS_23)
    d = opened.app.drafts[EXAMPLE]
    r = remove(opened, 2, **SLOTS_23)  # the browser posts the whole form with the button's value
    assert r.headers["HX-Redirect"].endswith("/conversions#f-fill_kind") and r.headers["HX-Refresh"] == "true"
    assert limits(d) == [("bracket", D("0.12"), 62, 64), ("agi", D(90000), 65, 70)]
    assert (d.values["fill2_kind"], d.values["fill2_agi"], d.values["fill2_change"], d.values["fill2_from"]) == ("agi", "90000", "2", "65")
    assert {k: v for k, v in d.values.items() if k.startswith("fill3_")} == {f"fill3_{k}": v for k, v in form.FILL_SLOT.items()}


def test_removing_limit_1_of_2_moves_2_into_1(opened):
    edit(opened, "conversions", conv_mode="none", **SLOTS_23)
    d = opened.app.drafts[EXAMPLE]
    remove(opened, 2, **SLOTS_23)
    r = remove(opened, 1)
    assert r.headers["HX-Redirect"].endswith("#f-fill_kind")
    assert limits(d) == [("agi", D(90000), 65, 70)] and (d.values["fill"], d.values["fill_kind"], d.values["fill2_kind"]) == (
        "1",
        "agi",
        "none",
    )
    assert d.values["fill_change"] == "2" and d.values["fill_from"] == "65"


def test_removing_the_only_limit_is_limit_none_and_removing_3_focuses_limit_2(opened):
    edit(opened, "conversions", conv_mode="none", fill_kind="aca", fill_aca="250")
    d = opened.app.drafts[EXAMPLE]
    remove(opened, 1)
    assert (
        d.values["fill"] == "0" and d.built.scenario.conversions is None and (d.values["fill_kind"], d.values["fill_aca"]) == ("aca", "250")
    )
    edit(opened, "conversions", **SLOTS_23)
    r = remove(opened, 3)
    assert r.headers["HX-Redirect"].endswith("#f-fill2_kind") and [x[0] for x in limits(d)] == ["bracket", "aca"]
    assert remove(opened, 9).status_code == 422 and remove(opened, 0).status_code == 422  # not a slot


def test_removing_then_adding_the_same_values_again_matches_the_saved_draft(opened):
    edit(opened, "conversions", conv_mode="none", **SLOTS_23)
    opened.post(f"/s/{NAME}/save")
    d = opened.app.drafts[EXAMPLE]
    assert not d.dirty
    remove(opened, 2, **SLOTS_23)
    assert d.dirty and len(limits(d)) == 2
    # the limits typed back in; a browser posts every field, so the second's leftover AGI fields (from the third moved up) are reset too
    edit(opened, "conversions", **SLOTS_23, fill2_agi="100000", fill2_change="0")
    assert limits(d) == [("bracket", D("0.12"), 62, 64), ("aca", D("2.5"), 60, 64), ("agi", D(90000), 65, 70)] and not d.dirty
    remove(opened, 1, **SLOTS_23)
    assert d.dirty and d.values["fill_kind"] == "aca"
    opened.post(f"/s/{NAME}/discard")  # Discard changes restores the saved limits
    assert len(opened.app.drafts[EXAMPLE].built.scenario.conversions.fills) == 3


def test_the_add_and_remove_buttons_are_always_in_the_markup_and_the_css_hides_them(opened):
    """Only #conv-grid is swapped on an edit, so nothing in step 2 may depend on the stored values: a limit picked in the Limit select must
    show Add another target without a reload. The :has rules in app.css hide what has no limit before it."""
    add_btn = (
        '<p class="addlimit"><button type="button" hx-post="/s/example_couple/addrow?add=fill" class="btn">Add another target</button></p>'
    )
    x = 'hx-post="/s/example_couple/removerow?remove=fill&amp;row={n}" class="btn rm{first}" aria-label="Remove target {n}" title="Remove">×</button>'
    for state in (
        {},
        {"fill_kind": "bracket"},
        {"fill_kind": "bracket", "fill2_kind": "aca"},
        {"fill_kind": "bracket", "fill2_kind": "aca", "fill3_kind": "agi"},
    ):
        if state:
            edit(opened, "conversions", **state)
        html = opened.get(f"/s/{NAME}/conversions").text
        step2 = html.split("<h3>2.")[1].split('id="conv-grid"')[0]
        assert add_btn in html and 'id="fslot-2"' in html and 'id="fslot-3"' in html, state
        assert " hidden" not in step2, state
        assert all(x.format(n=n, first=" rm-first" if n == 1 else "") in html for n in (1, 2, 3)), state
    css = (Path(__file__).parent.parent / "flywheel/app/static/app.css").read_text()
    for hook in (
        ".stepbox:has(#f-fill_kind option[value=none]:checked) :is(#fslot-2,#fslot-3,.addlimit,.rm-first)",
        ".stepbox:has(#f-fill2_kind option[value=none]:checked) :is(#fslot-2,#fslot-3,.rm-first)",
        ".stepbox:has(#f-fill3_kind option[value=none]:checked) #fslot-3",
        ".fslot>.rm{padding:0 8px;position:absolute;top:-3px;right:0}",  # the × on its target's header line, inside the column
    ):
        assert hook in css, hook


def test_add_another_limit_fills_the_next_slot_with_a_default_and_reloads_at_it(opened):
    assert add(opened).headers.get("HX-Redirect") is None  # no first limit yet: nothing to add to
    edit(opened, "conversions", conv_mode="none", fill_kind="aca", fill_aca="250")
    opened.post(f"/s/{NAME}/save")
    d = opened.app.drafts[EXAMPLE]
    r = add(opened, fill_kind="aca", fill_aca="250")
    assert r.headers["HX-Redirect"].endswith("/conversions#f-fill2_kind") and r.headers["HX-Refresh"] == "true"
    assert (
        [x[0] for x in limits(d)] == ["aca", "bracket"] and (d.values["fill2_bracket"], d.values["fill2_from"]) == ("22", "65") and d.dirty
    )
    assert add(opened).headers["HX-Redirect"].endswith("#f-fill3_kind") and len(limits(d)) == 3
    assert add(opened).headers.get("HX-Redirect") is None and len(limits(d)) == 3  # three is the most
    remove(opened, 3)
    remove(opened, 2)
    assert not d.dirty  # back to the saved single limit


def test_removing_a_limit_leaves_a_clean_draft_clean_only_when_nothing_changes(opened):
    opened.get(f"/s/{NAME}/conversions")
    d = opened.app.drafts[EXAMPLE]
    remove(opened, 2)  # no limits at all: the scenario is as it was
    assert not d.dirty


def test_set_by_words():
    assert [views.set_by(x) for x in (None, ("minimum", ""), ("limit", "ACA 400%"), ("all", "IRA 1"))] == [
        "",
        "Minimum",
        "ACA 400%",
        "All of IRA 1",
    ]


def test_the_grid_has_a_set_by_column_only_with_a_limit(opened):
    assert "Set by" not in opened.get(f"/s/{NAME}/conversions").text
    edit(opened, "conversions", conv_mode="none", fill_kind="bracket", fill_bracket="22", fill_from="65", fill_to="67")
    html = opened.get(f"/s/{NAME}/conversions").text
    assert '<th scope="col" class="l setby">Set by</th>' in html and html.count('<td class="l setby">22% bracket</td>') == 3
    assert "conversion set by 22% bracket" in html  # in the row's screen-reader text
    edit(opened, "conversions", conv_mode="entered", conv_2027="900000")  # a step 1 amount above the limit
    html = opened.get(f"/s/{NAME}/conversions").text
    assert '<td class="l setby">Minimum</td>' in html
    edit(opened, "conversions", fill_kind="none")
    assert "Set by" not in opened.get(f"/s/{NAME}/conversions").text


def test_the_conversions_intro_names_the_account_the_withdraw_column_takes_money_from_and_the_key_says_what_the_bars_measure(opened):
    html = opened.get(f"/s/{NAME}/conversions").text
    assert '<span id="wd-into">Roth 1</span>, the account conversions go into, in any mode' in html
    assert "the conversion account in any mode" not in html and "Each row shows where the year" not in html
    assert (
        "Bars show taxable income after the deduction (AGI is before it)" in html
        and "<caption>" in html
        and "Figures and tax brackets are in each year's own dollars." in html
    )  # the key is the table's visible caption


def head_of(page):
    return re.search(r"<thead>.*?</thead>", page, re.S)[0]


def test_the_bar_column_header_labels_the_bracket_marks_at_the_rows_own_tick_positions(opened):
    page = opened.get(f"/s/{NAME}/conversions").text
    head = re.search(r'<svg class="ticklab" aria-hidden="true">(.*?)</svg>', page, re.S)[1]
    labels = re.findall(r'<text x="([\d.]+)%"[^>]*>([^<]*)</text>', head)
    assert [t for _, t in labels] == ["12%", "22%", "24%"]  # the three marks, none dropped for room
    ticks = views.conversion_rows(
        opened.app.drafts[EXAMPLE].built.scenario,
        opened.app.drafts[EXAMPLE].built.cmp.plan.rows,
        form.conv_accounts(opened.app.drafts[EXAMPLE].values),
    )[0]["ticks"]
    assert [float(x) for x, _ in labels] == [round(x * 100, 1) for x, _ in ticks]  # same place as the marks on the first row's bar
    assert "Marks show where the 12%, 22%, and 24% brackets start" in page  # the caption says what the marks are
    assert (
        '<span class="barkey">' in head_of(page) and "Other</span>" in page and "Conversion</span>" in page
    )  # the swatches sit in the column header
    css = (Path(__file__).parents[1] / "flywheel/app/static/input.css").read_text(encoding="utf-8")
    assert ".ticklab" in css and "table.convs td input.amt.wd" in css and 'class="amt wd' in page  # lighter, narrower Withdraw inputs


def test_the_irmaa_note_shows_only_without_medicare_inputs_and_only_in_the_irmaa_block(opened):
    page = unescape(opened.get(f"/s/{NAME}/conversions").text)
    note = "The IRMAA target needs Model Medicare IRMAA surcharges, in"
    assert note not in page  # the example has Medicare inputs
    edit(opened, medicare="0")
    page = unescape(opened.get(f"/s/{NAME}/conversions").text)
    assert page.count(note) == 3  # one per target block, each inside its own IRMAA fields
    assert f'<a href="/s/{NAME}/setup#f-medicare">Setup</a> under Health insurance.' in page
    assert len(re.findall(rf'<div class="k-irmaa">.*?{re.escape(note)}.*?<div class="k-aca">', page, re.S)) == 3
    assert "Fill amounts are rounded down to the Round to step in Setup (at least $1 with automatic withdrawals)." in page
    assert "withdrawals). The IRMAA target" not in page  # the rounding sentence no longer carries it
    css = (Path(__file__).parents[1] / "flywheel/app/static/input.css").read_text(encoding="utf-8")
    assert ".fslot:not(:has(option[value=irmaa]:checked)) .k-irmaa" in css  # live with the select


def _slot(page, n):
    """The markup of target n's block on the Roth conversions tab."""
    return re.search(
        rf'<div class="fslot"[^>]*?>(?:(?!<div class="fslot").)*?Target {n}</legend>.*?(?=<div class="fslot"|<p class="addlimit")',
        page,
        re.S,
    )[0]


def test_each_target_is_a_collapsible_section_whose_summary_reads_like_its_fill_to(opened):
    edit(opened, tab="conversions", conv_mode="none", fill="1", fill_kind="bracket", fill_bracket="22", fill_from="50", fill_to="65")
    sums = views.fill_sums(opened.app.drafts[EXAMPLE].values)
    assert sums == {"fill": "22% bracket · ages 50 to 65", "fill2": "", "fill3": ""}
    edit(opened, tab="conversions", fill_to="", fill_from="65", fill2_kind="irmaa", fill2_irmaa="0", fill2_from="", fill2_to="")
    edit(opened, tab="conversions", fill3_kind="aca", fill3_aca="400", fill3_from="50", fill3_to="64")
    sums = views.fill_sums(opened.app.drafts[EXAMPLE].values)
    assert sums == {
        "fill": "22% bracket · age 65 to the end of the plan",
        "fill2": "IRMAA tier 0 · the whole plan",
        "fill3": "ACA 400% · ages 50 to 64",
    }
    edit(opened, tab="conversions", fill3_from="0")  # a blank From age reloads as 0
    assert views.fill_sums(opened.app.drafts[EXAMPLE].values)["fill3"] == "ACA 400% · up to age 64"
    edit(opened, tab="conversions", fill3_kind="agi", fill3_agi="90,000", fill3_change="2", fill3_from="70", fill3_to="")
    assert views.fill_sums(opened.app.drafts[EXAMPLE].values)["fill3"] == "AGI $90,000 (+2% a year) · age 70 to the end of the plan"
    page = opened.get(f"/s/{NAME}/conversions").text
    for n, pre in ((1, "fill"), (2, "fill2"), (3, "fill3")):
        block = _slot(page, n)
        assert f'<summary><span>Target {n}</span><span class="sum" id="sum-{pre}">' in block and "<fieldset>" in block
        assert '<details class="sect">' in block  # three targets: each starts collapsed
        head = block.split("</summary>")[0]
        assert "Remove target" not in head and "data-compare" not in head  # the × and Compare are not inside the toggle
        assert f'aria-label="Remove target {n}"' in block.split("</details>")[1]  # the × stays when collapsed
        assert f'data-compare="{n}"' in block.split("</details>")[0]  # the target's Compare button collapses with it
    assert "22% bracket · age 65 to the end of the plan" in page
    r = edit(opened, tab="conversions", fill_bracket="24")  # the edit response carries the new summaries out of band
    assert '<span hx-swap-oob="innerHTML:#sum-fill">24% bracket · age 65 to the end of the plan</span>' in r.text


def test_a_target_with_fill_to_none_has_no_summary_and_one_target_starts_open(opened):
    edit(opened, tab="conversions", conv_mode="none", fill="0")
    block = _slot(opened.get(f"/s/{NAME}/conversions").text, 1)
    assert '<details class="sect" open>' in block and 'id="sum-fill"></span>' in block
    edit(opened, tab="conversions", fill="1", fill_kind="bracket", fill_bracket="22")
    assert '<details class="sect" open>' in _slot(opened.get(f"/s/{NAME}/conversions").text, 1)  # one target: open
    edit(opened, tab="conversions", fill2_kind="bracket", fill2_bracket="24")
    page = opened.get(f"/s/{NAME}/conversions").text
    assert '<details class="sect">' in _slot(page, 1) and '<details class="sect">' in _slot(page, 2)  # two: collapsed
    edit(opened, tab="conversions", fill2_from="70", fill2_to="60")  # a message opens the target that has it
    page = opened.get(f"/s/{NAME}/conversions").text
    assert '<details class="sect">' in _slot(page, 1) and '<details class="sect" open>' in _slot(page, 2)


def test_the_page_address_of_an_added_target_opens_it(opened):
    js = (Path(__file__).parents[1] / "flywheel/app/static/app.js").read_text(encoding="utf-8")
    assert (
        'closest("details")' in js and "openHash()" in js
    )  # #f-fill2_kind opens the details holding that select (Add and Remove reload there)


def test_show_withdrawals_is_a_view_option_off_by_default_that_only_an_entered_amount_forces_on(opened):
    page = opened.get(f"/s/{NAME}/conversions").text
    box = re.search(r'<input[^>]*id="show-wd"[^>]*>', page)[0]
    assert (
        'type="checkbox"' in box and " checked" not in box and " disabled" not in box and "name=" not in box
    )  # a real box, off, never sent
    assert '<label for="show-wd">Show withdrawals</label>' in page and "data-wd-forced" not in page
    assert page.count('class="wdcol"') == 1 + len(re.findall(r'name="cwd_\d+"', page))  # the header and every year's cell are one column
    css = (Path(__file__).parents[1] / "flywheel/app/static/input.css").read_text(encoding="utf-8")
    assert (
        ".convform:not(:has(#show-wd:checked)) :is(.wdcol, .wdnote) { display: none; }" in css
    )  # read from the box, which the grid swaps never touch
    r = edit(opened, tab="conversions", cwd_2028="0")  # $0 is an amount too
    assert "data-wd-forced" in r.text
    page = opened.get(f"/s/{NAME}/conversions").text
    box = re.search(r'<input[^>]*id="show-wd"[^>]*>', page)[0]
    assert " checked" in box and " disabled" in box and "Shown while any year has a withdrawal" in page
    r = edit(opened, tab="conversions", cwd_2028="")
    assert "data-wd-forced" not in r.text
    assert " disabled" not in re.search(r'<input[^>]*id="show-wd"[^>]*>', opened.get(f"/s/{NAME}/conversions").text)[0]


def test_toggling_show_withdrawals_is_not_an_edit(opened):
    opened.get(f"/s/{NAME}/conversions")
    d = opened.app.drafts[EXAMPLE]
    before, dirty = dict(d.values), d.dirty
    js = (Path(__file__).parents[1] / "flywheel/app/static/app.js").read_text(encoding="utf-8")
    assert '.viewopt")?.addEventListener("input", (e) => e.stopPropagation())' in js  # the box's input event never reaches the edit form
    assert "show-wd" not in "".join(d.values) and d.values == before and d.dirty == dirty  # nothing of it is in the scenario


def test_the_intro_names_the_into_account_and_follows_it_in_the_edit_response(opened):
    page = opened.get(f"/s/{NAME}/conversions").text
    assert '<span id="wd-into">Roth 1</span>, the account conversions go into, in any mode' in page
    assert "The Withdraw column takes money out" not in page and "wdintro" not in page
    assert page.index('id="show-wd"') < page.index('class="note wdnote"') < page.index('id="conv-grid"')  # the box's note, in the settings
    r = edit(opened, tab="conversions", conv_target="conv", conv_balance="50000", conv_return="4")
    assert (
        'hx-swap-oob="innerHTML:#wd-into">Conversion Roth<' in r.text
    )  # only the grid is swapped, so the name follows by an out-of-band swap
    css = (Path(__file__).parents[1] / "flywheel/app/static/input.css").read_text(encoding="utf-8")
    assert ":not(:has(#show-wd:checked)) :is(.wdcol, .wdnote) { display: none; }" in css  # shown only while the box is checked


def test_the_converted_column_header_is_one_word_with_the_accounts_for_screen_readers(opened):
    page = opened.get(f"/s/{NAME}/conversions").text
    assert '<th scope="col">Converted<span class="sr-only"> from IRA 1 to Roth 1</span></th>' in page
    assert "Convert<br>" not in page


def test_the_whole_plan_compare_button_stays_outside_the_targets_and_compare_again_opens_a_collapsed_one(opened):
    page = opened.get(f"/s/{NAME}/conversions").text
    assert page.count('data-compare="0"') == 1 and page.index('data-compare="0"') > page.index(
        "</details>"
    )  # after target 1's section, not in it
    assert 'data-compare="0"' not in _slot(page, 1).split("</details>")[0]
    js = (Path(__file__).parents[1] / "flywheel/app/static/app.js").read_text(encoding="utf-8")
    assert 'querySelector("details").open = true' in js and "button[data-again]" in js  # Compare again opens its target before the button


def test_a_row_where_set_by_changes_from_the_row_before_gets_a_heavy_rule(opened):
    opened.get(f"/s/{NAME}/conversions")  # opens the draft
    s, rows = opened.app.drafts[EXAMPLE].built.scenario, opened.app.drafts[EXAMPLE].built.cmp.plan.rows
    by = [None, None, ("limit", "ACA 400%"), ("limit", "ACA 400%"), ("limit", "IRMAA tier 0"), ("limit", "IRMAA tier 0"), None]
    rows = [replace(r, fill_by=b) for r, b in zip(rows, by)]
    got = [r["set_by_changed"] for r in views.conversion_rows(s, rows)]
    assert got == [
        False,
        False,
        True,
        False,
        True,
        False,
        True,
    ]  # blank to a target, target to target, and a target to blank; never the first row


def test_the_grid_marks_the_rows_where_set_by_changes(opened):
    edit(opened, "conversions", conv_mode="none", fill_kind="bracket", fill_bracket="22", fill_from="66", fill_to="67")
    html = opened.get(f"/s/{NAME}/conversions").text
    rows = re.findall(r"<tr id=\"conv-(\d{4})\"([^>]*)>.*?<td class=\"l setby([^\"]*)\">([^<]*)</td>", html, re.S)
    heavy = [y for y, attr, _, _ in rows if "data-setchg" in attr]
    assert len(heavy) == 2 and all(by == "22% bracket" or by == "" for _, _, _, by in rows)  # in at age 66, out after age 67
    assert "chg" not in html.replace("data-setchg", "")  # the rule alone marks it: no bold class


def test_source_and_target_balances_share_one_at_year_end_column_each_labelled(opened):
    html = opened.get(f"/s/{NAME}/conversions").text
    head = head_of(html)
    assert head.count("at year end") == 0 and head.count("At year end") == 1
    cell = re.search(r'<td class="bal">(.*?)</td>', html, re.S)[1]
    assert re.findall(r"<small>([^<]*)</small>", cell) == ["IRA 1", "Roth 1"]  # source above target
    assert len(re.findall(r'<td class="bal">', html)) == len(re.findall(r'<tr id="conv-', html))


def test_the_settings_sit_in_one_details_inside_the_form_and_open_on_a_settings_error(opened):
    html = opened.get(f"/s/{NAME}/conversions").text
    form_html = html.split('<form id="conv-form"')[1].split("</form>")[0]
    assert '<details class="convset" id="conv-set">' in form_html and "Edit conversion settings" in form_html
    assert (
        form_html.index('id="conv-set"')
        < form_html.index('id="show-wd"')
        < form_html.index('class="stepbox"')
        < form_html.index('id="conv-grid"')
    )
    assert 'id="f-conv_source"' in form_html.split('id="conv-grid"')[0] and "Roth 1" in re.search(r'id="conv-sum">([^<]*)<', form_html)[1]
    edit(opened, "conversions", conv_mode="schedule", conv_amount="abc")
    html = opened.get(f"/s/{NAME}/conversions").text
    assert '<details class="convset" id="conv-set" open>' in html
    edit(
        opened, "conversions", conv_mode="entered", conv_amount="1", conv_2027="abc"
    )  # a message on a grid cell leaves the settings as they were
    assert '<details class="convset" id="conv-set">' in opened.get(f"/s/{NAME}/conversions").text


def test_the_test_result_intro_words_a_from_age_of_0_as_no_lower_bound(opened):
    edit(opened, "conversions", conv_mode="none", fill_kind="bracket", fill_bracket="22", fill_from="0", fill_to="70")
    body = sweep(opened).text
    assert "Conversions covered up to age 70." in body and "ages 0" not in body and "age 0" not in body
    assert views.age_span("0", "") == "the whole plan" and views.age_span("65", "") == "age 65 to the end of the plan"
    assert 'id="sweep-ages">ages 65 to 70<' in opened.get(f"/s/{NAME}/conversions").text  # the blank-ages hint in the test's own note


def test_the_test_results_table_has_a_bar_column_for_the_measure_shown_with_the_best_row_flagged(opened):
    body = sweep(opened).text
    assert (
        re.search(r'<th scope="col" class="l">Chart</th>', body) and "<figure" not in body and 'class="ch-' not in body
    )  # no separate chart
    rows = re.findall(r"<tr[^>]*>.*?</tr>", body.split("<tbody>")[1], re.S)
    assert rows and all(r.count('class="mbar m-') == 4 for r in rows)  # a bar per measure in each row, CSS shows the one picked
    assert 'data-best="' in body and ">best<" in body
    assert any("bad" in r and 'class="mbar' in r for r in rows)  # worse-than-baseline figures stay marked


def test_sweep_bars_are_scaled_from_a_shared_zero(opened):
    body = sweep(opened).text
    cells = re.findall(
        r'<svg class="mbar m-net"[^>]*><rect class="(\w+)" x="([\d.]+)" y="0" width="([\d.]+)" height="14"/><path d="M([\d.]+) -2V16"', body
    )
    assert len({zero for *_, zero in cells}) == 1  # one zero rule for the measure
    assert all(float(x) + float(w) <= 300.1 for _, x, w, _ in cells) and max(float(w) for _, _, w, _ in cells) > 0


def test_an_upper_age_of_0_is_an_age_and_only_a_missing_one_runs_to_the_end(opened):
    body = sweep(opened, **{"from": "0", "to": "0"}).text
    assert "Conversions covered up to age 0." in body and "whole plan" not in body.split("Conversions covered")[1].split(".")[0]
    assert "ages 0" not in body
    edit(opened, "conversions", conv_mode="none", fill_kind="bracket", fill_bracket="22", fill_from="0", fill_to="0")
    assert 'id="sweep-ages">up to age 0<' in opened.get(f"/s/{NAME}/conversions").text


def test_a_figure_of_exactly_zero_keeps_an_outlinable_box_at_the_zero_rule(opened):
    body = sweep(opened).text
    row = next(r for r in re.findall(r"<tr[^>]*>.*?</tr>", body, re.S) if "No conversions" in r)
    assert row.count('class="nil"') == 4 and 'class="good"' not in row and 'class="worse"' not in row
    css = (Path(__file__).parents[1] / "flywheel/app/static/input.css").read_text(encoding="utf-8")
    assert ".mbar .nil" in css and "tr[data-best~=net] .mbar rect" in css


def test_the_settings_details_opens_from_scripts_and_the_wide_layout_needs_details_content():
    root = Path(__file__).parents[1] / "flywheel/app/static"
    js, css = (root / "app.js").read_text(encoding="utf-8"), (root / "input.css").read_text(encoding="utf-8")
    assert "details.convset:not([open])" in js  # a message arriving by an htmx swap opens it
    assert js.count("openSettings()") >= 2  # Compare again and Hide's focus return open the collapsed settings first
    wide = css.split("@container (min-width: 105rem)")[1].split("\n  }\n")[0]
    assert "@supports selector(::details-content)" in wide and wide.index("@supports") < wide.index("summary { display: none; }")
    assert ".convset { border: 1px solid var(--color-rule); background: var(--color-paper);" in css  # error text is 4.5:1 on paper in dark


def test_the_settings_summary_writes_the_first_amount_with_thousands_separators(opened):
    edit(opened, "conversions", conv_mode="schedule", conv_amount="40000", conv_change="0", conv_from="65", conv_to="74")
    assert "$40,000 · ages 65 to 74" in opened.get(f"/s/{NAME}/conversions").text
    assert "$40,000 · ages 65 to 74" in edit(opened, "conversions", conv_amount="40000").text  # and in the edit response
    assert (
        views.conv_sum({**opened.app.drafts[EXAMPLE].values, "conv_amount": "$1,250.4x"}, ("IRA 1", "Roth 1"), {}).count("$1,250.4x") == 1
    )  # half-typed: as typed


def test_the_settings_summary_has_the_disclosure_marker_and_the_hover_of_the_target_sections():
    css = (Path(__file__).parents[1] / "flywheel/app/static/input.css").read_text(encoding="utf-8")
    assert (
        '.convset > summary > span:first-child::before { content: "▶";' in css
        and '.convset[open] > summary > span:first-child::before { content: "▼"; }' in css
    )
    assert ".convset > summary:hover { background: var(--color-hover); }" in css


def test_the_test_from_age_placeholder_and_hint_show_the_first_age_not_0(opened):
    edit(opened, "conversions", conv_mode="none", fill_kind="bracket", fill_bracket="22", fill_from="0", fill_to="")
    page = opened.get(f"/s/{NAME}/conversions").text
    assert 'id="sw-from" name="from" placeholder="65"' in page and 'id="sweep-now" data-from="65"' in page
    assert 'id="sweep-ages">age 65 to the end of the plan<' in page
    assert 'hx-swap-oob="true" data-from' not in page and 'placeholder="0"' not in page
    r = edit(opened, "conversions", fill_from="0", fill_to="70")  # and after an edit, by the out-of-band swap
    assert 'id="sweep-now" data-from="65" data-to="70"' in r.text and ">ages 65 to 70<" in r.text


def test_a_mode_switch_returns_to_the_settings_so_a_narrow_window_keeps_them_open(opened):
    for mode in ("entered", "schedule", "none"):
        r = opened.post(f"/s/{NAME}/conversions/mode", data={"mode": mode}, follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"] == f"/s/{NAME}/conversions#conv-set"  # app.js opens the address's details
    js = (Path(__file__).parents[1] / "flywheel/app/static/app.js").read_text(encoding="utf-8")
    assert "openHash" in js and "openSettings(); })" in js  # the address opens #conv-set; ticking Show withdrawals keeps it open too


def test_the_side_by_side_layout_has_a_tier_for_each_width_of_table():
    css = (Path(__file__).parents[1] / "flywheel/app/static/input.css").read_text(encoding="utf-8")
    tiers = re.findall(r"@container \(min-width: (\d+)rem\) \{\n  (\.convwrap[^{]*) \{\n(.*?)\n  \}\n  \}", css, re.S)
    assert [(w, sel) for w, sel, _ in tiers] == [
        ("87", ".convwrap:not(:has(#show-wd:checked, #conv-grid input.amt:not(.wd)))"),  # withdrawals hidden, no amount inputs
        ("95", ".convwrap:not(:has(#conv-grid input.amt:not(.wd)))"),  # withdrawals showing, no amount inputs
        ("105", ".convwrap"),  # amount inputs, with or without withdrawals
    ]
    for _, _, body in tiers:
        assert "26rem minmax(0, 1fr)" in body and "@supports selector(::details-content)" in body


def test_the_bracket_bar_and_its_header_labels_fill_the_column_together():
    css = (Path(__file__).parents[1] / "flywheel/app/static/input.css").read_text(encoding="utf-8")
    for sel in (".bar {", ".ticklab {"):
        rule = css.split(sel)[1].split("}")[0]
        assert "width: 100%" in rule and "min-width: 12rem" in rule and "max-width" not in rule


def test_step_1_is_headed_minimum_to_convert_each_year_with_its_modes_in_order_amounts_last(opened):
    page = opened.get(f"/s/{NAME}/conversions").text
    group = page.split('role="group" aria-label="1. Minimum to convert each year"')[1].split("</div>")[0]
    assert re.findall(r">([^<]+)</button>", group) == ["None", "Calculated schedule", "Amounts you enter"]  # the widening one last
    assert "First, convert this much" not in page and "Then convert more" not in page


def test_past_32_sits_beside_the_bar_in_the_room_the_bar_leaves_it():
    css = (Path(__file__).parents[1] / "flywheel/app/static/input.css").read_text(encoding="utf-8")
    assert (
        "table.convs:has(.over) .bar { display: inline-block; }" in css
        and "white-space: nowrap; }" in css.split(".over {")[1].split("}")[0] + "}"
    )
    assert "table.convs:has(.over) :is(.bar, .ticklab) { width: calc(100% - 5.5rem); }" in css


def test_the_bar_header_key_is_one_group_on_its_own_line_under_the_title(opened):
    page = opened.get(f"/s/{NAME}/conversions").text
    key = re.search(r'<span class="barkey">(.*?)<svg class="ticklab"', page, re.S)[1]
    assert key.strip().startswith("Ordinary taxable income in the brackets") and key.index("Ordinary") < key.index('class="keys"')
    assert re.findall(r"</i>([^<]+)</span>", key.split('class="keys"')[1]) == [
        "Other",
        "Conversion",
    ]  # one group: ACA joins it only with marks
    css = (Path(__file__).parents[1] / "flywheel/app/static/input.css").read_text(encoding="utf-8")
    assert ".barkey { display: block;" in css and ".barkey .keys > span { white-space: nowrap; }" in css


def test_the_settings_column_does_not_widen_for_a_collapsed_targets_one_line_summary():
    css = (Path(__file__).parents[1] / "flywheel/app/static/input.css").read_text(encoding="utf-8")
    assert (
        ".copts { display: grid; grid-template-columns: minmax(0, 1fr);" in css
    )  # the track may be narrower than the summary, which ellipsises


def test_the_accounts_row_uses_the_step_fields_label_and_control_columns():
    css = (Path(__file__).parents[1] / "flywheel/app/static/input.css").read_text(encoding="utf-8")
    assert (
        ".stepbox .fld { grid-template-columns: minmax(0, 1fr) 13rem; }" in css
        and ".convrow .fld { grid-template-columns: minmax(0, 1fr) 13rem; }" in css
    )
    assert ".convrow .err" not in css  # a message flows under its field, as the step fields' do


def test_a_conversion_roths_fields_and_their_messages_sit_in_the_accounts_row(opened):
    edit(opened, "conversions", conv_target="conv", conv_balance="abc", conv_return="4")
    page = opened.get(f"/s/{NAME}/conversions").text
    row = page.split('<div class="convrow">')[1].split('<p class="viewopt">')[0]
    assert all(f'id="f-{k}"' in row for k in ("conv_source", "conv_target", "conv_balance", "conv_return"))
    assert '<div id="err-conv_balance" class="err"><span class="sr-only">Problem: </span>' in row
    assert '<details class="convset" id="conv-set" open>' in page  # and the message opens the settings


def test_the_comparison_sits_above_the_year_table_in_the_tables_column_inside_the_form(opened):
    page = opened.get(f"/s/{NAME}/conversions").text
    form_html = page.split('<form id="conv-form"')[1].split("</form>")[0]
    assert (
        form_html.index('id="conv-set"')
        < form_html.index('<section id="cmp"')
        < form_html.index('id="conv-grid"')
        < form_html.index('id="sweep-box"')
    )
    main = form_html.split('<div class="convmain">')[1]
    assert (
        main.index('id="cmp"') < main.index('id="conv-grid"') and 'form="cmp-act"' not in main.split('id="conv-grid"')[0]
    )  # empty until a comparison loads


def test_a_comparison_is_brought_into_view_and_a_same_page_link_opens_its_target_details():
    js = (Path(__file__).parents[1] / "flywheel/app/static/app.js").read_text(encoding="utf-8")
    assert 'matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth"' in js
    assert js.count("reveal()") >= 3  # while it loads, when it arrives, and when it fails
    assert (
        "const openHash = (id = location.hash.slice(1))" in js and "a[href^='#']" in js
    )  # a click on a link to the current address opens it too
    css = (Path(__file__).parents[1] / "flywheel/app/static/input.css").read_text(encoding="utf-8")
    assert ".convmain > .cmp { scroll-margin-top:" in css


def test_the_tab_names_the_other_targets_not_used_in_the_years_a_target_is_already_exceeded(opened):
    edit(opened, "conversions", conv_mode="none", fill="1", fill_kind="agi", fill_agi="1000", fill_change="0", fill_from="0", fill_to="")
    edit(opened, "conversions", fill2_kind="bracket", fill2_bracket="22", fill2_from="0", fill2_to="")
    html = opened.get(f"/s/{NAME}/conversions").text
    line = re.search(r"2027-2\d{3}: AGI already above target 1 \(AGI \$1,000\)[^<]*", html)[0]
    assert "before any conversion, so nothing extra is converted (" in line and line.endswith("; target 2 is not used in those years")
    edit(opened, "conversions", fill2_kind="none")  # one target: the wording is as it was
    assert "not used" not in opened.get(f"/s/{NAME}/conversions").text


def test_step_2_reserves_no_gutter_for_the_remove_buttons():
    """The × sits on each target's header line inside the column, so step 2's fields share step 1's control edge."""
    css = (Path(__file__).parents[1] / "flywheel/app/static/input.css").read_text(encoding="utf-8")
    assert ".stepbox:has(.fslot) { padding-right" not in css
    assert ".fslot > .rm { position: absolute; right: 0;" in css
    assert "padding-right: 2.5rem; }" in css.split(".fslot > details.sect > summary {", 1)[1].split("\n", 1)[0]
