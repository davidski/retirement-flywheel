"""Scenario <-> JSON (SPEC 11), driven by the dataclass annotations. Pure: no file I/O (see flywheel/app/store.py).

Decimals are strings, so they round-trip exactly; a JSON number where a Decimal is expected is rejected.
Loading is the trust boundary: strict types, unknown keys, bounded numbers, then the dataclasses' own validation.
"""

import json
import types
import typing
from dataclasses import fields, is_dataclass
from decimal import Decimal, InvalidOperation

from .compare import Settings
from .conversions import Qcd
from .core import Account, Scenario
from .events import Event
from .income import moved_claim

# VERSION changes only when a file's layout changes in a way the previous loader can't read. Until app v1.0
# such changes stay at version 1 with an in-place fix in `_upgrade_v1`; after it, bump VERSION and add a step to
# UPGRADES. tests/scenario_v1.json is a frozen version-1 file: it must keep loading.
FORMAT, VERSION = "flywheel-scenario", 1
RESULTS_FORMAT, RESULTS_SCHEMA = "flywheel-results", 1
OLD_NAMES = {"P1 IRA": "IRA 1", "P1 Roth": "Roth 1", "P2 IRA": "IRA 2", "P2 Roth": "Roth 2"}
MAX_DIGITS = 64  # longest decimal string `loads` accepts


def results_doc(results, scenario, settings, app_version: str) -> dict:
    """A run's results (projection, comparison or sweep) in the versioned envelope the CLI and web download share."""
    from .tax import DATA_YEARS

    return {
        "format": RESULTS_FORMAT,
        "schema": RESULTS_SCHEMA,
        "app_version": app_version,
        "tax_data_years": DATA_YEARS,
        "dollars": "nominal",
        "scenario": to_data(scenario),
        "settings": to_data(settings),
        "results": to_data(results),
    }


def to_data(v):
    """JSON-ready form of a scenario, settings or any dataclass tree of them."""
    if isinstance(v, Decimal):
        if not v.is_finite():
            raise ValueError(f"not a finite number: {v}")
        return str(v)
    if is_dataclass(v):
        # An included account, QCD stream or event omits `include`, so files from before the switch stay byte-identical.
        return {
            f.name: to_data(getattr(v, f.name))
            for f in fields(v)
            if not (f.name == "include" and isinstance(v, (Account, Qcd, Event)) and v.include)
        }
    if isinstance(v, (tuple, list)):
        return [to_data(x) for x in v]
    if isinstance(v, dict):
        return {k: to_data(x) for k, x in v.items()}
    return v


def _bad(path, want, v):
    return ValueError(f"{path}: expected {want}, got {type(v).__name__}")


def from_data(t, v, path="$"):
    """Build a `t` from JSON data, or raise ValueError naming the path."""
    o, args = typing.get_origin(t), typing.get_args(t)
    if o in (typing.Union, types.UnionType):
        if v is None and type(None) in args:
            return None
        (arm,) = (a for a in args if a is not type(None))
        return from_data(arm, v, path)
    if o is tuple:
        if not isinstance(v, list):
            raise _bad(path, "a list", v)
        if args[-1:] == (Ellipsis,):
            arms = [args[0]] * len(v)
        elif len(v) == len(args):
            arms = args
        else:
            raise ValueError(f"{path}: expected {len(args)} items, got {len(v)}")
        return tuple(from_data(a, x, f"{path}[{i}]") for i, (a, x) in enumerate(zip(arms, v)))
    if o is dict:
        if not isinstance(v, dict):
            raise _bad(path, "an object", v)
        return {k: from_data(args[1], x, f"{path}.{k}") for k, x in v.items()}
    if t is Decimal:
        if not isinstance(v, str):
            raise _bad(path, "a decimal string", v)
        if len(v) > MAX_DIGITS:
            raise ValueError(f"{path}: decimal longer than {MAX_DIGITS} characters ({len(v)})")
        try:
            d = Decimal(v)
        except InvalidOperation:
            raise ValueError(f"{path}: not a decimal: {v!r}") from None
        if not d.is_finite() or (d and not -40 <= d.adjusted() <= 15):
            raise ValueError(f"{path}: decimal out of range: {v!r}")
        return d
    if t is bool or t is str:
        if not isinstance(v, t):
            raise _bad(path, t.__name__, v)
        return v
    if t is int:
        if not isinstance(v, int) or isinstance(v, bool):
            raise _bad(path, "an integer", v)
        return v
    if is_dataclass(t):
        if not isinstance(v, dict):
            raise _bad(path, "an object", v)
        hints = typing.get_type_hints(t)
        if extra := v.keys() - hints.keys():
            raise ValueError(f"{path}: unknown fields {sorted(extra)}")
        kw = {f.name: from_data(hints[f.name], v[f.name], f"{path}.{f.name}") for f in fields(t) if f.name in v}
        try:
            return t(**kw)
        except (ArithmeticError, TypeError, KeyError, IndexError, AttributeError) as e:
            raise ValueError(f"{path}: invalid {t.__name__}: {e}") from e  # TypeError: a missing required field
    raise TypeError(f"{path}: no JSON form for {t}")


