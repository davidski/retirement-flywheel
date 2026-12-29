"""View models: what each tab shows, computed from an engine Comparison. Pure, no I/O.

Dollars: views default to today's dollars, the nominal amount divided by (1 + inflation) ^ (years since the first
plan year). The engine stays nominal; the Roth conversions tab always shows nominal figures, because bracket
thresholds are the tax law's dollars of that year.
"""

import csv
import io
from dataclasses import dataclass
from decimal import Decimal

from app import charts, form
from app.form import _year_data
from engine import Scenario, YearRow, rnd, sweep
from engine.compare import _sub

D = Decimal
ZERO = D(0)


@dataclass(frozen=True)
class Dollars:
    nominal: bool
    inflation: Decimal

    def __call__(self, x, i: int) -> Decimal:
        return x if self.nominal else x / (1 + self.inflation) ** i

    @property
    def label(self) -> str:
        return "Nominal dollars" if self.nominal else "Today's dollars"


def brackets(s: Scenario, year: int, mfj: bool):
    return _year_data(year, s.federal_index, s.round_to)["federal"]["brackets"]["mfj" if mfj else "single"]


def marginal(s: Scenario, row: YearRow) -> Decimal:
    """Rate of the highest ordinary bracket with income (SPEC 9.2); 0 with none."""
    ot = row.tax.ordinary_taxable
    return max((r for lo, r in brackets(s, row.year, row.household.mfj) if lo <= ot), default=ZERO) if ot > 0 else ZERO


def figs(s: Scenario, rows: list[YearRow], dol: Dollars) -> list[dict]:
    """One dict per year with every figure a table, chart or the CSV uses, in the view's dollars."""
    out = []
    for i, r in enumerate(rows):
        h, t, d = r.household, r.tax, (lambda x, i=i: dol(x, i))
        irmaa = r.medicare.irmaa if r.medicare else ZERO
        irmaa_in = irmaa if s.medicare and s.medicare.irmaa_in_expenses else ZERO
        fed = t.total - t.state.tax
        guaranteed = sum(h.ss, ZERO) + h.ordinary + (r.spia.payment if r.spia else ZERO)
        start, end = sum(r.start.values(), ZERO), sum(r.end.values(), ZERO)
        spend = r.living_expenses + r.temporary_expenses
        out.append(
            {
                "year": r.year,
                "age": r.age,
                "ages": " and ".join(str(r.year - p.birth_year) if a else "deceased" for p, a in zip(s.people, h.alive)),
                "start": d(start),
                "end": d(end),
                "taxable_end": d(r.end["taxable"]),
                "acct_end": {k: d(v) for k, v in r.end.items()},
                "acct_start": {k: d(v) for k, v in r.start.items()},
                "earnings": d(sum(r.earnings.values(), ZERO)),
                "conversion": d(r.conversion),
                "rmd": d(r.rmd),
                "scheduled": d(r.scheduled),
                "automatic": d(r.automatic),
                "ss": d(sum(h.ss, ZERO)),
                "pension": d(h.pension),
                "other": d(h.other),
                "earned": d(h.earned),
                "other_income": d(h.ordinary),
                "interest": d(r.interest + r.qualified_dividends),
                "spending": d(spend - irmaa_in),
                "living": d(r.living_expenses - irmaa_in),
                "temporary": d(r.temporary_expenses),
                "irmaa_paid": d(irmaa_in),
                "premiums": d(r.medicare.premiums if r.medicare else ZERO),
                "agi": d(t.agi),
                "taxable_income": d(t.taxable_income),
                "federal": d(fed),
                "state": d(t.state.tax),
                "niit": d(t.niit),
                "taxes": d(t.total),
                "irmaa": d(irmaa),
                "tier": r.medicare.tier if r.medicare else 0,
                "avg_rate": fed / t.taxable_income if t.taxable_income > 0 else ZERO,
                "marginal": marginal(s, r),
                "wrate": (spend + t.total - guaranteed - r.interest - r.qualified_dividends) / start if start > 0 else ZERO,
                "net_taxable": d(r.end["taxable"] - r.start["taxable"]),
            }
        )
    return out


