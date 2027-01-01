"""`flywheel run`: the headless JSON output agents read (skills/flywheel/SKILL.md)."""

import json

from flywheel.app.cli import main
from flywheel.engine import compare
from flywheel.engine.serialize import loads, to_data


def _run(capsys, *args):
    assert main(["run", *args]) == 0
    return capsys.readouterr().out


def test_run_matches_engine(tmp_path, capsys):
    path = tmp_path / "ex.json"
    path.write_text(_run(capsys, "--example"), encoding="utf-8")
    scenario, settings = loads(path.read_text(encoding="utf-8"))

    doc = json.loads(_run(capsys, str(path)))
    assert (doc["format"], doc["schema"]) == ("flywheel-results", 1) and doc["scenario"] == to_data(scenario)
    rows = doc["results"]["rows"]
    assert rows[0]["year"] == scenario.start_year

    got = json.loads(_run(capsys, str(path), "--compare"))["results"]
    want = to_data(compare(scenario, settings=settings))
    assert got["diff"] == want["diff"] and got["heirs_benefit"] == want["heirs_benefit"]

    sw = json.loads(_run(capsys, str(path), "--sweep"))["results"]
    assert sw["rows"][0]["target"] == [None, "0"]  # first row: no conversions at all
