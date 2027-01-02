"""Engine warnings in plain words (SPEC 9.4, 11.1): one line per run of years with the same warning, and per year the
note for that row's popover. Built from the structured `Warn`s the engine emits, never by parsing their text. Pure."""

from flywheel.engine import Scenario
from flywheel.engine.conversions import fill_active

MEASURES = {"bracket": "ordinary taxable income", "irmaa": "MAGI for the IRMAA tier", "aca": "ACA income", "agi": "AGI"}
CONVERSION_KINDS = ("fill_over", "fill_capped", "conv_cap", "cwd_cap")  # what the Roth conversions tab shows


def usd(x) -> str:
    return f"-${-x:,.0f}" if x < 0 else f"${x:,.0f}"


def _up(t: str) -> str:
    return t[0].upper() + t[1:]


def _limit_words(fills, slot=0) -> str:
    """The limit of fill `slot` in words (the dollars are in each year's note). A warning that names no slot is the first's."""
    f = fills[slot] if slot < len(fills) else None
    if f is None:
        return "its target"
    if len(fills) > 1:  # several limits (7.6.2): named by slot and level
        return f"target {slot + 1} ({f.label()})"
    if f.kind == "bracket":
        return f"the top of the {f.value * 100:.0f}% bracket"
    if f.kind == "irmaa":
        return "the IRMAA threshold with no surcharge" if f.value == 0 else f"the top of IRMAA tier {int(f.value)}"
    return f"{f.value * 100:.0f}% of the poverty guideline" if f.kind == "aca" else "your AGI target"


def _cap(fills, d) -> str:
    """The dollar limit's source: its words in brackets for the one limit, 'ceiling set by target 2 (AGI $90,000)' with several."""
    words = _limit_words(fills, d.get("slot", 0))
    return f"ceiling set by {words}" if len(fills) > 1 else f"limit ({words})"


def _under(fills, d, cap=False) -> str:
    """What has room left when the fill stopped at what the IRA can convert: the target, or with several limits (7.6.2) each of them."""
    words = [_limit_words(fills, i) for i in d.get("slots", ())]
    if not words:
        return "The target" if cap else "the target"
    return _up(" and ".join(words)) if cap else " and ".join(words)


def _year_runs(ys: list[int]) -> str:
    """Sorted years as runs: "2036-2037, 2040"."""
    runs = []
    for y in ys:
        if runs and runs[-1][1] == y - 1:
            runs[-1][1] = y
        else:
            runs.append([y, y])
    return ", ".join(str(a) if a == b else f"{a}-{b}" for a, b in runs)


def _unused(s: Scenario, slot: int, years: list[int], exceeded: set[tuple[int, int]]) -> str:
    """For a target already exceeded in `years` (a run of consecutive years): the year's amount is then the floor alone, so each other
    target active in any of those years is not used there. "; targets 2 and 3 are not used in those years", or with a target active in only
    some of them "; target 2 (2034-2036) is not used". A target with its own already-exceeded warning (`exceeded`: (slot, year)) in a year is left
    out for that year, or two lines would each call the other's target unused. Empty when no other target is active in those years."""
    c = s.conversions
    owner = next((a.owner for a in s.accounts if a.name == c.source), None) if c else None
    if owner is None:
        return ""
    born = s.people[owner].birth_year
    names, partial = [], False
    for i, f in enumerate(c.fills):
        on = [y for y in years if fill_active(f, y - born) and (i, y) not in exceeded]
        if i == slot or not on:
            continue
        if len(on) == len(years):
            names.append(str(i + 1))
        else:
            partial = True
            names.append(f"{i + 1} ({_year_runs(on)})")
    if not names:
        return ""
    who = " and ".join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names)
    when = "" if partial else " in those years" if len(years) > 1 else " in that year"
    return f"; target{'s' if len(names) > 1 else ''} {who} {'are' if len(names) > 1 else 'is'} not used{when}"


def _age(x) -> str:
    return f"{int(x)}½" if x % 1 else str(int(x))


def _are(names) -> tuple[str, str]:
    return (", ".join(names), "is" if len(names) == 1 else "are")