def _cell(kind, x, unit=D(1)):
    if kind == "text":
        return str(x)
    if kind == "pct":
        return f"{x * 100:.1f}%"
    x = round(rnd(x, unit))  # deflated amounts show to Round_To, as the engine's own figures are
    return "0" if x == 0 else f"{x:,}".replace("-", "−")


@dataclass
class Table:
    headers: list[str]
    rows: list[list[str]]
    right: set  # column indexes that are numbers


def column_sets(s: Scenario) -> dict[str, tuple[str, list[tuple[str, str, str]]]]:
    """name -> (label, [(figure key, header, kind)]). Account columns come from `acct_end:<name>` keys."""
    names = [k for k in ("taxable", *(a.name for a in s.accounts))]
    pretty = lambda k: "Taxable" if k == "taxable" else k
    first = [("year", "Year", "text"), ("ages", "Ages", "text")]
    return {
        "overview": (
            "Overview",
            first
            + [
                ("conversion", "Conversion", "money"),
                ("rmd", "RMDs", "money"),
                ("taxes", "Tax", "money"),
                ("irmaa", "IRMAA", "money"),
                ("end", "Portfolio", "money"),
                ("vs", "Plan minus baseline", "money"),
            ],
        ),
        "taxes": (
            "Taxes",
            first
            + [
                ("agi", "AGI", "money"),
                ("taxable_income", "Taxable income", "money"),
                ("federal", "Federal tax", "money"),
                ("state", "State tax", "money"),
                ("avg_rate", "Average rate", "pct"),
                ("marginal", "Marginal rate", "pct"),
                ("irmaa", "IRMAA", "money"),
            ],
        ),
        "income": (
            "Income",
            first
            + [
                ("ss", "Social Security", "money"),
                ("other_income", "Pensions, other, earned", "money"),
                ("interest", "Interest and dividends", "money"),
                ("rmd", "RMDs", "money"),
                ("scheduled", "Withdrawals", "money"),
                ("automatic", "Automatic withdrawals", "money"),
                ("spending", "Expenses", "money"),
                ("net_taxable", "Net to taxable", "money"),
            ],
        ),
        "accounts": ("Accounts", first + [(f"acct_end:{k}", f"{pretty(k)}, end", "money") for k in names] + [("end", "Total", "money")]),
    }


def year_table(s: Scenario, plan: list[dict], base: list[dict], which: str) -> Table:
    cols = column_sets(s)[which][1]
    rows = []
    for p, b in zip(plan, base):
        p = {**p, "vs": p["end"] - b["end"]}
        rows.append([_cell(kind, p["acct_end"][k.split(":")[1]] if k.startswith("acct_end:") else p[k], s.round_to) for k, _, kind in cols])
    return Table([h for _, h, _ in cols], rows, {i for i, (_, _, kind) in enumerate(cols) if kind != "text"})


def csv_text(s: Scenario, plan: list[dict], base: list[dict], dol: Dollars) -> str:
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    cols = [
        ("year", "Year"),
        ("age", "Age of person 1"),
        ("conversion", "Roth conversion"),
        ("rmd", "RMDs"),
        ("scheduled", "Scheduled withdrawals"),
        ("automatic", "Automatic withdrawals"),
        ("ss", "Social Security"),
        ("other_income", "Pensions, other and earned income"),
        ("interest", "Interest and dividends"),
        ("spending", "Living expenses"),
        ("agi", "AGI"),
        ("taxable_income", "Taxable income"),
        ("federal", "Federal tax"),
        ("state", "State tax"),
        ("irmaa", "IRMAA"),
        ("end", "Portfolio at year end"),
    ]
    w.writerow([h for _, h in cols] + ["Baseline portfolio at year end", "Dollars"])
    num = lambda x: x if isinstance(x, int) else f"{x:.2f}"
    for p, b in zip(plan, base):
        w.writerow([num(p[k]) for k, _ in cols] + [num(b["end"]), dol.label])
    return out.getvalue()


# --- Year detail ---------------------------------------------------------------------------------------------


