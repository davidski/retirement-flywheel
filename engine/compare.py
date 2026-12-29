"""Scenario comparison and summary metrics (SPEC 9, 9.1-9.3; present value in 9.2, parity P3).

Every difference is plan minus baseline (V33). The one exception is `Comparison.heirs_benefit`, which keeps
its SPEC 9.3 sign: baseline heirs' tax minus plan heirs' tax. No I/O.
"""

from dataclasses import dataclass, fields, replace
from decimal import Decimal

from .core import Projection, Scenario, YearRow, _bad_type, project
from .tax import rnd

D = Decimal


@dataclass(frozen=True)
class Settings:
    """Output inputs shared by both cases (SPEC 9.2, 9.3). RPM keeps the heirs' two on its Results sheet."""

    discount_rate: Decimal = D("0.03")  # real rate (SPEC 9.2); parity P3 applies it as if nominal
    heirs_rate: Decimal = D("0.20")  # flat heirs' tax rate
    heirs_divisor: Decimal = D("14.8")  # heirs' RMD divisor for the traditional IRAs
    heirs_returns: tuple[
        tuple[str, Decimal], ...
    ] = ()  # account or "taxable" -> heirs' return; default: its final-year rate. Only the taxable one feeds a tax (9.3)

    def __post_init__(self):
        names = [n for n, _ in self.heirs_returns]
        if (bad := _bad_type(self, Settings, "settings")) or not (
            self.discount_rate > -1
            and 0 <= self.heirs_rate <= 1
            and self.heirs_divisor > 0
            and len(set(names)) == len(names)
            and all(x > -1 for _, x in self.heirs_returns)
        ):
            raise ValueError(f"invalid settings{f' at {bad}' if bad else ''}: {self}")


@dataclass(frozen=True)
class Figures:
    """One year of one case; subtracted, plan minus baseline. `taxes` = federal (incl. NIIT) + state."""

    end: Decimal  # end-of-year portfolio, every account
    earnings: Decimal  # all accounts
    income: Decimal  # Social Security + SPIA payments + pensions, other and earned income
    after_tax: Decimal  # earnings + income - taxes (SPEC 9.2: RPM's definition, not spendable income)
    agi: Decimal
    federal: Decimal  # ordinary + LTCG + NIIT
    niit: Decimal  # inside `federal`
    state: Decimal
    irmaa: Decimal  # the year's surcharge; not inside `taxes`
    rmd: Decimal  # the owners' IRAs, gross of QCDs
    inherited_rmd: Decimal
    conversion: Decimal
    aca_credit: Decimal = D(0)  # premium tax credit (SPEC 6.2)
    aca_premium: Decimal = D(0)  # net premium after the credit

    @property
    def taxes(self) -> Decimal:
        return self.federal + self.state


@dataclass(frozen=True)
class Summary:
    """Lifetime figures of one case; subtracted, plan minus baseline. Lifetime = plain sums of the rounded years."""

    ending: Decimal
    ending_pv: Decimal | None  # None: parity P3 has no baseline PV
    federal_tax: Decimal  # includes NIIT
    state_tax: Decimal
    niit: Decimal
    irmaa: Decimal
    taxes_pv: Decimal  # federal + state
    after_tax_income: Decimal
    after_tax_income_pv: Decimal
    rmds: Decimal  # the owners' IRAs
    inherited_rmds: Decimal
    heirs_tax: Decimal  # one year of heirs' tax (9.3); see Comparison.heirs_benefit for the sign
    aca_credit: Decimal = D(0)  # lifetime premium tax credit (SPEC 6.2)
    aca_premium: Decimal = D(0)  # lifetime net premium

    @property
    def taxes(self) -> Decimal:
        return self.federal_tax + self.state_tax


@dataclass(frozen=True)
class Heirs:
    """SPEC 9.3 working for one case."""

    taxable_balance: Decimal
    taxable_return: Decimal
    taxable_earnings: Decimal
    taxable_tax: Decimal
    ira_balance: Decimal  # both people's IRAs plus inherited IRAs
    ira_rmd: Decimal
    ira_tax: Decimal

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
    plan: Projection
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


