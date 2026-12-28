import threading
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen

from app.demo import CHECKS, DEFAULTS, compute, serve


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
