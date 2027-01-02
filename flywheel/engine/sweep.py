"""Conversion sweep (SPEC 9.5): the plan once per fill target, each run against the baseline. No I/O."""

from dataclasses import dataclass, replace
from decimal import Decimal

from .compare import Settings, _sub, derive_baseline, figures, present_value, summarize
from .conversions import Fill, fill_ok_for
from .core import Projection, Scenario, project
from .tax import rnd

D = Decimal

# (kind, level); kind None = no fill, the plan with no conversions. Brackets: the ordinary rate, irmaa: the tier, aca: the multiple
# of the poverty guideline, agi: the amount (7.6.1).
Target = tuple[str | None, Decimal]
NO_FILL: Target = (None, D(0))
BRACKET_TARGETS: tuple[Target, ...] = tuple(("bracket", D(r) / 100) for r in (10, 12, 22, 24, 32, 35))
IRMAA_TARGETS: tuple[Target, ...] = tuple(("irmaa", D(t)) for t in range(5))
ACA_TARGETS: tuple[Target, ...] = tuple(("aca", D(p) / 100) for p in (150, 200, 250, 300, 400))
DEFAULT_TARGETS: tuple[Target, ...] = (NO_FILL, *BRACKET_TARGETS)

HIGHER_IS_BETTER = {  # Outcome field -> whether more is better (SPEC 9.5)
    "ending": True,
    "taxes": False,
    "heirs_tax": False,
    "net": True,
    "irmaa_years": False,
    "aca_years": False,
}


@dataclass(frozen=True)
class Outcome:
    """The measures of 9.5 for one run, present value (the counts are years)."""

    ending: Decimal
    taxes: Decimal  # federal + state + IRMAA
    heirs_tax: Decimal
    net: Decimal  # ending - heirs_tax
    irmaa_years: int
    aca_years: int


@dataclass(frozen=True)
class SweepRow:
    target: Target
    plan: Outcome
    diff: Outcome  # plan minus baseline
    warnings: int = 0  # fill warnings of the run (SPEC 9.4): target already exceeded, or capped at what the IRA can convert


@dataclass(frozen=True)
class Sweep:
    baseline: Outcome
    rows: tuple[SweepRow, ...]
    start_age: int  # the source IRA owner's ages the fills ran over
    end_age: int | None

    def best(self, measure: str) -> SweepRow:
        """The first row with the best value of `measure` (SPEC 9.5)."""
        pick = max if HIGHER_IS_BETTER[measure] else min
        return pick(self.rows, key=lambda r: getattr(r.diff, measure))


def outcome(s: Scenario, proj: Projection, settings: Settings, data_for=None) -> Outcome:
    """SPEC 9.5's measures of one projection, on the non-parity conventions of 9.2 and 9.3."""
    sm, _ = summarize(s, proj, settings, False, data_for)
    flow = (1 + s.inflation) * (1 + settings.discount_rate)
    figs = [figures(r) for r in proj.rows]
    heirs = rnd(sm.heirs_tax / flow ** len(figs), s.round_to)
    return Outcome(
        sm.ending_pv,
        present_value([f.taxes + f.irmaa for f in figs], flow, s.round_to),
        heirs,
        sm.ending_pv - heirs,
        sum(f.irmaa > 0 for f in figs),
        sum(r.aca is not None and r.aca.benchmark > 0 and r.aca.credit == 0 for r in proj.rows),
    )


def fill_warnings(proj: Projection) -> int:
    """Years with a fill warning (SPEC 9.4): target already exceeded with no fill, or limited to what the IRA can convert. A year counts once
    however many limits warn (7.6.2)."""
    return len({w.year for w in proj.warnings if getattr(w, "kind", None) in ("fill_over", "fill_capped")})


def default_ages(s: Scenario) -> tuple[int, int | None]:
    """SPEC 9.5: the age range of the plan's own conversions (the source IRA owner's), else the whole plan."""
    c = s.conversions
    if c.fills:  # from the earliest limit's start to the latest one's end, open if any limit runs to the end (7.6.2)
        ends = [f.end_age for f in c.fills]
        return min(f.start_age for f in c.fills), None if None in ends else max(ends)
    if c.schedule:
        return c.schedule.start_age, c.schedule.end_age
    birth = s.people[next(a.owner for a in s.accounts if a.name == c.source)].birth_year
    years = [y for y, a in c.entered if a]
    return (min(years) - birth, max(years) - birth) if years else (s.start_year - birth, None)


def own_agi(plan: Scenario) -> Fill | None:
    """The plan's AGI limit (the first, with several: 7.6.2), whose amount and yearly change are one more row."""
    return next((f for f in plan.conversions.fills if f.kind == "agi"), None) if plan.conversions else None