def detail(s: Scenario, rows: list[YearRow], plan: list[dict], i: int, dol: Dollars) -> dict:
    """One year: money in and out, each account's start-to-end walk, and the tax-return lines. Figures are the
    year's `figs` (the view's dollars)."""
    f, r = plan[i], rows[i]
    h = r.household
    d = lambda x: dol(x, i)
    inn = [
        ("Social Security", f["ss"]),
        ("Pensions", d(h.pension)),
        ("Other income", d(h.other)),
        ("Earned income", d(h.earned)),
        ("Interest and dividends (taxable account earnings)", d(r.earnings["taxable"])),
        ("RMDs", f["rmd"]),
        ("Scheduled withdrawals", f["scheduled"]),
        ("Automatic withdrawals", f["automatic"]),
    ]
    out = [
        ("Living expenses", f["living"]),
        ("Temporary expenses", f["temporary"]),
        ("Medicare surcharge (IRMAA)", f["irmaa_paid"]),
        ("Medicare premiums", f["premiums"]),
        ("Federal tax", f["federal"]),
        ("State tax", f["state"]),
        ("Contributions to accounts", d(r.contributions)),
    ]
    keep = lambda lines: [(a, x) for a, x in lines if x != 0 or a in ("Social Security", "Living expenses", "Federal tax")]
    inn, out = keep(inn), keep(out)
    names = list(r.start)
    conv = {n: ZERO for n in names}
    if s.conversions:
        conv[s.conversions.source], conv[s.conversions.target] = -d(r.conversion), d(r.conversion)
    flows = {n: d(r.flows[n]) for n in names}
    walk = {
        "Start of year": f["acct_start"],
        "Roth conversion": conv,
        "Withdrawals, deposits and cash flow": {n: flows[n] - conv[n] for n in names},
        "Earnings": {n: d(r.earnings[n]) for n in names},
        "Tax paid": {n: -d(r.tax.total) if n == "taxable" else ZERO for n in names},
        "End of year": f["acct_end"],
    }
    t = r.tax
    ret = [
        ("Social Security received", f["ss"]),
        ("Taxable part of Social Security", d(h.ss_taxable)),
        ("Roth conversion", f["conversion"]),
        ("Adjusted gross income", f["agi"]),
        ("Deduction", d(t.deduction)),
        ("Taxable income", f["taxable_income"]),
        ("Tax on ordinary income", d(t.ordinary_tax)),
        ("Tax on qualified dividends", d(t.qd_tax)),
        ("Net investment income tax", f["niit"]),
        ("Federal tax", f["federal"]),
        ("State tax", f["state"]),
        ("Marginal federal rate", f["marginal"]),
    ]
    return {
        "year": r.year,
        "ages": f["ages"],
        "in": inn,
        "out": out,
        "total_in": sum((x for _, x in inn), ZERO),
        "total_out": sum((x for _, x in out), ZERO),
        "net": f["net_taxable"],
        "names": names,
        "walk": walk,
        "tax_lines": ret,
        "irmaa_tier": r.medicare.tier if r.medicare else None,
    }


# --- Roth conversions ----------------------------------------------------------------------------------------


def conversion_rows(s: Scenario, rows: list[YearRow]) -> list[dict]:
    """Nominal figures per year for the conversions grid: where the conversion sits in the federal brackets."""
    c = s.conversions
    out = []
    for r in rows:
        br = brackets(s, r.year, r.household.mfj)
        ot = r.tax.ordinary_taxable
        k = max((j for j, (lo, _) in enumerate(br) if lo <= ot), default=0)
        top_rate = br[k][1]
        room = br[k + 1][0] - ot if k + 1 < len(br) else None
        dom = br[4][0]  # bar runs from 0 to where the 32% bracket starts
        conv = min(r.conversion, ot)  # the deduction shelters part of a conversion; only the rest sits in the brackets
        other = ot - conv
        out.append(
            {
                "year": r.year,
                "age": r.age,
                "conversion": r.conversion,
                "taxable_conversion": conv,
                "rate": top_rate,
                "room": room,
                "agi": r.tax.agi,
                "source": r.end[c.source] if c else None,
                "target": r.end[c.target] if c else None,
                "ordinary": other,
                "bar_other": float(min(other, dom) / dom),
                "bar_conv": float(min(conv, max(dom - other, ZERO)) / dom),
                "over": ot > dom,
                "ticks": [(float(lo / dom), rate) for lo, rate in br[1:4]],
            }
        )
    return out


# --- Results ---------------------------------------------------------------------------------------------------

