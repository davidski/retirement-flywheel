"""Contributions, Roth conversions, QCDs and RMD divisors (SPEC 7.1, 7.3, 7.5, 7.6).

Pure helpers: flywheel/engine/core.py calls them from the year loop and keeps the account balances.
"""

from dataclasses import dataclass
from decimal import ROUND_CEILING, Decimal
from typing import get_args

from .literals import FillKind
from .medicare import medicare_table, poverty_guideline, tier_of
from .tax import DATA_DIR, rnd
from .warn import Warn

D = Decimal


@dataclass(frozen=True)
class Schedule:
    """Amount, yearly change, first and last owner age. Starts the first plan year at or after
    `start_age` with `amount`, then grows from last year's rounded amount (SPEC 7.1, 7.2, 7.6)."""

    amount: Decimal
    change: Decimal = D(0)
    start_age: int = 0
    end_age: int | None = None  # last age paid; None = horizon

    def __post_init__(self):
        if not (self.amount >= 0 and self.change > -1 and self.start_age >= 0 and (self.end_age is None or self.end_age >= self.start_age)):
            raise ValueError(f"invalid schedule: {self}")


@dataclass(frozen=True)
class Contribution(Schedule):
    """IRA or Roth contribution (SPEC 7.1). Paid from taxable; a traditional one is deducted."""


FILL_KINDS = get_args(FillKind)
MAX_FILLS = 3
FILL_CAP = D(10) ** 15  # a trial no account can reach: the conversion is then all the IRA can convert


@dataclass(frozen=True)
class Fill:
    """Fill-to-target conversions (SPEC 7.6.1): each year in the age range, convert the most that keeps a
    measure at or under its target. `value` is the target level: bracket = the ordinary rate (0.22), irmaa =
    the tier (0-4), aca = a multiple of the poverty guideline (4 = 400%), agi = the amount in plan year 1
    (grown by `change` a year; 0 = not indexed). Ages are the source IRA owner's."""

    kind: FillKind
    value: Decimal
    start_age: int = 0
    end_age: int | None = None  # last age; None = horizon
    change: Decimal = D(0)  # agi only

    def label(self) -> str:
        """The limit in a few words, level included (7.6.2: warnings name a limit by it when there are several)."""
        return {
            "bracket": f"{self.value * 100:.0f}% bracket",
            "irmaa": f"IRMAA tier {int(self.value)}",
            "aca": f"ACA {self.value * 100:.0f}%",
            "agi": f"AGI ${self.value:,.0f}",
        }[self.kind]

    def __post_init__(self):
        ok = (
            self.kind in FILL_KINDS
            and self.value >= 0
            and (self.kind != "bracket" or 0 < self.value < 1)
            and (self.kind != "irmaa" or self.value in range(5))
            and (self.kind != "aca" or self.value > 0)
            and self.start_age >= 0
            and (self.end_age is None or self.end_age >= self.start_age)
            and self.change > -1
        )
        if not ok:
            raise ValueError(f"invalid fill: {self}")


@dataclass(frozen=True)
class Conversions:
    """Roth conversions from a traditional IRA to the conversion account (SPEC 7.6).

    Either `entered` ((year, amount) pairs) or a calculated `schedule`. `withdrawals` are entered
    (year, amount) draws on the conversion account; calculated ones are Account.withdrawals."""

    source: str  # traditional IRA name
    target: str  # Roth-kind conversion account, same owner
    entered: tuple[tuple[int, Decimal], ...] = ()
    schedule: Schedule | None = None
    withdrawals: tuple[tuple[int, Decimal], ...] = ()
    fills: tuple[Fill, ...] = ()  # plan only, up to MAX_FILLS; a floor under the entered or calculated amount (SPEC 7.6.1, 7.6.2)


@dataclass(frozen=True)
class Qcd:
    """QCD stream (SPEC 7.5): `amount` a year for `years` years from the source IRA owner's `start_age`."""

    source: str  # traditional IRA name
    start_age: int
    amount: Decimal
    years: int
    include: bool = True  # False: the stream keeps its inputs but is not paid (SPEC 7.5)

    def __post_init__(self):
        if not (self.amount >= 0 and self.years >= 1 and self.start_age >= 0):
            raise ValueError(f"invalid QCD: {self}")