# kind: (what groups a run, the run's phrase, the year's note). `f` is the plan's fills, `d` the warning's figures.
# A run is consecutive years with the same kind and the same key (the account the warning is about).
KINDS = {
    "fill_over": (
        lambda d: (d["kind"], d.get("slot")),
        lambda f, d: (
            f"{_up(MEASURES[d['kind']])} already above {_limit_words(f, d.get('slot', 0))} before any conversion, so nothing extra is converted"
        ),
        lambda f, d: (
            f"{_up(MEASURES[d['kind']])} is {usd(d['measure'])}, above the {usd(d['limit'])} {_cap(f, d)} before any conversion, so nothing extra is converted this year."
        ),
    ),
    "fill_capped": (
        lambda d: (d["source"], d.get("slots")),
        lambda f, d: f"the fill stopped at what the {d['source']} can convert, with room left under {_under(f, d)}",
        lambda f, d: (
            f"The fill converted {usd(d['converted'])}, all that the {d['source']} can convert. {_under(f, d, True)} still {'have' if len(d.get('slots', ())) > 1 else 'has'} room."
        ),
    ),
    "conv_cap": (
        lambda d: d["account"],
        lambda f, d: f"the conversion is cut to what the {d['account']} holds",
        lambda f, d: (
            f"{usd(d['want'])} was set to convert from the {d['account']}, but it is empty, so nothing is converted."
            if not d["take"]
            else f"{usd(d['want'])} was set to convert from the {d['account']}, but only {usd(d['take'])} is available, so that is converted."
        ),
    ),
    "cwd_cap": (
        lambda d: d["account"],
        lambda f, d: f"the withdrawal from {d['account']} is cut to what it holds after the conversion",
        lambda f, d: (
            f"{usd(d['want'])} was set to withdraw from the {d['account']}, but it is empty after this year's conversion, so nothing is withdrawn."
            if not d["take"]
            else f"{usd(d['want'])} was set to withdraw from the {d['account']}, but it holds {usd(d['take'])} after this year's conversion, so that is withdrawn."
        ),
    ),
    "wd_cap": (
        lambda d: d["account"],
        lambda f, d: f"the scheduled withdrawal from the {d['account']} is cut to what it holds",
        lambda f, d: (
            f"{usd(d['want'])} was scheduled to withdraw from the {d['account']}, but it is empty at that point in the year, so nothing is withdrawn."
            if not d["take"]
            else f"{usd(d['want'])} was scheduled to withdraw from the {d['account']}, but only {usd(d['take'])} is available at that point in the year, so that is withdrawn."
        ),
    ),
    "qcd_early": (
        lambda d: d["source"],
        lambda f, d: f"the QCD from the {d['source']} is before the eligible age, so none is paid",
        lambda f, d: (
            f"A QCD from the {d['source']} is set for this year, but its owner is {d['age']} and QCDs start at {_age(d['eligible'])}, so none is paid."
        ),
    ),
    "qcd_cap": (
        lambda d: d["source"],
        lambda f, d: f"the QCD from the {d['source']} is cut to what is allowed",
        lambda f, d: (
            f"{usd(d['want'])} was set as a QCD from the {d['source']}, but {'none' if not d['take'] else 'only ' + usd(d['take'])} can be paid: "
            + (
                f"the owner's annual QCD limit is {usd(d['limit'])}, less any QCDs already paid this year."
                if d["bound"] == "limit"
                else f"the {d['source']} is empty."
                if not d["take"]
                else f"the {d['source']} holds only {usd(d['take'])} for it."
            )
        ),
    ),
    "spia_skipped": (
        lambda d: d["funding"],
        lambda f, d: "the annuity purchase is skipped because the account that pays for it holds less than the price",
        lambda f, d: (
            f"The annuity costs {usd(d['price'])}, but the {d['funding']} account holds {usd(d['balance'])} at the start of the year, so it is not bought and pays nothing."
        ),
    ),
    "inherited_deadline": (
        lambda d: d["account"],
        lambda f, d: f"the inherited IRA {d['account']} still holds money after its 10-year deadline",
        lambda f, d: (
            f"The inherited IRA {d['account']} still holds {usd(d['balance'])} after its 10-year deadline, the end of {d['deadline']}. That is a missed RMD."
        ),
    ),
    "roth_early": (
        lambda d: d["accounts"],
        lambda f, d: "{} {} drawn before 59½; tax on Roth earnings is not modeled".format(*_are(d["accounts"])),
        lambda f, d: (
            f"{usd(d['amount'])} was withdrawn from {', '.join(d['accounts'])} in a year that began before its owner reached 59½. Tax and penalty on Roth earnings taken out are not modeled, so they are not counted."
        ),
    ),
    "taxable_min": (
        lambda d: None,
        lambda f, d: "the taxable account ends below its minimum",
        lambda f, d: (
            f"The taxable account ends the year at {usd(d['end'])}, below its {usd(d['minimum'])} minimum, and automatic withdrawals could not close the gap."
        ),
    ),
    "idle_accounts": (
        lambda d: d["accounts"],
        lambda f, d: "{} {} not in the withdrawal order, so never drawn automatically".format(*_are(d["accounts"])),
        lambda f, d: (
            "{} {} not in the withdrawal order, so automatic withdrawals never draw from {}, although the taxable account is below its minimum.".format(
                *_are(d["accounts"]), "it" if len(d["accounts"]) == 1 else "them"
            )
        ),
    ),
    "negative": (
        lambda d: d["account"],
        lambda f, d: f"the {d['account']} ends the year negative",
        lambda f, d: f"The {d['account']} ends the year at {usd(d['balance'])}. More was taken than it held; check the inputs.",
    ),
    "auto_nonconv": (
        lambda d: None,
        lambda f, d: "the automatic withdrawal did not settle",
        lambda f, d: (
            f"The automatic withdrawal did not settle within {d['iterations']} passes, so this year's withdrawals, tax, and balances may be slightly off."
        ),
    ),
}