CHARTS = {
    "balance": "Portfolio balance",
    "accounts": "Balance by account",
    "cashflow": "Income and expenses",
    "taxes": "Taxes and rates",
    "wrate": "Withdrawal rate",
}


def marks(s: Scenario, rows: list[YearRow]) -> list[tuple[int, str]]:
    """Age ruler: Social Security claims, the first RMD and deaths, by person 1's age."""
    p1 = s.people[0].birth_year
    two = len(s.people) > 1
    out = []
    for b in s.ss if s.ss_case == "primary" else s.ss_alt if s.ss_case == "alternate" else ():
        out.append(
            (
                s.people[b.owner].birth_year + b.claim_age - p1,
                f"{'Person ' + str(b.owner + 1) if two else 'You'} claim{'s' if two else ''} Social Security",
            )
        )
    if first := next((r for r in rows if r.rmd > 0), None):
        out.append((first.age, "First RMD"))
    for i, p in enumerate(s.people):
        if p.death_age is not None and (rows[-1].year >= p.birth_year + p.death_age):
            out.append((p.birth_year + p.death_age - p1, f"Person {i + 1} dies" if two else "Death"))
    return [m for m in out if rows[0].age <= m[0] <= rows[-1].age]


def chart(which: str, s: Scenario, rows, base_rows, plan: list[dict], base: list[dict]):
    ages, years = [f["age"] for f in plan], [f["year"] for f in plan]
    fl = lambda key, src=plan: [float(f[key]) for f in src]
    if which == "accounts":
        names = ["taxable", *(a.name for a in s.accounts)]
        return charts.stacked(ages, years, {("Taxable" if k == "taxable" else k): [float(f["acct_end"][k]) for f in plan] for k in names})
    if which == "cashflow":
        return charts.cashflow(
            ages,
            years,
            {
                "Social Security": fl("ss"),
                "Pensions, other, earned": fl("other_income"),
                "Interest and dividends": fl("interest"),
                "Withdrawals and RMDs": [float(f["rmd"] + f["scheduled"] + f["automatic"]) for f in plan],
            },
            {"Living expenses": [float(f["spending"] + f["irmaa_paid"]) for f in plan], "Taxes": fl("taxes")},
        )
    if which == "taxes":
        return charts.taxes(ages, years, fl("federal"), fl("state"), fl("avg_rate"), fl("marginal"))
    if which == "wrate":
        return charts.rate(ages, years, fl("wrate"), fl("wrate", base))
    return charts.balance(ages, years, fl("end"), fl("end", base), marks(s, rows))


# --- Summary strip and Compare ---------------------------------------------------------------------------------


def signed(x) -> str:
    x = round(x)
    return "0" if x == 0 else f"{'+' if x > 0 else '−'}{abs(x):,}"


def strip(cmp, s: Scenario, nominal: bool) -> list[dict]:
    """Plan minus baseline, the figures that stay above every tab. `good` = +1 when more is better, -1 when less is."""
    d = cmp.diff
    items = [
        ("Ending portfolio", d.ending if nominal else d.ending_pv, 1),
        ("Lifetime tax", d.taxes if nominal else d.taxes_pv, -1),
        ("After-tax income", d.after_tax_income if nominal else d.after_tax_income_pv, 1),
        ("Heirs' tax avoided", cmp.heirs_benefit, 1),
    ]
    return [{"label": a, "value": signed(x or ZERO), "bad": bool(x) and (x > 0) != (g > 0)} for a, x, g in items] + [
        {"label": "Years ahead of baseline", "value": f"{cmp.years_above} of {len(cmp.years)}", "bad": False}
    ]


def summary_rows(cmp) -> list[tuple[str, str, str, str]]:
    p, b, d = cmp.plan_summary, cmp.baseline_summary, cmp.diff
    f = lambda x: "not available" if x is None else f"{round(x):,}".replace("-", "−")
    rows = [
        ("Ending portfolio", "ending"),
        ("Ending portfolio, present value", "ending_pv"),
        ("Federal tax, lifetime", "federal_tax"),
        ("State tax, lifetime", "state_tax"),
        ("Federal and state tax, present value", "taxes_pv"),
        ("Medicare surcharges, lifetime (not in taxes)", "irmaa"),
        ("After-tax income, lifetime", "after_tax_income"),
        ("After-tax income, present value", "after_tax_income_pv"),
        ("RMDs from your IRAs, lifetime", "rmds"),
        (
            "Heirs' tax, 10 years after the plan, present value" if cmp.plan_heirs.years else "Heirs' tax, the year after the plan",
            "heirs_tax",
        ),
    ]
    return [
        (a, f(getattr(p, k)), f(getattr(b, k)), signed(getattr(d, k)) if getattr(d, k) is not None else "not available") for a, k in rows
    ]


