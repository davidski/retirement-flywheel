"""HTTP routes (SPEC 11.1) through Starlette's TestClient, on a temp scenario folder."""

import re
from decimal import Decimal as D
from html import unescape

import pytest
from starlette.testclient import TestClient

from app import form, store, views
from app.web import EXAMPLE, create_app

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
    c.post("/dismiss")
    assert "Before you start" not in c.get("/").text


@pytest.mark.parametrize("tab", ["setup", "conversions", "detail", "results", "compare"])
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
    assert "Social Security</dt><dd>Alternate" in opened.get(f"/s/{NAME}/results").text
    cmp = opened.app.drafts[EXAMPLE].built.cmp
    assert (
        cmp.baseline.rows[10].household.ss != cmp.plan.rows[10].household.ss
        or cmp.plan.rows[-1].household.ss != cmp.baseline.rows[-1].household.ss
    )
    edit(opened, ss_case="none")
    assert sum(sum(r.household.ss) for r in opened.app.drafts[EXAMPLE].built.cmp.plan.rows) == 0
    assert base != opened.get(f"/s/{NAME}/results").text


def test_dollars_toggle_is_remembered_per_scenario(opened):
    page = lambda n: unescape(opened.get(f"/s/{store.slug(n)}/results").text)
    assert "Show nominal dollars" in page(NAME)
    opened.post(f"/s/{NAME}/dollars", data={"mode": "nominal"})
    assert "Show today's dollars" in page(NAME) and "nominal dollars" in page(NAME)
    opened.post("/new", data={"name": "Other"})
    assert "Show nominal dollars" in page("Other")


def test_detail_year_and_csv(opened):
    assert "2031" in opened.get(f"/s/{NAME}/detail?y=2031").text
    assert opened.get(f"/s/{NAME}/detail?y=junk").status_code == 200
    r = opened.get(f"/s/{NAME}/year_table.csv")
    assert r.headers["content-type"].startswith("text/csv") and r.text.splitlines()[0].startswith("Year,")
    assert len(r.text.splitlines()) == 31


def test_compare_with_another_scenario(opened):
    opened.post("/new", data={"name": "Second", "from": EXAMPLE})
    ok = opened.get(f"/s/{NAME}/compare?other=Second")
    assert ok.status_code == 200 and "Second" in ok.text
    opened.post("/s/second/edit", data={"_tab": "setup", "years": "20"})
    opened.post("/s/second/save")
    bad = opened.get(f"/s/{NAME}/compare?other=Second")
    assert "same number of years" in bad.text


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
    (opened.app.folder / "Odd.json").write_text("{}")
    assert opened.get("/s/odd/setup").status_code == 422
    # a valid file the form cannot show (an event) is refused, never half shown
    from dataclasses import replace

    from engine import Event

    s, st = store.load(EXAMPLE, folder=opened.app.folder)
    store.save("Events", replace(s, events=(Event(70, 0, D(5000)),)), st, folder=opened.app.folder)
    r = opened.get("/s/events/setup")
    assert r.status_code == 422 and "cannot be opened here" in r.text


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
    assert loaded == {"https://fonts.bunny.net"}  # the only outside request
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
        return re.search(r"<dt>Roth conversions</dt><dd>([^<]*)", opened.get(f"/s/{NAME}/setup").text).group(1)

    assert shown() == "By year"
    for mode, label in (("none", "Off"), ("schedule", "Calculated")):
        opened.post(f"/s/{NAME}/conversions/mode", data={"mode": mode})
        assert shown() == label


def test_exclude_taxes_zeroes_every_income_tax_and_shows_in_the_strip(opened):
    from engine.core import project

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
    assert "<summary><span>Accounts, returns and allocation</span></summary>" in html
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
    assert 'id="rest-mx_tx"' in html and 'placeholder="none"' in html  # money market remainder; a blank change age shows "none"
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

    css = Path("app/static/app.css").read_text()
    utilities = set(re.findall(r"\.([a-z][a-z0-9-]*)\{", css[css.index("@layer utilities") :]))
    used = set()
    for f in Path("app/templates").glob("*.html"):
        for cl in re.findall(r'class="([^"{]*)', f.read_text()):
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


# ---- sweep (SPEC 9.5) ---------------------------------------------------------------------------------------------


def sweep(c, **kw):
    return c.post(f"/s/{NAME}/sweep", data=kw)


def test_sweep_tab_waits_for_the_button(opened):
    r = opened.get(f"/s/{NAME}/sweep")
    assert r.status_code == 200 and "Run sweep" in r.text and "<svg" not in r.text.split('id="sweep-result"')[1]


def test_sweep_runs_on_post_with_a_chart_per_measure_and_a_row_per_target(opened):
    r = sweep(opened)
    body = r.text.split('id="sweep-result"')[1]
    # the example has Medicare inputs but no ACA block: six measures (no "years without the ACA credit")
    assert r.status_code == 200 and body.count('<div class="mchart') == 6 and "Years without the ACA credit" not in body
    assert body.count(">Use this<") == 7 and "current plan" in body and ">best<" in body
    assert not opened.app.drafts[EXAMPLE].dirty  # a sweep leaves the draft alone
    assert body.count("<tr") == 1 + 1 + 7  # header, the plan as it stands (entered amounts), 7 targets
    assert body.count("Medicare tier") == 0 and "Medicare tier" in sweep(opened, irmaa="1").text


def test_sweep_ages_are_checked(opened):
    assert "From age: enter a whole number" in sweep(opened, **{"from": "x"}).text
    assert "To age is before From age" in sweep(opened, **{"from": "70", "to": "65"}).text


def test_use_this_sets_the_fill_fields_with_no_set_amounts_and_none_turns_the_fill_off(opened):
    r = opened.post(f"/s/{NAME}/sweep/use", data={"target": "bracket:0.22", "from": "65", "to": "74"}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].endswith("/conversions")
    d = opened.app.drafts[EXAMPLE]
    got = {k: d.values[k] for k in ("conv_mode", "fill", "fill_kind", "fill_bracket", "fill_from", "fill_to")}
    assert got == dict(conv_mode="none", fill="1", fill_kind="bracket", fill_bracket="22", fill_from="65", fill_to="74")
    c = d.built.scenario.conversions
    assert c.fill.value == D("0.22") and not c.entered and c.schedule is None  # nothing acts as a floor
    assert "Nothing else sets the amounts, so the fill alone does." in opened.get(f"/s/{NAME}/conversions").text
    marked = sweep(opened, **{"from": "65", "to": "74"}).text  # the plan is now the 22% fill over these ages: that row is marked
    assert marked.count("current plan") == 1 and "The plan as it stands" not in marked
    opened.post(f"/s/{NAME}/sweep/use", data={"target": "irmaa:2", "from": "66", "to": ""})
    assert (d.values["fill_kind"], d.values["fill_irmaa"], d.values["fill_to"]) == ("irmaa", "2", "") and d.built.cmp
    opened.post(f"/s/{NAME}/sweep/use", data={"target": "none"})
    assert d.values["fill"] == "0" and d.built.scenario.conversions is None
    assert opened.post(f"/s/{NAME}/sweep/use", data={"target": "bracket:0.99"}).status_code == 404


def test_sweep_table_has_a_fill_warnings_column(opened):
    body = sweep(opened).text.split('id="sweep-result"')[1]
    assert "Fill warnings" in body
    rows = re.findall(r"<tr[^>]*>(.*?)</tr>", body, re.S)
    assert all('<td class="n">' in r for r in rows[1:])