def notes(s: Scenario, warnings: list, kinds=None) -> tuple[list[dict], dict[int, list[str]]]:
    """(lines, by_year). `lines`: {"text", "year"} one per run of consecutive years with the same warning, the first year
    being the row to link to; a warning with no year (plan-wide, or text the engine gave no figures for) is a line with
    year None and no row. `by_year`: the plain-language notes with figures for that year's popover or panel, in the
    year's own dollars. `kinds` limits it to some kinds (and drops the rest, plan-wide ones included)."""
    fills = s.conversions.fills if s.conversions else ()
    exceeded = {(w.data["slot"], w.year) for w in warnings if getattr(w, "kind", None) == "fill_over" and "slot" in w.data}
    by_year: dict[int, list[str]] = {}
    runs = []  # (first year, kind order, years, key, the first figures)
    plain = []  # (year or None, text)
    open_run = {}
    for w in sorted(warnings, key=lambda w: getattr(w, "year", None) or 0):
        kind = getattr(w, "kind", None)
        if kind not in KINDS:
            if kinds is None:
                y = getattr(w, "year", None)
                plain.append((y, str(w)))
                if y is not None:
                    by_year.setdefault(y, []).append(str(w))
            continue
        if kinds is not None and kind not in kinds:
            continue
        key_of, _, note = KINDS[kind]
        by_year.setdefault(w.year, []).append(note(fills, w.data))
        key = (kind, key_of(w.data))
        run = open_run.get(key)
        if run and run[2][-1] == w.year - 1:
            run[2].append(w.year)
        elif not (run and run[2][-1] == w.year):
            run = (w.year, list(KINDS).index(kind), [w.year], key, w.data)
            runs.append(run)
            open_run[key] = run
    lines = [(0, -1, {"text": t, "year": None}) for y, t in plain if y is None]
    lines += [(y, -1, {"text": t, "year": y}) for y, t in plain if y is not None]
    for first, k, years, key, d in runs:
        span = str(years[0]) if len(years) == 1 else f"{years[0]}-{years[-1]}"
        n = f" ({len(years)} years)" if len(years) > 1 else ""
        more = (
            _unused(s, d["slot"], years, exceeded) if key[0] == "fill_over" and "slot" in d else ""
        )  # with several targets (the warning names its slot)
        lines.append((first, k, {"text": f"{span}: {KINDS[key[0]][1](fills, d)}{n}{more}", "year": first}))
    return [ln for _, _, ln in sorted(lines, key=lambda t: t[:2])], by_year
