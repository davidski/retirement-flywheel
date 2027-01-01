"""Scenario comparison and summary metrics (SPEC 9, 9.1-9.3; present value in 9.2, parity P3).

Every difference is plan minus baseline (V33). The one exception is `Comparison.heirs_benefit`, which keeps
its SPEC 9.3 sign: baseline heirs' tax minus plan heirs' tax. No I/O.
"""

from dataclasses import dataclass, fields, replace
from decimal import Decimal

from .core import Projection, Scenario, YearRow, _bad_type, project
from .literals import HeirsPattern
from .tax import rnd

D = Decimal


@dataclass(frozen=True)
class Settings:
    """Output inputs shared by both cases (SPEC 9.2, 9.3). RPM keeps the heirs' two on its Results sheet."""

    discount_rate: Decimal = D("0.03")  # real rate (SPEC 9.2); parity P3 applies it as if nominal
    heirs_rate: Decimal = D("0.20")  # flat heirs' tax rate
    heirs_divisor: Decimal = D("14.8")  # the one-year estimate's RMD divisor: used only under parity (9.3)
    heirs_returns: tuple[
        tuple[str, Decimal], ...
    ] = ()  # account or "taxable" -> heirs' return; default: its final-year rate. Feeds the 10-year draw-down (9.3)
    heirs_pattern: HeirsPattern = "even"  # 10-year draw-down: "even" (balance / years left) or "rmd" (Single Life, the rest in year 10)
    heirs_discount: Decimal | None = None  # rate that discounts the heirs' tax to the plan's end; None = the scenario's inflation
    heirs_age: int = 50  # "rmd" pattern: the heirs' age in the first year after the plan

    def __post_init__(self):
        names = [n for n, _ in self.heirs_returns]
        if bad := _bad_type(self, Settings, "settings"):
            raise ValueError(f"invalid type at {bad}: Decimal amounts and rates, int ages and years")
        rules = {
            "discount_rate: above -100%": self.discount_rate > -1,
            "heirs_rate: 0 to 1": 0 <= self.heirs_rate <= 1,
            "heirs_divisor: above 0": self.heirs_divisor > 0,
            "heirs_pattern: even or rmd": self.heirs_pattern in ("even", "rmd"),
            "heirs_discount: above -100%": self.heirs_discount is None or self.heirs_discount > -1,
            "heirs_age: 0 to 120": 0 <= self.heirs_age <= 120,
            "heirs_returns: one per account": len(set(names)) == len(names),
            "heirs_returns: each above -100%": all(x > -1 for _, x in self.heirs_returns),
        }
        if broken := next((r for r, ok in rules.items() if not ok), None):
            raise ValueError(f"invalid settings: {broken}")


@dataclass(frozen=True)
class Figures:
    """One year of one case; subtracted, plan minus baseline. `taxes` = federal (incl. NIIT) + state."""

    end: Decimal  # end-of-year portfolio, every account
    earnings: Decimal  # all accounts
    income: Decimal  # Social Security + SPIA payments + pensions, other and earned income
    after_tax: Decimal  # earnings + income - taxes (SPEC 9.2: RPM's definition, not spendable income)
    agi: Decimal
    federal: Decimal  # ordinary + LTCG + NIIT + early-withdrawal penalty
    niit: Decimal  # inside `federal`
    state: Decimal
    irmaa: Decimal  # the year's surcharge; not inside `taxes`
    rmd: Decimal  # the owners' IRAs, gross of QCDs
    inherited_rmd: Decimal
    conversion: Decimal
    aca_credit: Decimal = D(0)  # premium tax credit (SPEC 6.2)
    aca_premium: Decimal = D(0)  # net premium after the credit
    penalty: Decimal = D(0)  # early-withdrawal penalty (SPEC 8.4); inside `federal`

    @property
    def taxes(self) -> Decimal:
        return self.federal + self.state


@dataclass(frozen=True)
class Summary:
    """Lifetime figures of one case; subtracted, plan minus baseline. Lifetime = plain sums of the rounded years."""

    ending: Decimal
    ending_pv: Decimal | None
    federal_tax: Decimal  # includes NIIT and the early-withdrawal penalty
    state_tax: Decimal
    niit: Decimal
    irmaa: Decimal
    taxes_pv: Decimal  # federal + state
    after_tax_income: Decimal
    after_tax_income_pv: Decimal
    rmds: Decimal  # the owners' IRAs
    inherited_rmds: Decimal
    heirs_tax: Decimal  # heirs' tax (9.3): present value of the 10-year projection, or one year under parity; see Comparison.heirs_benefit for the sign
    aca_credit: Decimal = D(0)  # lifetime premium tax credit (SPEC 6.2)
    aca_premium: Decimal = D(0)  # lifetime net premium
    penalty: Decimal = D(0)  # lifetime early-withdrawal penalty (SPEC 8.4); inside `federal_tax`

    @property
    def taxes(self) -> Decimal:
        return self.federal_tax + self.state_tax


