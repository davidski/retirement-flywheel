import threading
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen

from app.demo import DEFAULTS, serve


def post(port, **over):
    data = urlencode({**DEFAULTS, **over}).encode()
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
        status, body = post(port)
        assert status == 200 and "3410.66" in body
        status, body = post(port, qualified_share="1.5")
        assert status == 400 and "Traceback" not in body
        status, body = post(port, ira_balance="<b>x")
        assert status == 400 and "<b>x" not in body
    finally:
        srv.shutdown()


def test_demo_under_65_int_fields():
    srv = serve(0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        status, body = post(srv.server_port, birth_year="1990")
        assert status == 200 and "16600.00" in body
    finally:
        srv.shutdown()


def test_demo_models_medicare_by_default():
    from app.demo import compute

    rows = dict(compute(DEFAULTS, False))
    assert "medicare.irmaa" in rows and "medicare.magi" in rows
