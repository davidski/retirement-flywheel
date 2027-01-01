"""Scenario files (SPEC 11): one JSON file per named scenario in a user folder. All file I/O lives here."""

import os
import re
import sys
from pathlib import Path

from flywheel.engine.compare import Settings
from flywheel.engine.core import Scenario
from flywheel.engine.serialize import dumps, loads

# No path separators, no leading dot, and no Windows device name (CON, NUL, COM1...) before the first dot.
NAME = re.compile(r"(?!(?i:con|prn|aux|nul|com[0-9]|lpt[0-9])(?:\.|$))[A-Za-z0-9][A-Za-z0-9 ._-]{0,63}")
MAX_BYTES = 1 << 20


def slug(name: str) -> str:
    """The name as it appears in URLs: lowercase snake_case ("Example couple" -> "example_couple")."""
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def default_dir() -> Path:
    """$FLYWHEEL_SCENARIOS; else %LOCALAPPDATA%\\flywheel\\scenarios on Windows; else $XDG_DATA_HOME/flywheel/scenarios (XDG default ~/.local/share)."""
    if env := os.environ.get("FLYWHEEL_SCENARIOS"):
        return Path(env)
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "flywheel" / "scenarios"
    xdg = os.environ.get("XDG_DATA_HOME", "")
    base = Path(xdg) if os.path.isabs(xdg) else Path.home() / ".local" / "share"  # XDG: a relative value is ignored
    return base / "flywheel" / "scenarios"


def _path(name: str, folder) -> Path:
    """The scenario's file inside `folder`. A symlink, or anything resolving outside the folder, is refused."""
    if not NAME.fullmatch(name):
        raise ValueError(
            f"invalid scenario name: {name!r} (1-64 letters, digits, space, . _ -; not a Windows device name such as CON or NUL)"
        )
    base = Path(folder or default_dir()).resolve()
    path = base / f"{name}.json"
    if path.is_symlink() or path.resolve().parent != base:
        raise ValueError(f"{path.name} is not a plain file in the scenario folder")
    return path


def save(name: str, scenario: Scenario, settings: Settings | None = None, folder=None) -> Path:
    """Write (or replace) the named scenario; the file is never left half-written."""
    from flywheel.app.web import app_version  # lazy: web imports store

    text = dumps(scenario, settings, app_version())  # refuses what loads would refuse, before the file is touched
    if len(text.encode("utf-8")) > MAX_BYTES:  # load() would refuse it
        raise ValueError(f"cannot save: scenario is larger than {MAX_BYTES} bytes")
    path = _path(name, folder)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    if tmp.is_symlink():
        raise ValueError(f"{tmp.name} is not a plain file in the scenario folder")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)
    return path


def load(name: str, folder=None, report: list | None = None) -> tuple[Scenario, Settings]:
    path = _path(name, folder)
    if path.stat().st_size > MAX_BYTES:
        raise ValueError(f"{path.name} is too large to be a scenario")
    return loads(path.read_text(encoding="utf-8"), report)


def names(folder=None) -> list[str]:
    d = Path(folder or default_dir())
    return (
        sorted((p.stem for p in d.glob("*.json") if NAME.fullmatch(p.stem) and not p.is_symlink()), key=str.casefold) if d.is_dir() else []
    )