@dataclass(frozen=True)
class HeirsYear:
    """One year of the heirs' 10-year draw-down (SPEC 9.3), all traditional and inherited IRAs together."""

    n: int  # 1 = the year after the plan
    start: Decimal  # balance at the start of the year
    draw: Decimal
    tax: Decimal  # draw x heirs' rate, not discounted


@dataclass(frozen=True)
class Heirs:
    """SPEC 9.3 working for one case. Under the 10-year projection the taxable account bears no tax (basis step-up),
    `ira_rmd` is the first year's draw, `ira_tax` is the discounted sum and `years` holds the schedule."""

    taxable_balance: Decimal
    taxable_return: Decimal
    taxable_earnings: Decimal
    taxable_tax: Decimal
    ira_balance: Decimal  # both people's IRAs plus inherited IRAs
    ira_rmd: Decimal
    ira_tax: Decimal
    years: tuple[HeirsYear, ...] = ()

    @property
    def total(self) -> Decimal:
        return self.taxable_tax + self.ira_tax


@dataclass(frozen=True)
class YearDiff:
    year: int
    figures: Figures  # plan minus baseline
    end: dict[str, Decimal]  # per account (and "taxable"), plan minus baseline


@dataclass
class Comparison:
    plan: Projection  # both projections are trimmed to the shared years, so they match the summaries and the year table
    baseline: Projection
    plan_summary: Summary
    baseline_summary: Summary
    diff: Summary  # plan minus baseline
    plan_heirs: Heirs
    baseline_heirs: Heirs
    heirs_benefit: Decimal  # baseline heirs' tax minus plan heirs' tax (SPEC 9.3): positive = the plan leaves heirs less tax
    years: list[YearDiff]
    years_above: int  # years the plan's end-of-year portfolio is strictly above the baseline's (SPEC 9.2)
    years_below: int
    value_diff: list[Decimal]  # per year, plan minus baseline: end-of-year portfolio less the heirs' tax as if the plan ended then (9.2)
    first_year: int  # the shared window, inclusive (SPEC 9)
    last_year: int
    narrowed: bool  # the window is narrower than either scenario's own projection

    @property
    def break_even(self) -> int | None:
        """SPEC 9.2: the first year from which the plan's value is strictly above the baseline's in every year to the end."""
        year = None
        for y, d in zip((d.year for d in reversed(self.years)), reversed(self.value_diff)):
            if d <= 0:
                break
            year = y
        return year


def derive_baseline(plan: Scenario) -> Scenario:
    """SPEC 9.1: the plan with no conversions (the conversion account keeps its opening balance and its
    withdrawals), the primary Social Security benefits, and the base-only IRA withdrawal adjustments
    (added to the plan amount, same ages and growth, never below 0). Everything else is shared."""
    adj = {(n, i): x for n, i, x in plan.base_withdrawal_adjust}
    accounts = tuple(
        replace(
            a,
            withdrawals=tuple(
                replace(w, amount=max(D(0), w.amount + adj[a.name, i])) if (a.name, i) in adj else w for i, w in enumerate(a.withdrawals)
            ),
        )
        for a in plan.accounts
    )
    c = plan.conversions
    return replace(
        plan,
        accounts=accounts,
        conversions=c and replace(c, entered=(), schedule=None, fill=None),
        ss_case="primary",
        base_withdrawal_adjust=(),
    )


def figures(row: YearRow) -> Figures:
    t, h = row.tax, row.household
    earnings = sum(row.earnings.values(), D(0))
    income = sum(h.ss, D(0)) + h.ordinary + (row.spia.payment if row.spia else D(0))
    return Figures(
        end=sum(row.end.values(), D(0)),
        earnings=earnings,
        income=income,
        after_tax=earnings + income - t.total,
        agi=t.agi,
        federal=t.total - t.state.tax,
        niit=t.niit,
        state=t.state.tax,
        irmaa=row.medicare.irmaa if row.medicare else D(0),
        rmd=row.rmd - row.inherited_rmd,
        inherited_rmd=row.inherited_rmd,
        conversion=row.conversion,
        aca_credit=row.aca.credit if row.aca else D(0),
        aca_premium=row.aca.premium if row.aca else D(0),
        penalty=t.penalty,
    )