def scenario_ok(s) -> bool:
    """Validation of the fields this module adds to Account and Scenario."""
    accts = {a.name: a for a in s.accounts}
    c = s.conversions
    pairs = lambda t: len({y for y, _ in t}) == len(t) and all(a >= 0 for _, a in t)
    return (
        all(a.spouse_birth_year is None or (a.kind == "ira" and a.spouse_birth_year >= 1850) for a in s.accounts)
        and all(q.source in accts and accts[q.source].kind == "ira" and accts[q.source].include for q in s.qcds)
        and (
            c is None
            or (
                c.source in accts
                and accts[c.source].include
                and accts[c.source].kind == "ira"
                and not accts[c.source].inherited  # 7.4: no conversion
                and c.target in accts
                and accts[c.target].kind == "roth"
                and accts[c.target].include
                and accts[c.source].owner == accts[c.target].owner
                and accts[c.target].contribution is None
                and not (c.entered and c.schedule)
                and len(c.fills) <= MAX_FILLS
                and all(fill_ok_for(s, f) for f in c.fills)
                and pairs(c.entered)
                and pairs(c.withdrawals)
            )
        )
    )


def fill_ok_for(s, f: Fill) -> bool:
    """An IRMAA target needs the Medicare inputs; the ACA one needs nothing (6.2); a bracket rate must be one with a top
    in both filing statuses in every plan year (a law change, 8 step 6, can replace the rates part-way)."""
    if f.kind == "irmaa":
        return s.medicare is not None
    if f.kind != "bracket":
        return True
    years = range(s.start_year, s.start_year + s.years) if s.law_change else (s.start_year,)  # the rates change only at its year
    return all(
        f.value in [rate for _, rate in d["federal"]["brackets"][st][:-1]] for y in years for d in (s.data(y),) for st in ("single", "mfj")
    )


def next_amount(sch: Schedule, age: int, prev: Decimal | None, r) -> Decimal | None:
    """This year's amount of a schedule, or None outside its ages. `prev` = last year's uncapped amount."""
    if age < sch.start_age or (sch.end_age is not None and age > sch.end_age):
        return None
    return r(sch.amount) if prev is None else max(D(0), r(prev * (1 + sch.change)))


def contribution(a, age: int, last: dict, r) -> Decimal:
    """SPEC 7.1: this year's contribution to account `a` (state kept in `last`)."""
    if a.contribution is None:
        return D(0)
    amt = next_amount(a.contribution, age, last.get((a.name, -1)), r)
    if amt is None:
        return D(0)
    last[a.name, -1] = amt
    return amt


def convert(c: Conversions | None, name: str, year: int, age: int, left: Decimal, last: dict, r, warns, floor=D(0)) -> Decimal:
    """SPEC 7.6: the conversion out of IRA `name`, capped at `left` (balance + contributions - RMD -
    scheduled withdrawal 1). The calculated amount grows from the uncapped prior amount. `floor` is the
    fill-to-target trial (7.6.1): the conversion is the larger of it and the entered or calculated amount."""
    if c is None or name != c.source:
        return D(0)
    if c.entered:
        want = dict(c.entered).get(year)
        want = None if want is None else r(want)  # entered amounts round to Round_To too (SPEC 3.2)
    elif c.schedule:
        want = next_amount(c.schedule, age, last.get((name, -2)), r)
        if want is not None:
            last[name, -2] = want
    else:
        want = None
    if not (want or floor):
        return D(0)
    want = want or D(0)
    take = min(max(want, floor), max(D(0), left))
    if take < want:
        warns.append(
            Warn(
                f"{year}: conversion from {name} capped at {take} (wanted {want})",
                "conv_cap",
                year,
                dict(account=name, take=take, want=want),
            )
        )
    return take


def fill_active(f: Fill, age: int) -> bool:
    return age >= f.start_age and (f.end_age is None or age <= f.end_age)


def fill_check(s, f: Fill, d: dict, year: int, mfj: bool, tax, magi: Decimal, aca_magi: Decimal) -> tuple[bool, Decimal, Decimal]:
    """SPEC 7.6.1: (target met, measure, limit) for the year's settled figures. `magi` is Medicare MAGI (6.1),
    `aca_magi` the ACA MAGI (6.2); the filing status, tables and guideline are the year's own."""
    st = "mfj" if mfj else "single"
    if f.kind == "bracket":  # ordinary taxable income up to the top of the bracket with this rate
        br = d["federal"]["brackets"][st]
        limit = next(hi for (_, rate), (hi, _) in zip(br, br[1:]) if rate == f.value)
        return tax.ordinary_taxable <= limit, tax.ordinary_taxable, limit
    if f.kind == "irmaa":  # Medicare MAGI that stays in tier `value` or below (CMS: equal stays below; the top tier starts at its own)
        t = medicare_table(year, s.inflation)
        limit = (t.mfj if mfj else t.single)[int(f.value)]
        return tier_of(t.mfj if mfj else t.single, magi) <= f.value, magi, limit
    if f.kind == "aca":
        limit = f.value * poverty_guideline(year, 2 if mfj else 1, s.federal_index)
        return aca_magi <= limit, aca_magi, limit
    limit = rnd(f.value * (1 + f.change) ** (year - s.start_year), s.round_to)
    return tax.agi <= limit, tax.agi, limit