# --- Sweep -----------------------------------------------------------------------------------------------------

SWEEP_MEASURES = {  # Outcome field -> (name, unit); years are counts, the rest present value (SPEC 9.5)
    "ending": ("Ending portfolio", "$"),
    "taxes": ("Lifetime tax with Medicare surcharges", "$"),
    "after_tax": ("After-tax income", "$"),
    "heirs_tax": ("Heirs' tax", "$"),
    "net": ("Ending portfolio less heirs' tax", "$"),
    "irmaa_years": ("Years with a Medicare surcharge", "years"),
    "aca_years": ("Years without the ACA credit", "years"),
}


def sweep_measures(s: Scenario) -> dict[str, tuple[str, str]]:
    """The measures that mean something for this plan: the Medicare and ACA counts need their inputs."""
    return {
        k: m
        for k, m in SWEEP_MEASURES.items()
        if (k != "irmaa_years" or s.medicare) and (k != "aca_years" or (s.medicare and s.medicare.aca))
    }


def sweep_view(s: Scenario, sw: sweep.Sweep, current: sweep.Outcome) -> dict:
    """Rows, charts and the baseline line for the Sweep tab. `current` is the plan as it stands, for its own row
    when no target is the plan (entered amounts, a calculated schedule, a fill over other ages)."""
    measures = sweep_measures(s)
    c = s.conversions
    f = c.fill if c else None
    mine = None  # the target the plan already is: the same fill over the same ages, or no conversions at all
    if f and (f.start_age, f.end_age) == (sw.start_age, sw.end_age):
        mine = (f.kind, f.value)
    elif c and not (f or c.schedule or any(a for _, a in c.entered)):
        mine = sweep.NO_FILL
    best = {}
    for m in measures:
        vals = [getattr(r.diff, m) for r in sw.rows]
        if len(set(vals)) > 1:  # a measure no target moves has no best
            best[m] = sw.best(m).target
    cells = lambda d: [(signed(getattr(d, m)), bool(getattr(d, m)) and (getattr(d, m) > 0) != sweep.HIGHER_IS_BETTER[m]) for m in measures]
    rows = [
        dict(
            key=form.fill_key(r.target) if r.target[0] else "none",
            name="No fill" if r.target[0] is None else form.FILL_NAMES[form.fill_key(r.target)][1],
            long="No conversions" if r.target[0] is None else form.FILL_NAMES[form.fill_key(r.target)][0],
            cells=cells(r.diff),
            best=[m for m, t in best.items() if t == r.target],
            current=r.target == mine,
        )
        for r in sw.rows
    ]
    if mine is None:
        rows.insert(
            0,
            dict(
                key=None, name="Current plan", long="The plan as it stands", cells=cells(_sub(current, sw.baseline)), best=[], current=True
            ),
        )
    money_fmt = lambda x: charts.money(x)
    years_fmt = lambda x: f"{'−' if x < 0 else ''}{abs(x):g}"
    names = [r["name"] for r in rows if r["key"]]
    out = {}
    for m, (what, unit) in measures.items():
        vals = [float(getattr(r.diff, m)) for r in sw.rows]
        i = next((i for i, r in enumerate(sw.rows) if best.get(m) == r.target), None)
        out[m] = charts.sweep(names, vals, money_fmt if unit == "$" else years_fmt, i, sweep.HIGHER_IS_BETTER[m], what)
    b = sw.baseline
    line = (
        f"Baseline: ending portfolio {b.ending:,}, lifetime tax {b.taxes:,}, after-tax income {b.after_tax:,}, heirs' tax {b.heirs_tax:,}."
    )
    return dict(measures=measures, rows=rows, charts=out, baseline=line, start_age=sw.start_age, end_age=sw.end_age)