def _sub(a, b):
    """Field-wise a - b of two Figures or two Summaries (None - x is None)."""
    return type(a)(
        **{
            f.name: None if getattr(a, f.name) is None or getattr(b, f.name) is None else getattr(a, f.name) - getattr(b, f.name)
            for f in fields(a)
        }
    )


def present_value(series, factor: Decimal, round_to: Decimal) -> Decimal:
    """SPEC 9.2: year t (t = 1 for the first plan year, end-of-year timing) is divided by factor^t; the sum is
    rounded once, to `round_to`."""
    return rnd(sum((x / factor**t for t, x in enumerate(series, 1)), D(0)), round_to)


def _heirs_rates(s: Scenario, last: YearRow, settings: Settings) -> dict:
    """Each account's heirs' return: its final-year rate (the allocation's mix-weighted one) unless entered."""
    rates = {"taxable": s.taxable_return, **{a.name: a.rate for a in s.live}}
    if s.allocation:
        rates = s.allocation.rates(last.age, rates)
    return {**rates, **dict(settings.heirs_returns)}


def heirs_tax(s: Scenario, last: YearRow, settings: Settings) -> Heirs:
    """SPEC 9.3 under parity: one year of heirs' tax from the end balances of the final plan year; each step
    rounds (3.2). The traditional IRAs (inherited included) are one pool, as in RPM. A negative balance counts as 0."""
    r = lambda x: rnd(x, s.round_to)
    rate = _heirs_rates(s, last, settings)["taxable"]
    taxable = max(D(0), last.end["taxable"])
    earnings = r(taxable * rate)
    ira = sum((max(D(0), last.end[a.name]) for a in s.live if a.kind == "ira"), D(0))
    rmd = r(ira / settings.heirs_divisor)
    return Heirs(
        taxable, rate, earnings, r(earnings * (1 - s.qualified_share) * settings.heirs_rate), ira, rmd, r(rmd * settings.heirs_rate)
    )


HEIRS_YEARS = 10


def heirs_projection(s: Scenario, last: YearRow, settings: Settings, single_life: dict | None = None) -> Heirs:
    """SPEC 9.3: the heirs draw every traditional and inherited IRA over 10 years, each account growing at its
    heirs' return (4.1's average); tax is the flat rate on each year's draws, discounted to the plan's end.
    `single_life` (age -> factor) is needed for the "rmd" pattern."""
    r = lambda x: rnd(x, s.round_to)
    rates = _heirs_rates(s, last, settings)
    bal = {a.name: max(D(0), last.end[a.name]) for a in s.live if a.kind == "ira"}
    first = settings.heirs_age
    years = []
    for k in range(1, HEIRS_YEARS + 1):
        if k == HEIRS_YEARS:
            draw = dict(bal)
        elif settings.heirs_pattern == "even":
            draw = {n: r(b / (HEIRS_YEARS + 1 - k)) for n, b in bal.items()}
        else:  # the Single Life factor at the heirs' first-year age, less 1 each later year (as 7.4's stretch)
            f = single_life[str(min(first, 120))] - (k - 1)
            draw = {n: b if f < 1 else min(b, r(b / f)) for n, b in bal.items()}
        total = sum(draw.values(), D(0))
        years.append(HeirsYear(k, sum(bal.values(), D(0)), total, r(total * settings.heirs_rate)))
        bal = {n: b - draw[n] + (max(draw[n] - b, r(rates[n] * (2 * b - draw[n]) / 2)) if b > draw[n] else D(0)) for n, b in bal.items()}
    disc = s.inflation if settings.heirs_discount is None else settings.heirs_discount
    tax = present_value([y.tax for y in years], 1 + disc, s.round_to)
    start = years[0].start
    return Heirs(max(D(0), last.end["taxable"]), rates["taxable"], D(0), D(0), start, years[0].draw, tax, tuple(years))


def _heirs(s: Scenario, last: YearRow, settings: Settings, parity: bool, data_for=None) -> Heirs:
    """The heirs' tax of 9.3 as if the plan ended with `last`: the one-year estimate under parity, else the 10-year projection."""
    if parity:
        return heirs_tax(s, last, settings)
    table = None
    if settings.heirs_pattern == "rmd":  # reference data is needed only for the Single Life factors
        table = (data_for or s.data)(last.year)["inherited"]["single_life"]
    return heirs_projection(s, last, settings, table)