def fill_step(round_to: Decimal, auto_withdrawals: bool) -> Decimal:
    """The search grid: `Round_To`, but at least $1 with automatic withdrawals, whose solve stops within $1 (8.3)
    and so makes the measure jitter by about that much."""
    return round_to * (D(1) / round_to).to_integral_value(ROUND_CEILING) if auto_withdrawals and round_to < 1 else round_to


def fill_search(step: Decimal):
    """SPEC 7.6.1 search. Yields the conversion floor to run the year with and is sent (target met,
    conversion made, margin = limit - measure) for it. It ends when the trial just run is the answer, with
    value "over" (target exceeded with no fill), "capped" (met at all the IRA can convert) or "ok" (the
    largest multiple of `step` that meets it: the next multiple fails).

    Trials: none; then the slope-1 guess (a conversion adds dollar for dollar, more with Social Security), which
    usually overshoots a little; then secant steps on the margin, each hit followed by the next multiple up, which
    ends it on a straight stretch; plain bisection after six secant steps."""
    up = lambda x: (x / step).to_integral_value(ROUND_CEILING) * step  # ceiling on the step grid
    ok, lo, m_lo = yield D(0)
    if not ok:
        return "over"
    lo = lo // step * step  # onto the grid: an entered amount off it must not shift every later candidate
    probe = lo + max(step, up(m_lo))
    ok, c, m = yield probe
    if ok and c < probe:
        return "capped"  # the IRA ran out first
    if ok:  # the conversion absorbed by a deduction first: try the most the IRA can convert
        lo, m_lo = c, m
        ok, c, m = yield FILL_CAP
        if ok:
            return "capped"
    hi, m_hi = c, m
    a, b, edge = (lo, m_lo), (hi, m_hi), False  # the last two trials that were not edge trials
    for turn in range(1000):
        w = hi - lo
        if w <= step:
            break
        if edge:
            mid = lo + step
        else:  # secant on the last two trials, on the grid and strictly inside (lo, hi)
            guess = a[0] + a[1] * (b[0] - a[0]) / (a[1] - b[1]) if turn < 6 and a[1] != b[1] else lo + w / 2
            mid = min(max(guess // step * step, lo + step), hi - step)
        ok, c, m = yield mid
        if not edge:
            a, b = b, (mid, m)
        edge = ok and not edge and turn < 6
        lo, m_lo, hi, m_hi = (mid, m, hi, m_hi) if ok else (lo, m_lo, mid, m)
    yield lo
    return "ok"


def fill_year(step: Decimal, n: int):
    """SPEC 7.6.2: the 7.6.1 search of each of `n` active limits in slot order, each on its own from the year's opening state (a
    trial leaves no trace), then the year's trial at the smallest answer unless the last search already ended there. Yields
    (limit, floor) and is sent what `fill_search` is; the closing trial is yielded as (None, floor) and needs no answer. Ends
    with (failing limits, stopped at what the IRA can convert, binding limit): the trial just run is the year's answer.
    Limits are indexes into the active ones."""
    answers, last = [], None  # (result, conversion at the answer) per limit; the conversion of the last trial run
    for i in range(n):
        g = fill_search(step)
        try:
            floor = next(g)
            while True:
                got = yield i, floor
                last = got[1]
                floor = g.send(got)
        except StopIteration as e:
            answers.append((e.value, last))
    best = min(c for _, c in answers)
    if last != best:
        yield None, best
    over = [i for i, (r, _) in enumerate(answers) if r == "over"]
    binding = next((i for i, (r, c) in enumerate(answers) if r == "ok" and c == best), None)
    return over, all(r == "capped" for r, _ in answers), binding


def fill_set_by(result: tuple, active: list, source: str, converted: Decimal) -> tuple[str, str] | None:
    """SPEC 7.6.2: what set a fill year's conversion, from `fill_year`'s result and the active [(slot, Fill)]. ("minimum", ""): the
    step 1 amount was more than the limits allow; ("limit", label): the binding limit; ("all", source): the IRA ran out below every
    limit. None: nothing converted."""
    over, capped, binding = result
    if not converted:
        return None
    if over:
        return "minimum", ""
    if binding is not None:
        return "limit", active[binding][1].label()
    return ("all", source) if capped else None


def entered_withdrawal(c: Conversions | None, name: str, year: int, left: Decimal, r, warns) -> Decimal:
    """SPEC 7.6: entered draw on the conversion account, capped at what it holds after this year's conversion."""
    want = r(dict(c.withdrawals).get(year, D(0))) if c is not None and name == c.target else D(0)
    take = min(want, max(D(0), left))
    if take < want:
        warns.append(
            Warn(
                f"{year}: scheduled withdrawal from {name} capped at {take} (wanted {want})",
                "cwd_cap",
                year,
                dict(account=name, take=take, want=want),
            )
        )
    return take


def draw_layers(clear: Decimal, layers: tuple, year: int, draw: Decimal):
    """SPEC 8.4.1: a draw from the conversion account uses the opening layer `clear`, then the `layers` ((year, amount),
    oldest first), then earnings. Returns (clear left, layers left, the part from layers still inside their five
    years in `year`, the part from earnings). Pure: the caller keeps the state."""
    take = min(draw, clear)
    clear, draw, early, kept = clear - take, draw - take, D(0), []
    for y, amt in layers:
        take = min(draw, amt)
        draw -= take
        early += take * (year <= y + 4)
        if amt > take:
            kept.append((y, amt - take))
    return clear, tuple(kept), early, draw


def last_data_year() -> int:
    return max(int(p.stem) for p in DATA_DIR.glob("*.toml"))


def qcd_limit(d: dict, year: int, index_rate: Decimal) -> Decimal:
    """Annual QCD limit per person. After the last data year: that year's limit compounded at the federal
    indexing rate, to the nearest $1,000 (IRC 408(d)(8)(M); like the 65+ addition in SPEC 3.2)."""
    lim, last = d["conversions"]["qcd"]["limit"], last_data_year()
    return lim if year <= last else rnd(lim * (1 + index_rate) ** (year - last), D(1000))


def qcd_amounts(qcds, owner: dict, ages: list, d: dict, year: int, index_rate: Decimal, bal: dict, r, warns) -> dict:
    """SPEC 7.5: QCD paid this year per source IRA. `owner` maps an IRA to the person whose age and limit
    apply (the survivor for an IRA taken over at a death). Streams apply in order; an amount that is
    before the eligible age, over the owner's annual limit or over the IRA's start balance is cut and warned."""
    out, used = {}, {}
    for q in qcds:
        own = owner[q.source]
        age = ages[own]
        if not q.start_age <= age < q.start_age + q.years:
            continue
        want = r(q.amount)
        if age < d["conversions"]["qcd"]["eligible_age"]:
            text = f"{year}: QCD from {q.source} before the eligible age (owner is {age})"
            warns.append(Warn(text, "qcd_early", year, dict(source=q.source, age=age, eligible=d["conversions"]["qcd"]["eligible_age"])))
            continue
        limit = qcd_limit(d, year, index_rate)
        room, held = limit - used.get(own, D(0)), bal[q.source] - out.get(q.source, D(0))
        got = max(D(0), min(want, room, held))
        if got < want:
            text = f"{year}: QCD from {q.source} capped at {got} (wanted {want}; annual limit {limit})"
            # what cut it: the owner's annual limit (less QCDs already paid) or the IRA's balance
            bound = "limit" if room <= held else "balance"
            warns.append(Warn(text, "qcd_cap", year, dict(source=q.source, take=got, want=want, limit=limit, bound=bound)))
        out[q.source] = out.get(q.source, D(0)) + got
        used[own] = used.get(own, D(0)) + got
    return out


def qcd_taxable(qcd: dict, owner: dict, offset: list, contrib: dict, accts: dict, ages: list, d: dict) -> dict:
    """IRC 408(d)(8)(A), last sentence: the excluded QCD is reduced by deductible IRA contributions for
    years the owner is 70 1/2 or older (this year's included), less reductions already made. `offset`
    holds each person's remaining amount and is updated. Returns the non-excluded part per source IRA."""
    for n, c in contrib.items():
        if accts[n].kind == "ira" and ages[accts[n].owner] >= d["conversions"]["qcd"]["eligible_age"]:
            offset[accts[n].owner] += c
    out = {}
    for n, q in qcd.items():
        out[n] = min(q, offset[owner[n]])
        offset[owner[n]] -= out[n]
    return out


def rmd_divisor(d: dict, age: int, spouse_age: int | None = None) -> Decimal:
    """SPEC 7.3: Joint Life factor when the sole-beneficiary spouse is more than 10 years younger, else
    Uniform Lifetime. Ages past a table's end use its last row (120) or column."""
    if spouse_age is not None and age - spouse_age > 10:
        row = d["conversions"]["joint_life"][str(min(age, 120))]
        return row[min(max(spouse_age, 20) - 20, len(row) - 1)]
    return d["rmd"]["uniform"][str(min(age, 120))]