def targets_for(plan: Scenario, irmaa: bool = False, aca: bool = False) -> tuple[Target, ...]:
    """SPEC 9.5's list: the defaults, the IRMAA tiers if asked and the plan has Medicare inputs, the ACA limits if asked and
    it has an ACA block, and the plan's own AGI amount when its fill is an AGI target."""
    f = own_agi(plan)
    return (
        DEFAULT_TARGETS
        + (IRMAA_TARGETS if irmaa and plan.medicare else ())
        + (ACA_TARGETS if aca and plan.aca else ())
        + ((("agi", f.value),) if f and f.kind == "agi" else ())
    )


def sweep(
    plan: Scenario,
    settings: Settings | None = None,
    targets: tuple[Target, ...] = DEFAULT_TARGETS,
    ages: tuple[int, int | None] | None = None,
    data_for=None,
) -> Sweep:
    """Project the plan once per target (its conversions replaced by that fill) and the baseline once."""
    if plan.conversions is None:
        raise ValueError("the plan has no conversion accounts")
    settings = settings or Settings()
    start, end = ages or default_ages(plan)
    base = derive_baseline(plan)
    base_out = outcome(base, project(base, data_for), settings, data_for)
    rows = []
    for kind, value in targets:
        own = own_agi(plan)
        change = own.change if kind == "agi" and own else D(0)  # an AGI row keeps the plan's own yearly change
        fill = Fill(kind, value, start, end, change) if kind else None
        if (
            plan.law_change and kind == "bracket" and not fill_ok_for(plan, fill)
        ):  # a bracket the law change removes (8 step 6): the rest still run
            continue
        s = replace(plan, conversions=replace(plan.conversions, entered=(), schedule=None, fills=(fill,) if fill else ()))
        proj = project(s, data_for)
        out = outcome(s, proj, settings, data_for)
        rows.append(SweepRow((kind, value), out, _sub(out, base_out), fill_warnings(proj)))
    return Sweep(base_out, tuple(rows), start, end)


@dataclass(frozen=True)
class LimitCompare:
    """SPEC 9.5.1: the draft and each target for limit `n`, every row's `diff` being the run minus the draft."""

    n: int  # the limit's slot, 1 to 3; 0 = the plan has none, and each target is added as limit 1
    draft: SweepRow  # the plan as it stands, every difference 0; its target is the limit's, or NO_FILL with none
    rows: tuple[SweepRow, ...]  # the targets, then "without the limit" (target NO_FILL) when there is a limit
    start_age: int
    end_age: int | None

    def best(self) -> SweepRow | None:
        """The row with the highest change in value, the draft included (the first on a tie); None when every row ties."""
        rows = (self.draft, *self.rows)
        top = max(rows, key=lambda r: r.diff.net)
        return None if all(r.diff.net == top.diff.net for r in rows) else top


def limit_targets(plan: Scenario, n: int) -> tuple[Target, ...]:
    """SPEC 9.5.1's targets for limit `n` of `plan` (0: none): the brackets, the IRMAA tiers with Medicare inputs and the ACA limits with an ACA block,
    without the limit's own target (that is the draft's row) and without a bracket a law change removes."""
    c = plan.conversions
    old = c.fills[n - 1] if c and n else None
    every = BRACKET_TARGETS + (IRMAA_TARGETS if plan.medicare else ()) + (ACA_TARGETS if plan.aca else ())
    return tuple(t for t in every if not (old and (old.kind, old.value) == t) and fill_ok_for(plan, Fill(*t)))


def compare_limit(
    draft: Scenario,
    candidates: tuple[tuple[Target, Scenario], ...],
    n: int,
    ages: tuple[int, int | None],
    settings: Settings | None = None,
    data_for=None,
) -> LimitCompare:
    """SPEC 9.5.1: project the draft as it stands and each candidate, every row's difference being the run minus the draft. The caller builds the
    candidates (the draft with limit `n` set to a target, or removed: NO_FILL) the way the plan is changed when a row is used, so a row measures
    exactly the plan its button leaves. `ages` are the limit's, or the span a new limit 1 would cover."""
    c = draft.conversions
    if n and (c is None or n > len(c.fills)):
        raise ValueError("the plan has no such limit")
    settings = settings or Settings()

    def run(target: Target, s: Scenario) -> SweepRow:
        proj = project(s, data_for)
        out = outcome(s, proj, settings, data_for)
        return SweepRow(target, out, out, fill_warnings(proj))

    old = c.fills[n - 1] if n else None
    base = run((old.kind, old.value) if old else NO_FILL, draft)
    sub = lambda r: SweepRow(r.target, r.plan, _sub(r.plan, base.plan), r.warnings)  # noqa: E731
    return LimitCompare(n, sub(base), tuple(sub(run(t, s)) for t, s in candidates), *ages)
