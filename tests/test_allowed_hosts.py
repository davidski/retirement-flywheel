from starlette.testclient import TestClient

from flywheel.app.web import create_app


def test_foreign_host_refused_unless_allowed(tmp_path, monkeypatch):
    url = "http://flywheel.example.com"
    assert TestClient(create_app(tmp_path / "a"), base_url=url).get("/").status_code == 400
    monkeypatch.setenv("FLYWHEEL_ALLOWED_HOSTS", "flywheel.example.com")
    assert TestClient(create_app(tmp_path / "b"), base_url=url).get("/").status_code == 200