def summarize(
    s: Scenario, proj: Projection, settings: Settings | None = None, parity: bool | None = None, data_for=None
) -> tuple[Summary, Heirs]:
    """Lifetime figures of one projection. PV (SPEC 9.2): divide year t by ((1 + inflation) x (1 + discount rate))^t,
    t = N for the ending portfolio. `parity` (default `s.parity`) is P3: flows at the discount rate alone, the
    ending portfolio by inflation alone, and no ending PV for the baseline (see `compare`). Parity also keeps
    RPM's one-year heirs' estimate; otherwise the heirs' tax is the 10-year projection (9.3)."""
    settings = settings or Settings()
    parity = s.parity if parity is None else parity
    figs = [figures(r) for r in proj.rows]
    n, up, disc = len(figs), 1 + s.inflation, 1 + settings.discount_rate
    flow = disc if parity else up * disc
    pv = lambda xs: present_value(xs, flow, s.round_to)
    total = lambda name: sum((getattr(f, name) for f in figs), D(0))
    heirs = _heirs(s, proj.rows[-1], settings, parity, data_for)
    ending = figs[-1].end
    return Summary(
        ending=ending,
        ending_pv=rnd(ending / (up if parity else flow) ** n, s.round_to),
        federal_tax=total("federal"),
        state_tax=total("state"),
        niit=total("niit"),
        irmaa=total("irmaa"),
        taxes_pv=pv([f.taxes for f in figs]),
        after_tax_income=total("after_tax"),
        after_tax_income_pv=pv([f.after_tax for f in figs]),
        rmds=total("rmd"),
        inherited_rmds=total("inherited_rmd"),
        heirs_tax=heirs.total,
        aca_credit=total("aca_credit"),
        aca_premium=total("aca_premium"),
        penalty=total("penalty"),
    ), heirs


def compare(plan: Scenario, baseline: Scenario | None = None, settings: Settings | None = None, data_for=None) -> Comparison:
    """Project both cases and compare them, plan minus baseline. `baseline=None` derives it from the plan
    (SPEC 9.1). Passing any second scenario diffs two arbitrary scenarios: the first minus the second. They may
    start in different years or run different lengths (a death age also shortens a horizon): both projections
    are trimmed to the years they share, and the summaries, the year table, `Comparison.plan`, and
    `Comparison.baseline` all cover only those. PV anchors at the first shared year; the ending balance and
    the heirs' tax come from the last. `narrowed` says whether the window cuts either projection short.
    Raises ValueError when the two share no year. The PV convention (parity P3) follows `plan.parity`; P3's
    missing baseline PV applies only to the derived baseline."""
    base = derive_baseline(plan) if baseline is None else baseline
    settings = settings or Settings()
    known = {"taxable", *(a.name for s in (plan, base) for a in s.accounts)}
    if unknown := {n for n, _ in settings.heirs_returns} - known:
        raise ValueError(f"heirs' return for unknown accounts: {sorted(unknown)}")
    pp, bp = project(plan, data_for), project(base, data_for)
    first = max(pp.rows[0].year, bp.rows[0].year)
    last = min(pp.rows[-1].year, bp.rows[-1].year)
    if first > last:
        raise ValueError(f"scenarios share no year: {pp.rows[0].year} to {pp.rows[-1].year} and {bp.rows[0].year} to {bp.rows[-1].year}")
    narrowed = any(len(p.rows) != last - first + 1 for p in (pp, bp))
    pp, bp = (replace(p, rows=[r for r in p.rows if first <= r.year <= last]) for p in (pp, bp))
    ps, ph = summarize(plan, pp, settings, plan.parity, data_for)
    bs, bh = summarize(base, bp, settings, plan.parity, data_for)

    def value(s, rows):  # 9.2: the heirs are younger by the years the plan would still have to run (the "rmd" pattern's age)
        at = lambda r: replace(settings, heirs_age=max(0, settings.heirs_age - (last - r.year)))
        return [sum(r.end.values(), D(0)) - _heirs(s, r, at(r), plan.parity, data_for).total for r in rows]

    names = ["taxable", *dict.fromkeys(a.name for sc in (plan, base) for a in sc.live)]
    years = [
        YearDiff(p.year, _sub(figures(p), figures(b)), {n: p.end.get(n, D(0)) - b.end.get(n, D(0)) for n in names})
        for p, b in zip(pp.rows, bp.rows)
    ]
    return Comparison(
        pp,
        bp,
        ps,
        bs,
        _sub(ps, bs),
        ph,
        bh,
        bh.total - ph.total,
        years,
        sum(d.figures.end > 0 for d in years),
        sum(d.figures.end < 0 for d in years),
        [p - b for p, b in zip(value(plan, pp.rows), value(base, bp.rows))],
        first,
        last,
        narrowed,
    )