def derive_baseline(plan: Scenario) -> Scenario:
    """SPEC 9.1: the plan with no conversions (the conversion account keeps its opening balance and its
    withdrawals), the baseline's default Social Security if set, and the base-only IRA withdrawal adjustments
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
        conversions=c and replace(c, entered=(), schedule=None),
        ss=plan.ss if plan.ss_baseline is None else plan.ss_baseline,
        ss_baseline=None,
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


def heirs_tax(s: Scenario, last: YearRow, settings: Settings) -> Heirs:
    """SPEC 9.3, from the end balances of the final plan year; each step rounds (3.2). The traditional IRAs
    (inherited included) are one pool, as in RPM. A negative balance counts as 0."""
    r = lambda x: rnd(x, s.round_to)
    rates = {"taxable": s.taxable_return, **{a.name: a.rate for a in s.accounts}}
    if s.allocation:
        rates = s.allocation.rates(last.age, rates)
    rate = {**rates, **dict(settings.heirs_returns)}["taxable"]
    taxable = max(D(0), last.end["taxable"])
    earnings = r(taxable * rate)
    ira = sum((max(D(0), last.end[a.name]) for a in s.accounts if a.kind == "ira"), D(0))
    rmd = r(ira / settings.heirs_divisor)
    return Heirs(
        taxable, rate, earnings, r(earnings * (1 - s.qualified_share) * settings.heirs_rate), ira, rmd, r(rmd * settings.heirs_rate)
    )


def summarize(s: Scenario, proj: Projection, settings: Settings | None = None, parity: bool | None = None) -> tuple[Summary, Heirs]:
    """Lifetime figures of one projection. PV (SPEC 9.2): divide year t by ((1 + inflation) x (1 + discount rate))^t,
    t = N for the ending portfolio. `parity` (default `s.parity`) is P3: flows at the discount rate alone, the
    ending portfolio by inflation alone, and no ending PV for the baseline (see `compare`)."""
    settings = settings or Settings()
    parity = s.parity if parity is None else parity
    figs = [figures(r) for r in proj.rows]
    n, up, disc = len(figs), 1 + s.inflation, 1 + settings.discount_rate
    flow = disc if parity else up * disc
    pv = lambda xs: present_value(xs, flow, s.round_to)
    total = lambda name: sum((getattr(f, name) for f in figs), D(0))
    heirs = heirs_tax(s, proj.rows[-1], settings)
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
    ), heirs


def compare(plan: Scenario, baseline: Scenario | None = None, settings: Settings | None = None, data_for=None) -> Comparison:
    """Project both cases and compare them, plan minus baseline. `baseline=None` derives it from the plan
    (SPEC 9.1). Passing any second scenario diffs two arbitrary scenarios: the first minus the second. They
    must start in the same year and run the same number of years (also after deaths shorten a horizon), so
    the summary and the year table cover the same years. The PV convention (parity P3) follows `plan.parity`."""
    base = derive_baseline(plan) if baseline is None else baseline
    if (base.start_year, base.years) != (plan.start_year, plan.years):
        raise ValueError(
            f"scenarios must start in the same year and run the same number of years: "
            f"{plan.start_year} for {plan.years} and {base.start_year} for {base.years}"
        )
    settings = settings or Settings()
    known = {"taxable", *(a.name for s in (plan, base) for a in s.accounts)}
    if unknown := {n for n, _ in settings.heirs_returns} - known:
        raise ValueError(f"heirs' return for unknown accounts: {sorted(unknown)}")
    pp, bp = project(plan, data_for), project(base, data_for)
    if len(pp.rows) != len(bp.rows):  # a death age ends a plan early (SPEC 3)
        raise ValueError(f"scenarios project different numbers of years: {len(pp.rows)} and {len(bp.rows)}")
    ps, ph = summarize(plan, pp, settings, plan.parity)
    bs, bh = summarize(base, bp, settings, plan.parity)
    if plan.parity:  # P3: the ending portfolio's PV exists for the plan only
        bs = replace(bs, ending_pv=None)

    names = ["taxable", *dict.fromkeys(a.name for sc in (plan, base) for a in sc.accounts)]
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
    )
