"""State income tax (SPEC 8.2): generic rules only, no bundled state data.

A state is a flat percent (of state AGI or state taxable income) or a bracket table, with its own
per-person deduction and exemption, escalation rate and per-stream inclusion fractions. Up to two
states; a move to the second one happens in a given plan year.
"""

from dataclasses import dataclass
from decimal import Decimal

from .literals import StateBase, StateDeduction
from .tax import StateTax, rnd

D = Decimal
FIFTY, HUNDRED = D(50), D(100)
# Parts of federal AGI a state can include or exclude. "exempt_interest" is not in federal AGI: the
# fraction adds it. For the others the fraction is the share kept (1 = as federal AGI).
STREAMS = ("ss", "ira", "ltcg", "exempt_interest", "pension1", "pension2", "other1", "other2")
Brackets = tuple[tuple[Decimal, Decimal], ...]  # (lower bound of taxable income, rate), first bound 0


def _brackets_ok(b: Brackets) -> bool:
    return b[0][0] == 0 and all(lo < hi for (lo, _), (hi, _) in zip(b, b[1:])) and all(0 <= r < 1 for _, r in b)


@dataclass(frozen=True)
class StateRules:
    """Year-1 figures. Deduction, exemption and bracket bounds escalate from plan year 2."""

    name: str
    flat_rate: Decimal | None = None  # exactly one of flat_rate / brackets
    flat_base: StateBase = "agi"  # "taxable" is state taxable income
    brackets: Brackets = ()  # single filer
    brackets_mfj: Brackets | None = None  # None = same table as single (V19)
    deduction: StateDeduction = "standard"  # "itemized" is the federal itemized amount
    standard_deduction: Decimal = D(0)  # per person
    exemption: Decimal = D(0)  # per person
    escalation: Decimal | None = None  # None = the plan's inflation (resolved by Scenario)
    include: tuple[tuple[str, Decimal], ...] = ()  # stream -> fraction; default 1, exempt_interest 0
    agi_adjustments: tuple[tuple[int, Decimal], ...] = ()  # (year, amount) added to state AGI that year

    def __post_init__(self):
        inc = dict(self.include)
        ok = (
            self.name != ""
            and (self.flat_rate is None) != (not self.brackets)
            and (self.flat_rate is None or 0 <= self.flat_rate < 1)
            and self.flat_base in ("agi", "taxable")
            and (not self.brackets or _brackets_ok(self.brackets))
            and (self.brackets_mfj is None or (self.brackets and _brackets_ok(self.brackets_mfj)))
            and self.deduction in ("standard", "itemized")
            and self.standard_deduction >= 0
            and self.exemption >= 0
            and (self.escalation is None or self.escalation > -1)
            and set(inc) <= set(STREAMS)
            and len(inc) == len(self.include)
            and all(0 <= f <= 1 for f in inc.values())
            and inc.get("ss", D(1)) in (0, 1)  # SPEC 8.2: 0 or 100% of the federal taxable amount
            and len({y for y, _ in self.agi_adjustments}) == len(self.agi_adjustments)
        )
        if not ok:
            raise ValueError(f"invalid state rules: {self}")
        object.__setattr__(
            self, "include", tuple(sorted(self.include, key=lambda kv: STREAMS.index(kv[0])))
        )  # one order, so equal rules compare equal


def valid_states(states: tuple[StateRules, ...], move_year: int | None, start_year: int) -> bool:
    """Scenario-level check: at most two states; a move year if and only if there are two."""
    return len(states) <= 2 and (move_year is not None) == (len(states) == 2) and (move_year is None or move_year >= start_year)


@dataclass(frozen=True)
class YearState:
    """The state in force in one plan year, with that year's escalated figures."""

    year: int
    rules: StateRules
    standard_deduction: Decimal
    exemption: Decimal
    brackets: Brackets
    brackets_mfj: Brackets


def _escalate(rules: StateRules, counts: list[int], round_to: Decimal):
    """Figures `len(counts) - 1` plan years after year 1: each year from the prior year's rounded figure
    (SPEC 3.2). Deduction and exemption chain as household totals (SPEC 8.2): year 1 is the per-person
    figure times that year's head count, a change in count rescales the total before rounding, and the
    per-person figure returned is the total over the year's count."""
    up, unit = 1 + rules.escalation, min(round_to, HUNDRED)
    ded, ex = rules.standard_deduction * counts[0], rules.exemption * counts[0]
    single, mfj = rules.brackets, rules.brackets_mfj or rules.brackets
    for prev, n in zip(counts, counts[1:]):
        scale = up * n / prev
        ded, ex = rnd(ded * scale, FIFTY), rnd(ex * scale, FIFTY)
        single = tuple((lo if i == 0 else rnd(lo * up, unit), rate) for i, (lo, rate) in enumerate(single))
        mfj = tuple((lo if i == 0 else rnd(lo * up, unit), rate) for i, (lo, rate) in enumerate(mfj))
    return ded / counts[-1], ex / counts[-1], single, mfj


def state_schedule(states, move_year, start_year, years, round_to, counts=None) -> list[YearState]:
    """One YearState per plan year; empty if there is no state. Each state escalates from plan year 1
    whether or not it is the current one (RPM rule 23). `counts` is the head count per plan year (2
    while married, else 1); default all 1."""
    counts = counts or [1] * years
    out = []
    for k in range(years if states else 0):
        year = start_year + k
        rules = states[1] if len(states) == 2 and year >= move_year else states[0]
        out.append(YearState(year, rules, *_escalate(rules, counts[: k + 1], round_to)))
    return out


def state_tax(
    ys: YearState, fed_agi: Decimal, streams: dict[str, Decimal], round_to: Decimal, count: int = 1, itemized: Decimal = D(0)
) -> StateTax:
    """State tax for one year. `fed_agi` is federal AGI; `streams` maps STREAMS names to the amounts
    inside it (exempt_interest: the amount outside it). `count` is 2 while married, else 1."""
    r = lambda x: rnd(x, round_to)
    rules = ys.rules
    inc = dict(rules.include)
    keep = lambda k: inc.get(k, D(0) if k == "exempt_interest" else D(1))
    agi = fed_agi + dict(rules.agi_adjustments).get(ys.year, D(0))
    for k, amount in streams.items():
        kept = keep(k) * amount if keep(k) in (0, 1) else r(keep(k) * amount)  # a partly included stream is rounded (8.2)
        agi += kept if k == "exempt_interest" else kept - amount
    deduction = itemized if rules.deduction == "itemized" else ys.standard_deduction * count
    exemption = ys.exemption * count
    ti = max(D(0), agi - deduction - exemption)
    if rules.flat_rate is not None:
        tax = r(rules.flat_rate * (max(D(0), agi) if rules.flat_base == "agi" else ti))
    else:
        b = ys.brackets if count == 1 else ys.brackets_mfj
        tax = D(0)
        for i, (lo, rate) in enumerate(b):
            top = ti if i + 1 == len(b) else min(ti, b[i + 1][0])
            tax += r(max(D(0), top - lo) * rate)
    return StateTax(agi, deduction, exemption, ti, tax)
