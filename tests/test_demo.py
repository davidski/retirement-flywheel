import dataclasses
import re
import threading
from decimal import Decimal as D
from html import unescape
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen

from app import store
from app.demo import CHECKS, DEFAULTS, chart, compute, fmt, form_of, serve
from engine import Settings
from engine.compare import compare


def post(port, checks=None, **over):
    on = {k for k, (_, d) in CHECKS.items() if d} if checks is None else set(checks)
    data = urlencode({**DEFAULTS, **over, **{k: "on" for k in on}}).encode()
    try:
        with urlopen(f"http://127.0.0.1:{port}/", data) as r:
            return r.status, r.read().decode()
    except HTTPError as e:
        return e.code, e.read().decode()


def test_demo_smoke():
    srv = serve(0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        port = srv.server_port
        with urlopen(f"http://127.0.0.1:{port}/") as r:
            assert r.status == 200 and 'name="years"' in (page := r.read().decode()) and "<table" not in page
        status, body = post(port)  # defaults: 30 years
        assert status == 200 and body.count("<tr><td>") == 30 and "<svg" in body and "Warnings" in body
        status, body = post(port, years="7", people="1", p1_death="")
        assert status == 200 and body.count("<tr><td>") == 7
        status, body = post(port, p1_birth="<b>x")  # bad input: message on the form, escaped, no traceback
        assert status == 400 and "<b>x" not in body and "&lt;b&gt;x" in body and "Traceback" not in body
        for bad in (dict(years="41"), dict(p1_ss_age="60"), dict(p1_birth="2040"), dict(round_to="nan"), dict(inflation="1e999")):
            status, body = post(port, **bad)
            assert status == 400 and 'class="err"' in body and "Traceback" not in body, bad
    finally:
        srv.shutdown()


def test_demo_models_medicare_by_default_and_checkbox_turns_it_off():
    on = {k: d for k, (_, d) in CHECKS.items()}
    assert all(r.medicare for r in compute(DEFAULTS, on)[1].rows)
    assert not any(r.medicare for r in compute(DEFAULTS, {**on, "medicare": False})[1].rows)


def running(monkeypatch, tmp_path):
    monkeypatch.setenv("RPMNG_SCENARIOS", str(tmp_path / "scenarios"))  # never the user's real folder
    srv = serve(0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def form_values(body):
    return {k: unescape(v) for k, v in re.findall(r'<input type="text" name="(\w+)" value="([^"]*)"', body)}


def test_summary_table_and_dashed_baseline(monkeypatch, tmp_path):
    srv = running(monkeypatch, tmp_path)
    try:
        status, body = post(srv.server_port)
        assert status == 200
        s, p, cmp = compute(DEFAULTS, {k: d for k, (_, d) in CHECKS.items()})
        assert cmp.plan is p and cmp.baseline.rows[0].conversion == 0 and p.rows[0].conversion > 0
        table = body[body.index('<table class="cmp">') : body.index("</table>", body.index('<table class="cmp">'))]
        assert "Plan</th><th>Baseline</th><th>Plan &minus; baseline</th>" in table
        for label in (
            "Ending portfolio<",
            "Ending portfolio, present value",
            "Federal + state taxes",
            "After-tax income",
            "RMDs from owners",
            "Heirs' tax, year after",
        ):
            assert label in table, label
        sm = cmp.plan_summary, cmp.baseline_summary, cmp.diff
        for x, key in ((0, "ending"), (1, "ending_pv"), (2, "taxes"), (3, "after_tax_income"), (4, "rmds")):
            row = re.findall(r"<td>([^<]*)</td>", table.split("<tr>")[2 + x])
            assert row == [fmt(getattr(m, key)) for m in sm], key
        assert f"<b>{fmt(cmp.heirs_benefit)}</b>" in body and cmp.heirs_benefit == cmp.baseline_heirs.total - cmp.plan_heirs.total
        # the chart: the plan's total plus a dashed baseline total
        assert body.count("stroke-dasharray") == 1 and "Baseline total" in body
        assert body.count("<polyline") == 1 + 1 + len(p.rows[0].end)
        assert body.count("<svg") == 1 and "<script" not in body
    finally:
        srv.shutdown()


def test_chart_without_a_baseline_has_no_dashed_line():
    s, p, cmp = compute(DEFAULTS, {k: d for k, (_, d) in CHECKS.items()})
    assert "stroke-dasharray" not in chart(p.rows) and "stroke-dasharray" in chart(p.rows, cmp.baseline.rows)


def test_comparison_settings_inputs(monkeypatch, tmp_path):
    srv = running(monkeypatch, tmp_path)
    try:
        port = srv.server_port
        with urlopen(f"http://127.0.0.1:{port}/") as r:
            v = form_values(r.read().decode())
        assert (
            (v["discount_rate"], v["heirs_rate"])
            == ("3", "20")
            == (str(Settings().discount_rate * 100).rstrip("0").rstrip("."), str(Settings().heirs_rate * 100).rstrip("0").rstrip("."))
        )
        base = post(port)[1]
        other = post(port, discount_rate="5", heirs_rate="30")[1]
        s, p, cmp = compute({**DEFAULTS, "discount_rate": "5", "heirs_rate": "30"}, {k: d for k, (_, d) in CHECKS.items()})
        assert cmp.plan_summary.ending_pv != compare(s, settings=Settings()).plan_summary.ending_pv
        assert f"<b>{fmt(cmp.heirs_benefit)}</b>" in other and other != base
        for bad in (
            dict(heirs_rate="101"),
            dict(heirs_rate="-1"),
            dict(discount_rate="abc"),
            dict(discount_rate="nan"),
            dict(heirs_rate="<b>"),
        ):
            status, body = post(port, **bad)
            assert status == 400 and 'class="err"' in body and "<b>" not in body, bad  # no result, no raw input
    finally:
        srv.shutdown()


def test_parity_shows_no_baseline_ending_pv(monkeypatch, tmp_path):
    srv = running(monkeypatch, tmp_path)
    try:
        status, body = post(srv.server_port, checks={"parity"})
        assert status == 200 and "n/a" in body
    finally:
        srv.shutdown()


def test_save_then_load_round_trips_the_form(monkeypatch, tmp_path):
    srv = running(monkeypatch, tmp_path)
    try:
        port = srv.server_port
        over = dict(
            living_expenses="95000", taxable_return="3.5", heirs_rate="25", discount_rate="2.5", conv_to="", p2_death="", years="12"
        )
        status, body = post(port, action="save", scenario_name="My plan 1", **over)
        assert status == 200 and "Saved My plan 1" in body
        assert store.names() == ["My plan 1"] and (tmp_path / "scenarios" / "My plan 1.json").exists()
        with urlopen(f"http://127.0.0.1:{port}/") as r:
            assert "<option>My plan 1</option>" in r.read().decode()

        # a different form, then Load: every field comes back as saved, and the results are the saved plan's
        status, body = post(port, checks=set(), action="load", load="My plan 1", living_expenses="1", years="3")
        assert status == 200 and "Loaded My plan 1" in body
        got = form_values(body)
        assert {k: got[k] for k in DEFAULTS} == {**DEFAULTS, **over}
        assert got["scenario_name"] == "My plan 1"
        on = {k for k, (_, d) in CHECKS.items() if d}
        assert all(f'name="{k}" checked' in body for k in on) and 'name="parity" checked' not in body
        assert body.count("<tr><td>") == 12
        assert post(port, action="run", **over)[1].split("<h2>Projection")[1] == body.split("<h2>Projection")[1]
    finally:
        srv.shutdown()


def test_save_and_load_errors(monkeypatch, tmp_path):
    srv = running(monkeypatch, tmp_path)
    try:
        port = srv.server_port
        for name in ("", "../x", "a/b", ".hidden", "<b>x", "x" * 65):
            status, body = post(port, action="save", scenario_name=name)
            assert status == 400 and 'class="err"' in body and "<b>x" not in body, name
        assert store.names() == []
        status, body = post(port, action="save", scenario_name="ok", years="41")  # an invalid form is never saved
        assert status == 400 and store.names() == []
        for load in ("missing", "../x", "<i>x", ""):
            status, body = post(port, action="load", load=load)
            assert status == 400 and 'class="err"' in body and "<i>x" not in body, load
        assert post(port, action="bogus")[0] == 400
        # a scenario the form cannot express is refused, not shown wrongly
        s, _, _ = compute(DEFAULTS, {k: d for k, (_, d) in CHECKS.items()})
        store.save("odd", dataclasses.replace(s, itemized=D(5000)))
        status, body = post(port, action="load", load="odd")
        assert status == 400 and "not made by the demo form" in body
    finally:
        srv.shutdown()


def test_form_of_inverts_build_for_one_person():
    v = {**DEFAULTS, "people": "1", "p1_death": "", "state_rate": "0", "pension": "0", "conv_amount": "0", "p1_ss": "0"}
    c = {k: d for k, (_, d) in CHECKS.items()}
    s, _, _ = compute(v, c)
    got, gc = form_of(s, Settings())
    assert gc == c and {k: got[k] for k in v if not k.startswith("p2_")} == {k: v[k] for k in v if not k.startswith("p2_")}