def dumps(scenario: Scenario, settings: Settings | None = None, app_version: str | None = None) -> str:
    """The file text. Refuses (ValueError) anything `loads` would not read back identically, such as a
    Decimal made from a float (68 digits) or 1E+16, so a good file is never replaced by a dead one.
    `app_version` is recorded for people and for the newer-file message; loading ignores it."""
    settings = settings or Settings()
    head = {"format": FORMAT, "version": VERSION} | ({"app_version": app_version} if app_version else {})
    text = json.dumps(head | {"scenario": to_data(scenario), "settings": to_data(settings)}, indent=2) + "\n"
    try:
        back = loads(text)
    except ValueError as e:
        raise ValueError(f"cannot save: {e}") from None
    if back != (scenario, settings):
        raise ValueError("cannot save: the scenario does not read back identically")
    return text


def _no_dups(pairs):
    d = dict(pairs)
    if len(d) != len(pairs):
        raise ValueError("duplicate keys")
    return d


def _no_constants(name):
    raise ValueError(f"not allowed: {name}")


def _renamed(x):
    """Every string and object key equal to an old account name, renamed (names are referenced across the scenario)."""
    if isinstance(x, str):
        return OLD_NAMES.get(x, x)
    if isinstance(x, list):
        return [_renamed(y) for y in x]
    if isinstance(x, dict):
        return {OLD_NAMES.get(k, k): _renamed(y) for k, y in x.items()}
    return x


def _migrate_ss_baseline(sc: dict) -> None:
    """Files from before the baseline claiming override was dropped (SPEC 9.1): `ss_baseline` becomes the primary
    set and the old plan benefits the alternate set, which the plan then uses. Refuses rather than lose data."""
    base = sc.pop("ss_baseline")
    if base is None or base == sc.get("ss", []):
        return
    if sc.get("ss_case", "primary") != "primary" or sc.get("ss_alt") or sc.get("ss_alt_cut") is not None:
        raise ValueError(
            "scenario.ss_baseline: no longer supported, and this file already uses the alternate Social Security set; "
            "move the baseline claiming ages into the primary set and the plan's into the alternate set by hand"
        )
    sc["ss_alt"], sc["ss_alt_cut"], sc["ss"], sc["ss_case"] = sc.get("ss", []), sc.get("ss_cut"), base, "alternate"


def _upgrade_first_months(sc: dict, report: list) -> None:
    """Files from before the claiming age took months (SPEC 9): each benefit had first-year months m. The birth month
    becomes 13 - m from the primary set (the alternate set when only it holds the person's benefit), and an alternate
    benefit whose m differs moves its claiming age to keep its first benefit month, within 62y 0m to 70y 0m."""
    sets = [[b for b in sc.get(k) or () if isinstance(b, dict) and type(b.get("owner")) is int] for k in ("ss", "ss_alt")]
    if not any("first_months" in b for bs in sets for b in bs):
        return
    m = {}  # owner -> first-year months, primary set first
    for bs in sets:
        for b in bs:
            if type(b.get("first_months", 12)) is not int or not 1 <= b.get("first_months", 12) <= 12:
                raise ValueError("scenario.ss: first_months must be a whole number, 1 to 12")
            m.setdefault(b.get("owner"), b.get("first_months", 12))
    people = sc.get("people")
    for o, months in m.items():
        if isinstance(people, list) and 0 <= o < len(people) and isinstance(people[o], dict):
            people[o].setdefault("birth_month", 13 - months)
    primary = {b.get("owner"): b.get("first_months", 12) for b in sets[0]}
    for b in sets[1]:
        if (
            b.get("owner") in primary
            and b.get("current") is None
            and type(b.get("claim_age")) is int
            and (shift := primary[b["owner"]] - b.get("first_months", 12))
        ):
            got, held = moved_claim(b["claim_age"], shift)
            b["claim_age"], b["claim_months"] = divmod(got, 12)
            if held:
                report.append(
                    f"Person {b['owner'] + 1}'s alternate claiming age is {got // 12}y {got % 12}m, the limit of 62y 0m to 70y 0m, "
                    "so its first benefit month has moved."
                )
    for bs in sets:
        for b in bs:
            b.pop("first_months", None)


def _upgrade_v1(sc, report):
    """Version-1 files saved before a layout change made before app v1.0, fixed in place."""
    if isinstance(sc, dict) and isinstance(sc.get("medicare"), dict) and "aca" in sc["medicare"]:  # milestone 7 files: ACA inside Medicare
        moved = sc["medicare"].pop("aca")
        if moved is not None and sc.get("aca") is not None:
            raise ValueError("scenario: aca is given twice (scenario.aca and scenario.medicare.aca)")
        sc["aca"] = sc.get("aca") if moved is None else moved
    if isinstance(sc, dict) and "ss_baseline" in sc:
        _migrate_ss_baseline(sc)
    if isinstance(sc, dict):
        _upgrade_first_months(sc, report)  # after the baseline move: it decides which set holds which benefit
    if isinstance(sc, dict) and any(isinstance(a, dict) and a.get("name") in OLD_NAMES for a in sc.get("accounts") or ()):
        sc = _renamed(sc)  # files from before the RPM account layout: the editor's per-person names
    return sc


# UPGRADES[n] turns a version-n document into version n + 1 (the whole document: format, version, scenario, settings).
UPGRADES: dict[int, typing.Callable[[dict], dict]] = {}


def loads(text: str, report: list | None = None) -> tuple[Scenario, Settings]:
    """Parse a file written by `dumps`. Every failure is a ValueError. An upgrade that changes a result (a claiming age
    clamped to its limits) adds a message to `report`."""
    try:
        doc = json.loads(text, object_pairs_hook=_no_dups, parse_constant=_no_constants)
    except (json.JSONDecodeError, RecursionError) as e:
        raise ValueError(f"not valid JSON: {e}") from None
    if not isinstance(doc, dict) or doc.get("format") != FORMAT:
        raise ValueError("not a Retirement Flywheel scenario file")
    v = doc.get("version")
    if type(v) is int and v > VERSION:  # JSON true and 1.0 equal 1 in Python
        by = f"Retirement Flywheel {doc['app_version']}" if isinstance(doc.get("app_version"), str) else "a newer Retirement Flywheel"
        raise ValueError(f"this scenario file (version {v}) was saved by {by}; update this app (it reads version {VERSION}) to open it")
    if type(v) is not int or v < 1:
        raise ValueError(f"unsupported scenario file version: {v!r}")
    if doc.keys() - {"format", "version", "app_version", "scenario", "settings"} or "scenario" not in doc:
        raise ValueError("scenario file needs exactly: format, version, scenario, settings (and optionally app_version)")
    if v == 1:
        doc["scenario"] = _upgrade_v1(doc["scenario"], [] if report is None else report)
    for n in range(v, VERSION):
        doc = UPGRADES[n](doc)
    sc = doc["scenario"]
    return from_data(Scenario, sc, "scenario"), from_data(Settings, doc.get("settings", {}), "settings")
