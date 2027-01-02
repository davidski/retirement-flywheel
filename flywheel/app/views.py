"""View models: what each tab shows, computed from an engine Comparison. Pure, no I/O.

Dollars: views default to today's dollars, the nominal amount divided by (1 + inflation) ^ (years since the plan's
first year; a comparison's rows may start later, so the exponent is the row's year less the plan's start year). The
engine stays nominal; the Roth conversions tab always shows nominal figures, because bracket thresholds are the tax
law's dollars of that year.
"""

import csv
import dataclasses
import io
import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from html import escape

from flywheel.app import charts, form, notes
from flywheel.engine import Scenario, YearRow, rnd, sweep
from flywheel.engine.compare import _sub
from flywheel.engine.conversions import Fill
from flywheel.engine.income import first_benefit
from flywheel.engine.inherited import arrives
from flywheel.engine.medicare import ACA_HIGH, ACA_LOW, aca_eligible_years, poverty_guideline
from flywheel.engine.tax import year_data

D = Decimal
ZERO = D(0)


@dataclass(frozen=True)
class Dollars:
    nominal: bool
    inflation: Decimal

    def __call__(self, x, years: int) -> Decimal:  # years since the plan's first year
        return x if self.nominal else x / (1 + self.inflation) ** years

    @property
    def label(self) -> str:
        return "Nominal dollars" if self.nominal else "Today's dollars"


def brackets(s: Scenario, year: int, mfj: bool):
    return year_data(year, s.federal_index, s.round_to, s.law_change)["federal"]["brackets"]["mfj" if mfj else "single"]


def marginal(s: Scenario, row: YearRow) -> Decimal:
    """Rate of the highest ordinary bracket with income (SPEC 9.2); 0 with none."""
    ot = row.tax.ordinary_taxable
    return max((r for lo, r in brackets(s, row.year, row.household.mfj) if lo <= ot), default=ZERO) if ot > 0 else ZERO


def ages_text(s: Scenario, r: YearRow, sep: str = " and ") -> str:
    """Each person's age in the row's year, "deceased" for one who has died."""
    return sep.join(str(r.year - p.birth_year) if a else "deceased" for p, a in zip(s.people, r.household.alive))


def figs(s: Scenario, rows: list[YearRow], dol: Dollars) -> list[dict]:
    """One dict per year with every figure a table, chart or the CSV uses, in the view's dollars."""
    out = []
    for r in rows:
        h, t, d = r.household, r.tax, (lambda x, k=r.year - s.start_year: dol(x, k))
        irmaa = r.medicare.irmaa if r.medicare else ZERO
        irmaa_in = irmaa if s.medicare and s.medicare.irmaa_in_expenses else ZERO
        fed = t.total - t.state.tax
        guaranteed = sum(h.ss, ZERO) + h.ordinary + (r.spia.payment if r.spia else ZERO)
        start, end = sum(r.start.values(), ZERO), sum(r.end.values(), ZERO)
        spend = r.living_expenses + r.temporary_expenses
        aca = r.aca
        aca_paid = aca.premium if aca and s.aca.in_expenses else ZERO
        out.append(
            {
                "year": r.year,
                "age": r.age,
                "ages": ages_text(s, r),
                "start": d(start),
                "end": d(end),
                "taxable_end": d(r.end["taxable"]),
                "acct_end": {k: d(v) for k, v in r.end.items()},
                "acct_start": {k: d(v) for k, v in r.start.items()},
                "earnings": d(sum(r.earnings.values(), ZERO)),
                "conversion": d(r.conversion),
                "rmd": d(r.rmd),
                "inherited_rmd": d(r.inherited_rmd),
                "ss_taxable": d(h.ss_taxable),
                "expense_share": (spend + aca_paid) / start if start > 0 else None,  # undefined with no start balance
                "scheduled": d(r.scheduled),
                "qcd": d(r.qcd),
                "spia": d(r.spia.payment if r.spia else ZERO),
                "event_net": d(r.events.net if r.events else ZERO),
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
                "aca_benchmark": d(aca.benchmark if aca else ZERO),
                **{f"aca_eligible_{i}": "Yes" if r.aca_eligible[i] else "" for i in range(len(r.aca_eligible))},
                "aca_credit": d(aca.credit if aca else ZERO),
                "aca_premium": d(aca.premium if aca else ZERO),
                "aca_paid": d(aca_paid),
                "agi": d(t.agi),
                "taxable_income": d(t.taxable_income),
                "federal": d(fed),
                "state": d(t.state.tax),
                "niit": d(t.niit),
                "penalty": d(t.penalty),
                "taxes": d(t.total),
                "irmaa": d(irmaa),
                "tier": r.medicare.tier if r.medicare else 0,
                "avg_rate": fed / t.taxable_income if t.taxable_income > 0 else ZERO,
                "marginal": marginal(s, r),
                "wrate": (spend + aca_paid + t.total - guaranteed - r.interest - r.qualified_dividends) / start if start > 0 else ZERO,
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
    years: list[int] = field(default_factory=list)  # the year of each row
    bad: set = field(default_factory=set)  # (row, column) of unfavourable differences (SPEC 9.2)


def aca_possible(s: Scenario) -> bool:
    """Whether anyone is 64 or under in some plan year, so RPM's ACA flag (SPEC 6.2) can be set."""
    return any(s.start_year - p.birth_year <= 64 for p in s.people)


def column_sets(s: Scenario, plan: list[dict] = ()) -> dict[str, tuple[str, list[tuple[str, str, str]]]]:
    """name -> (label, [(figure key, header, kind)]). Account columns come from `acct_end:<name>` keys. `plan`: the plan's `figs`;
    the early-withdrawal penalty column (SPEC 8.4) shows only when some year has one."""
    names = [k for k in ("taxable", *(a.name for a in s.live))]
    pretty = lambda k: "Taxable" if k == "taxable" else k
    first = [("year", "Year", "text"), ("ages", "Ages", "text")]
    aca = s.aca
    sets = {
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
                *([("penalty", "Early-withdrawal penalty", "money")] if any(p["penalty"] for p in plan) else []),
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
                *([("qcd", "QCDs to charity", "money")] if s.live_qcds else []),
                ("scheduled", "Withdrawals", "money"),
                ("automatic", "Automatic withdrawals", "money"),
                *([("spia", "Annuity payments", "money")] if s.spia else []),
                *([("event_net", "Cash events, net", "money")] if s.live_events else []),
                ("spending", "Expenses", "money"),
                ("net_taxable", "Net to taxable", "money"),
            ],
        ),
        "accounts": ("Accounts", first + [(f"acct_end:{k}", f"{pretty(k)}, end", "money") for k in names] + [("end", "Total", "money")]),
    }
    if aca or s.medicare or aca_possible(s):  # SPEC 6.2, 9.2
        sets["health"] = (
            "Health insurance",
            first
            + (  # the premium tax credit estimate, reported whether or not the net premium is an expense
                [
                    ("aca_benchmark", "ACA benchmark premium", "money"),
                    ("aca_credit", "ACA premium tax credit", "money"),
                    ("aca_premium", "ACA net premium", "money"),
                ]
                if aca
                else []
            )
            + ([("irmaa", "IRMAA", "money"), ("premiums", "Base Medicare premiums", "money")] if s.medicare else [])
            + (
                [(f"aca_eligible_{i}", f"ACA eligible{f', person {i + 1}' * (len(s.people) > 1)}", "text") for i in range(len(s.people))]
                if aca_possible(s)
                else []
            ),
        )
    return sets


def year_table(s: Scenario, plan: list[dict], base: list[dict], which: str) -> Table:
    cols = column_sets(s, plan)[which][1]
    rows, bad = [], set()
    for i, (p, b) in enumerate(zip(plan, base)):
        p = {**p, "vs": p["end"] - b["end"]}
        rows.append([_cell(kind, p["acct_end"][k.split(":")[1]] if k.startswith("acct_end:") else p[k], s.round_to) for k, _, kind in cols])
        bad |= {(i, j) for j, (k, _, _) in enumerate(cols) if k == "vs" and worse(rnd(p[k], s.round_to), True)}
    return Table(
        [h for _, h, _ in cols], rows, {i for i, (_, _, kind) in enumerate(cols) if kind != "text"}, [p["year"] for p in plan], bad
    )


def csv_text(s: Scenario, plan: list[dict], base: list[dict], dol: Dollars) -> str:
    """Every column of every year-by-year tab, once each, plus the baseline's year-end portfolio, in the view's dollars."""
    cols = {}
    for _, cs in column_sets(s, plan).values():
        for k, h, kind in cs:
            cols.setdefault(k, (h, kind))  # a column on two tabs keeps its first name ("Portfolio", not "Total")
    cols = list(cols.items())
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow([h for _, (h, _) in cols] + ["Baseline portfolio at year end", "Dollars"])
    num = lambda x, kind="money": x if kind == "text" else f"{x:.4f}" if kind == "pct" else f"{x:.2f}"
    for p, b in zip(plan, base):
        p = {**p, "vs": p["end"] - b["end"]}
        w.writerow(
            [num(p["acct_end"][k[9:]] if k.startswith("acct_end:") else p[k], kind) for k, (_, kind) in cols] + [num(b["end"]), dol.label]
        )
    return out.getvalue()


# --- Year detail ---------------------------------------------------------------------------------------------


def detail(s: Scenario, rows: list[YearRow], plan: list[dict], i: int, dol: Dollars) -> dict:
    """One year: money in and out, each account's start-to-end walk, and the tax-return lines. Figures are the
    year's `figs` (the view's dollars)."""
    f, r = plan[i], rows[i]
    h = r.household
    d = lambda x: dol(x, r.year - s.start_year)
    inn = [
        ("Social Security", f["ss"]),
        ("Pensions", d(h.pension)),
        ("Other income", d(h.other)),
        ("Earned income", d(h.earned)),
        ("Interest and dividends (taxable account earnings)", d(r.earnings["taxable"])),
        ("RMDs", f["rmd"]),
        ("Scheduled withdrawals", f["scheduled"]),
        ("Automatic withdrawals", f["automatic"]),
        ("Annuity payments (SPIA)", f["spia"]),
        ("Cash events, cash in", d(r.events.cash_in if r.events else ZERO)),
    ]
    taxable_buy = (
        r.spia.purchase if r.spia and s.spia.funding == "taxable" else ZERO
    )  # an IRA or Roth purchase leaves that account, not this one
    out = [
        ("Living expenses", f["living"]),
        ("Temporary expenses", f["temporary"]),
        ("Medicare surcharge (IRMAA)", f["irmaa_paid"]),
        ("Medicare premiums", f["premiums"]),
        ("ACA net premium", f["aca_paid"]),
        ("Federal tax", f["federal"]),
        ("State tax", f["state"]),
        ("Contributions to accounts", d(r.contributions)),
        ("RMDs paid to charity as QCDs", d(r.qcd_rmd)),
        ("Annuity purchase (SPIA)", d(taxable_buy)),
        ("Cash events, cash out", d(r.events.cash_out if r.events else ZERO)),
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
    opt = lambda lines: [(a, x) for a, x in lines if x != 0]  # noqa: E731  the lines that exist only with these inputs
    ret = (  # Form 1040 order up to the AGI they feed: 2a, 2b+3b, 3a, 4, 5, 6a/6b, 7
        opt(
            [
                ("Tax-exempt interest", d(r.tax_exempt)),
                ("Ordinary dividends and interest", d(r.interest + r.qualified_dividends)),  # 1099-DIV box 1a includes the qualified part
                ("Qualified dividends (included above)", d(r.qualified_dividends)),
            ]
        )
        + [("Roth conversion", f["conversion"])]
        + opt(
            [
                ("QCDs paid to charity", d(r.qcd)),
                ("QCD not excluded (IRA contribution offset)", d(r.qcd_taxable)),
                ("Taxable part of annuity payments (SPIA)", d(r.spia.taxable if r.spia else ZERO)),
            ]
        )
        + [("Social Security received", f["ss"]), ("Taxable part of Social Security", d(h.ss_taxable))]
        + opt(
            [
                ("Long-term capital gain from cash events", d(r.events.ltcg if r.events else ZERO)),
                ("Long-term capital gain from taxable-account sales", d(r.realized_gain)),
            ]
        )
        + [
            ("Adjusted gross income", f["agi"]),
            ("Deduction", d(t.deduction)),
            ("Taxable income", f["taxable_income"]),
            ("Tax on ordinary income", d(t.ordinary_tax)),
            ("Tax on qualified dividends and long-term gains", d(t.qd_tax)),
            ("Net investment income tax", f["niit"]),
            ("Federal tax", f["federal"]),
            ("State tax", f["state"]),
            ("Marginal federal rate", f["marginal"]),
        ]
    )
    if f["penalty"]:  # SPEC 8.4: only a year with a penalty gets the line
        ret.insert(next(i for i, (a, _) in enumerate(ret) if a == "Federal tax"), ("Early-withdrawal penalty (10%)", f["penalty"]))
    return {
        "year": r.year,
        "ages": f["ages"],
        "in": inn,
        "out": out,
        "total_in": sum((x for _, x in inn), ZERO),
        "total_out": sum((x for _, x in out), ZERO),
        "net": f["net_taxable"],
        "undistributed": d(r.undistributed),  # a note under Money in, not part of its total
        "names": names,
        "walk": walk,
        "tax_lines": ret,
        "basis": None  # 4.5 is off under parity (P18)
        if s.parity
        else [("Cost basis, end of year", d(r.basis)), ("Gain realized on sales", d(r.realized_gain))],
        "irmaa_tier": r.medicare.tier if r.medicare else None,
        "state": (s.states[1] if r.year >= s.state_move_year else s.states[0]).name
        if len(s.states) == 2
        else None,  # named only when the plan moves
        "aca": aca_lines(s, r, f),
    }


def aca_lines(s: Scenario, r: YearRow, f: dict) -> list[tuple[str, Decimal]] | None:
    """SPEC 6.2 per year: the covered people's benchmark premium, the credit and the net premium. None when ACA is off."""
    if not r.aca:
        return None
    paid = "paid as an expense" if s.aca.in_expenses else "reported only"
    return [
        ("ACA benchmark premium", f["aca_benchmark"]),
        ("ACA premium tax credit", f["aca_credit"]),
        (f"ACA net premium ({paid})", f["aca_premium"]),
    ]


# --- Roth conversions ----------------------------------------------------------------------------------------


def aca_marks(s: Scenario, r: YearRow, ot: Decimal, dom: Decimal) -> list[tuple[float, str]]:
    """Where the ACA's 100% and 400% lines fall on the bar, which is ordinary taxable income. The ACA MAGI is that income
    plus a gap the year's deduction and non-taxable Social Security fix, so each line moves one for one with a conversion:
    an estimate (taxable Social Security can bend it). Only in years someone aged 64 or under is alive and on the plan."""
    h = r.household
    if not (r.aca and any(r.year - p.birth_year <= 64 and live for p, live in zip(s.people, h.alive))):
        return []
    size = 2 if h.mfj else 1
    gap = ot - r.aca.magi
    guide = poverty_guideline(r.year, size, s.federal_index)
    marks = [(float((mult * guide + gap) / dom), f"{int(mult * 100)}% of the poverty guideline") for mult in (ACA_LOW, ACA_HIGH)]
    return [m for m in marks if 0 <= m[0] <= 1]


def conversion_notes(s: Scenario, warnings: list) -> tuple[list[dict], dict[int, list[str]]]:
    """The fill and conversion warnings of the Roth conversions tab (the shared `notes`, limited to those kinds)."""
    return notes.notes(s, warnings, notes.CONVERSION_KINDS)


def set_by(by: tuple[str, str] | None) -> str:
    """SPEC 7.6.2: what set a fill year's conversion, for the grid's Set by column: 'Minimum', the binding limit, or 'All of IRA 1'."""
    kind, what = by or ("", "")
    return {"minimum": "Minimum", "limit": what, "all": f"All of {what}"}.get(kind, "")


def conversion_rows(s: Scenario, rows: list[YearRow], accounts: tuple[str, str] = ("IRA 1", "Roth 1")) -> list[dict]:
    """Nominal figures per year for the conversions grid: where the conversion sits in the federal brackets.
    `accounts` (source, target) names the accounts when the plan has no conversions (withdrawals alone also need none)."""
    c = s.conversions
    src, tgt = (c.source, c.target) if c else accounts
    out = []
    prev = None
    for i, r in enumerate(rows):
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
                "set_by": set_by(r.fill_by),
                "set_by_changed": i > 0
                and set_by(r.fill_by) != prev,  # a different target takes over (or the first or last one stops): a heavy rule
                "taxable_conversion": conv,
                "rate": top_rate,
                "room": room,
                "agi": r.tax.agi,
                "source": r.end.get(src),
                "target": r.end.get(tgt),
                "ordinary": other,
                "bar_other": float(min(other, dom) / dom),
                "bar_conv": float(min(conv, max(dom - other, ZERO)) / dom),
                "over": ot > dom,
                "ticks": [(float(lo / dom), rate) for lo, rate in br[1:4]],
                "aca_marks": aca_marks(s, r, ot, dom),
            }
        )
        prev = set_by(r.fill_by)
    return out


# --- Results ---------------------------------------------------------------------------------------------------

# The picker's labelled categories, in order: group -> {chart key: label}.
CHART_GROUPS = {
    "Balances": {
        "balance": "Portfolio balance",
        "value": "Value of conversions",
        "accounts": "Balance by account",
        "mix": "Account mix",
        "taxable_balance": "Taxable account balance",
    },
    "Income and spending": {"cashflow": "Income and expenses", "expense_share": "Expenses as a share of investments"},
    "Taxes": {"taxes": "Taxes and rates", "taxable_ss": "Taxable Social Security"},
    "Withdrawals": {"wrate": "Portfolio withdrawal rate", "rmds": "Required minimum distributions"},
}
CHARTS = {k: label for g in CHART_GROUPS.values() for k, label in g.items()}


def marks(s: Scenario, rows: list[YearRow]) -> list[tuple[int, str]]:
    """Age ruler: Social Security claims, the first RMD and deaths, by person 1's age."""
    p1 = s.people[0].birth_year
    two = len(s.people) > 1
    out = []
    for b in s.ss if s.ss_case == "primary" else s.ss_alt if s.ss_case == "alternate" else ():
        out.append(
            (
                first_benefit(s.people[b.owner], b)[0] - p1,
                f"{'Person ' + str(b.owner + 1) if two else 'You'} claim{'s' if two else ''} Social Security",
            )
        )
    if first := next((r for r in rows if r.rmd > 0), None):
        out.append((first.age, "First RMD"))
    for i, p in enumerate(s.people):
        if p.death_age is not None and (rows[-1].year >= p.birth_year + p.death_age):
            out.append((p.birth_year + p.death_age - p1, f"Person {i + 1} dies" if two else "Death"))
    return [m for m in out if rows[0].age <= m[0] <= rows[-1].age]


BOTH = {"balance", "value", "wrate"}  # these already show both cases at once (the difference chart's value is the gap between them)


def value_series(cmp, s: Scenario, dol: Dollars) -> list[Decimal]:
    """The per-year value difference (SPEC 9.2's break-even working) in the view's dollars."""
    return [dol(x, d.year - s.start_year) for x, d in zip(cmp.value_diff, cmp.years)]


def chart(
    which: str, s: Scenario, rows, base_rows, plan: list[dict], base: list[dict], unit: str = "", baseline: bool = False, value=((), None)
):
    """The chart `which`; outside BOTH, plan and baseline are drawn on shared axes and `baseline` picks which one shows.
    `value` = (`value_series`, the break-even year) for the "value" chart."""
    if which in BOTH:
        return _chart(which, s, rows, plan, base, unit, value)
    p, c = charts.shared(
        lambda: _chart(which, s, rows, plan, base, unit, value), lambda: _chart(which, s, base_rows, base, plan, unit, value)
    )
    if baseline:
        label = f"Baseline: {c.label[0].lower()}{c.label[1:]}"
        return dataclasses.replace(c, label=label, svg=c.svg.replace(f'aria-label="{escape(c.label)}"', f'aria-label="{escape(label)}"', 1))
    return p


def _chart(which: str, s: Scenario, rows, plan: list[dict], base: list[dict], unit: str, value=((), None)):
    ages, years = [charts.Age(f["age"], f["ages"]) for f in plan], [f["year"] for f in plan]
    fl = lambda key, src=plan: [float(f[key]) for f in src]
    if which == "value":
        be = [(f["age"], "Break-even") for f in plan if f["year"] == value[1]]
        what = f"Value of conversions, after all taxes, {unit}"
        return charts.balance_area(ages, years, [float(x) for x in value[0]], what, marks(s, rows) + be)
    if which == "accounts":
        names = ["taxable", *(a.name for a in s.live)]
        return charts.stacked(ages, years, {("Taxable" if k == "taxable" else k): [float(f["acct_end"][k]) for f in plan] for k in names})
    if which == "mix":  # tax treatment: inherited IRAs are pre-tax; conversion accounts are Roth
        kinds = {a.name: "Pre-tax" if a.kind == "ira" else "Roth" for a in s.live}
        groups = {"Taxable": ["taxable"], **{g: [n for n, k in kinds.items() if k == g] for g in ("Pre-tax", "Roth")}}
        vals = {g: [float(sum(max(0, f["acct_end"][n]) for n in ns)) for f in plan] for g, ns in groups.items()}
        return charts.stacked(ages, years, {g: v for g, v in vals.items() if any(v)}, share=True)
    if which == "cashflow":
        return charts.cashflow(
            ages,
            years,
            {
                "Social Security": fl("ss"),
                "Pensions, other, earned": fl("other_income"),
                "Interest and dividends": fl("interest"),
                **({"Annuity payments": fl("spia")} if any(f["spia"] for f in plan) else {}),
                "Withdrawals and RMDs": [float(f["rmd"] + f["scheduled"] + f["automatic"]) for f in plan],
            },
            {
                "Living expenses": [float(f["spending"] + f["irmaa_paid"]) for f in plan],
                **({"ACA net premium": fl("aca_paid")} if any(f["aca_paid"] for f in plan) else {}),
                "Taxes": fl("taxes"),
            },
        )
    if which == "taxes":
        return charts.taxes(ages, years, fl("federal"), fl("state"), fl("avg_rate"), fl("marginal"))
    if which == "wrate":
        return charts.rate(ages, years, fl("wrate"), fl("wrate", base))
    if which == "expense_share":
        return charts.rate(
            ages,
            years,
            [None if f["expense_share"] is None else float(f["expense_share"]) for f in plan],
            name="Expenses as a share of investments",
        )
    if which == "taxable_balance":
        return charts.balance_area(ages, years, fl("taxable_end"), "Taxable account balance")
    if which == "taxable_ss":
        ss, tx = fl("ss"), fl("ss_taxable")
        share = [b / a if a else None for a, b in zip(ss, tx)]
        pct = lambda x: "–" if x is None else f"{x * 100:.0f}%"
        return charts.bars(
            ages,
            years,
            {"Taxable": tx, "Not taxable": [a - b for a, b in zip(ss, tx)]},
            "Social Security, taxable and not",
            {"Share taxable": (pct, share)},
        )
    if which == "rmds":
        inh = fl("inherited_rmd")
        return charts.bars(
            ages, years, {"Owners' IRAs": [a - b for a, b in zip(fl("rmd"), inh)], "Inherited IRAs": inh}, "Required minimum distributions"
        )
    return charts.balance(ages, years, fl("end"), fl("end", base), marks(s, rows), unit=unit)


# --- Cash flow ---------------------------------------------------------------------------------------------------

# The groups of accounts, left to right in the diagram; "out" is everything outside the portfolio. A move is
# {(label, from, to): amount}, always positive: a negative amount is the move the other way under its other name.
GROUPS = {"taxable": "Taxable", "ira": "IRAs", "roth": "Roth IRAs"}
NAMES = {"out": "Outside", **GROUPS}
LEVEL = {"out": 0, "taxable": 1, "ira": 2, "roth": 3}
MOVE_ORDER = (  # the order arrows stack in, within a lane
    "Earnings", "Losses", "Social Security", "Other income", "Annuity payments", "Special events in", "Inherited IRA", "Inflation",
    "Deflation", "Other", "Expenses", "Taxes", "Special events out", "QCDs", "Annuity purchase", "Withdrawals", "RMDs", "Contributions",
    "Roth withdrawals", "Roth contributions", "Roth conversions",
)  # fmt: skip
CF_X = {"taxable": 450, "ira": 770, "roth": 1050}  # centre of each account column in the SVG
CF_LANES = {"A": (150, 432), "B": (468, 752), "C": (788, 1032), "S": (468, 1032)}  # x range of each lane between columns; S spans two
CF_BAR, CF_TOP, CF_MIN = 36, 96, 3  # column bar width, top of the arrows, thinnest arrow
CF_CLASS = {"in": "f3", "out": "f2", "move": "f4", "conv": "f1"}
CF_KEY = {"in": "From outside the portfolio", "out": "Spent or lost", "move": "Between accounts", "conv": "Roth conversions"}


def _move(moves, label, src, dst, v, back=None):
    if v < 0:
        label, src, dst, v = back or label, dst, src, -v
    if v:
        moves[label, src, dst] = moves.get((label, src, dst), 0) + v


def cash_year(s: Scenario, r: YearRow) -> dict[tuple[str, str, str], Decimal]:
    """One year's moves among the three account groups and the outside, in nominal dollars. Named moves come from the
    row's own figures; what the IRAs and Roths do with the taxable account is their year's change less those (so
    withdrawals net against contributions within a year); anything the taxable account gained or lost beyond all of
    it is the "Other" move, which stays empty while this mapping covers the engine."""
    col = {"taxable": "taxable", **{a.name: a.kind for a in s.accounts}}
    by = lambda d, c: sum((v for n, v in d.items() if col[n] == c), ZERO)
    start, end, earn = ({c: by(d, c) for c in GROUPS} for d in (r.start, r.end, r.earnings))
    h, ev, sp, cv = r.household, r.events, r.spia, s.conversions
    arrive = sum(
        (rnd(a.balance, s.round_to) for a in s.live if a.inherited and a.inherited.year == r.year and arrives(a, s.start_year)),
        ZERO,
    )  # an inherited IRA joins at the end of its year (SPEC 7.4)
    rmd = r.rmd - r.qcd_rmd  # the RMDs that reach the taxable account; a QCD pays the rest
    buy, buy_in = (sp.purchase, col[s.spia.funding]) if sp else (ZERO, None)
    premiums = r.medicare.premiums if r.medicare else ZERO
    aca = r.aca.premium if r.aca and s.aca.in_expenses else ZERO
    m: dict = {}
    for c in GROUPS:
        _move(m, "Earnings", "out", c, earn[c], "Losses")
    _move(m, "Social Security", "out", "taxable", sum(h.ss, ZERO))
    _move(m, "Other income", "out", "taxable", h.ordinary)
    _move(m, "Annuity payments", "out", "taxable", sp.payment if sp else ZERO)
    _move(m, "Special events in", "out", "taxable", ev.cash_in if ev else ZERO)
    _move(m, "Inherited IRA", "out", "ira", arrive)
    _move(m, "Expenses", "taxable", "out", r.living_expenses + r.temporary_expenses + premiums + aca)
    _move(m, "Taxes", "taxable", "out", r.tax.total)
    _move(m, "Special events out", "taxable", "out", ev.cash_out if ev else ZERO)
    _move(m, "QCDs", "ira", "out", r.qcd)
    _move(m, "Annuity purchase", buy_in, "out", buy)
    _move(m, "RMDs", "ira", "taxable", rmd)
    if cv:
        _move(m, "Roth conversions", col[cv.source], col[cv.target], r.conversion)
    for c, pos, neg in (("ira", "Contributions", "Withdrawals"), ("roth", "Roth contributions", "Roth withdrawals")):
        known = (arrive - rmd - r.qcd if c == "ira" else ZERO) - (buy if buy_in == c else ZERO)
        if cv:
            known += r.conversion * ((col[cv.target] == c) - (col[cv.source] == c))
        _move(m, pos, "taxable", c, end[c] - start[c] - earn[c] - known, neg)
    net = sum((v * ((b == "taxable") - (a == "taxable")) for (_, a, b), v in m.items()), ZERO)
    _move(m, "Other", "out", "taxable", end["taxable"] - start["taxable"] - net, "Other")
    return m


def _absorb(q: dict, c: str, gap: int):
    """Add a column's whole-dollar rounding gap to its Earnings move, or its Losses move when it has only that; the two
    are netted into one only when the gap would take that move below zero."""
    earn, loss = ("Earnings", "out", c), ("Losses", c, "out")
    key, sign = (earn, 1) if q.get(earn) or not q.get(loss) else (loss, -1)
    new = q.get(key, 0) + sign * gap
    if new >= 0:
        q.pop(key, None)
        if new:
            q[key] = new
    else:
        _move(q, "Earnings", "out", c, q.pop(earn, 0) - q.pop(loss, 0) + gap, "Losses")


def cashflow(s: Scenario, rows: list[YearRow], dol: Dollars, year: int | None = None) -> dict:
    """The Cash flow tab (SPEC 11.1) for the whole plan or one year, in whole dollars of the view's dollars: the arrows
    and the balance table, which says the same in figures. Every column balances: start + in - out = end. In today's
    dollars a whole plan's balances carry from year to year at that year's prices; the "Inflation" move is what that
    restating takes off them."""
    sel = [r for r in rows if year in (None, r.year)]
    k = lambda r: r.year - s.start_year
    col = {"taxable": "taxable", **{a.name: a.kind for a in s.accounts}}
    by = lambda d, c, r: dol(sum((v for n, v in d.items() if col[n] == c), ZERO), k(r))
    moves: dict = {}
    for r in sel:
        for key, v in cash_year(s, r).items():
            moves[key] = moves.get(key, ZERO) + dol(v, k(r))
    for r in sel[1:]:  # restating the balance carried in from last year at this year's prices
        for c in GROUPS:
            bal = sum((v for n, v in r.start.items() if col[n] == c), ZERO)
            _move(moves, "Inflation", c, "out", dol(bal, k(r) - 1) - dol(bal, k(r)), "Deflation")
    q = {key: round(v) for key, v in moves.items() if round(v)}
    start = {c: round(by(sel[0].start, c, sel[0])) for c in GROUPS}
    end = {c: round(by(sel[-1].end, c, sel[-1])) for c in GROUPS}
    flow = lambda c: sum((v for (_, a, b), v in q.items() if b == c), 0) - sum((v for (_, a, b), v in q.items() if a == c), 0)
    for c in GROUPS:  # whole dollars may be a few off; the column's earnings, the one move that is its own, take it up
        if gap := end[c] - start[c] - flow(c):
            _absorb(q, c, gap)
    table = [
        dict(name=GROUPS[c], start=start[c], into=sum(v for (_, a, b), v in q.items() if b == c), out=sum(v for (_, a, b), v in q.items() if a == c), end=end[c])
        for c in GROUPS
    ]  # fmt: skip
    table.append(
        dict(
            name="Portfolio",
            start=sum(start.values()),
            into=sum(v for (_, a, _b), v in q.items() if a == "out"),
            out=sum(v for (_, _a, b), v in q.items() if b == "out"),
            end=sum(end.values()),
        )
    )
    order = lambda kv: (MOVE_ORDER.index(kv[0][0]), LEVEL[kv[0][1]] + LEVEL[kv[0][2]])
    arrows = []
    for (label, src, dst), v in sorted(q.items(), key=order):
        lo, hi = sorted((src, dst), key=LEVEL.get)
        kind = "conv" if label == "Roth conversions" else "in" if src == "out" else "out" if dst == "out" else "move"
        lane = {"taxable": "A", "ira": "B", "roth": "S" if lo == "taxable" else "C"}[hi]
        arrows.append(
            dict(
                label=label, frm=NAMES[src], to=NAMES[dst], src=src, dst=dst, amount=v, kind=kind, lane=lane, right=LEVEL[dst] > LEVEL[src]
            )
        )
    first, last = sel[0], sel[-1]
    span = f"{first.year}" if year else f"Whole plan, {first.year}–{last.year}"
    return dict(
        arrows=arrows,
        table=table,
        span=span,
        svg=cashflow_svg(arrows, table, span, dol.label),
        key=[(CF_CLASS[kind], text) for kind, text in CF_KEY.items() if any(a["kind"] == kind for a in arrows)],
    )


def cashflow_svg(arrows: list[dict], table: list[dict], span: str, dollars: str) -> str:
    """Scaled arrows (SPEC 11.1): thickness is proportional to the amount, on one scale for the diagram. Lanes sit between
    the account columns; a move between the taxable account and the Roths spans the IRA column, under the other lanes."""
    k = 60 / max((a["amount"] for a in arrows), default=1)  # the largest arrow is 60 px thick
    thousands = lambda v: "0" if v == 0 else "<1" if abs(v) < 500 else f"{round(v / 1000):,}".replace("-", "−")
    tipattr = lambda *lines, focus=False: (
        f' data-tip="{escape(chr(10).join(lines))}"' + (f' aria-label="{escape(", ".join(lines))}"' if focus else "")
    )  # a focusable element inside the role=img svg needs its own name
    parts, bottoms = [], {}
    for lane, (xa, xb) in CF_LANES.items():
        y = max(bottoms.get("B", CF_TOP + 30), bottoms.get("C", CF_TOP + 30)) if lane == "S" else CF_TOP + 30
        for a in (a for a in arrows if a["lane"] == lane):
            t, right = max(CF_MIN, a["amount"] * k), a["right"]
            lines = (f"{a['label']}, {a['frm']} to {a['to']}", f"{thousands(a['amount'])}k, {dollars.lower()}", span)
            hint = tipattr(*lines)
            y += 20
            anchor, tx = ("start", xa + 4) if right else ("end", xb - 4)
            parts.append(
                f'<text class="cf-t" x="{tx}" y="{y:.0f}" font-size="14" text-anchor="{anchor}"{hint}>{a["label"]} '
                f'<tspan font-weight="700">{thousands(a["amount"])}</tspan></text>'
            )
            yc = y + 10 + t / 2
            h, w = 12, 5  # head length, and how far it juts past the shaft
            x0, x1 = (xa, xb - h) if right else (xb, xa + h)
            tip = xb if right else xa
            pts = [
                (x0, yc - t / 2),
                (x1, yc - t / 2),
                (x1, yc - t / 2 - w),
                (tip, yc),
                (x1, yc + t / 2 + w),
                (x1, yc + t / 2),
                (x0, yc + t / 2),
            ]
            parts.append(
                f'<polygon class="{CF_CLASS[a["kind"]]}"{tipattr(*lines, focus=True)} role="img" tabindex="0" points="{" ".join(f"{px:.1f},{py:.1f}" for px, py in pts)}"></polygon>'
            )
            y = yc + t / 2 + 18
        bottoms[lane] = y
    bottom = max(bottoms.values()) + 10
    bars = "".join(
        f'<rect class="cf-bar" x="{x - CF_BAR / 2}" y="{CF_TOP + 56}" width="{CF_BAR}" height="{bottom - CF_TOP - 56:.1f}"></rect>'
        for x in CF_X.values()
    )

    def box(cx, y, name, v, when):
        lines = (f"{name}, {when}", f"{thousands(v)}k, {dollars.lower()}")
        tip = tipattr(*lines)
        return (
            f'<rect class="cf-box" x="{cx - 75}" y="{y:.1f}" width="150" height="56" rx="8"{tipattr(*lines, focus=True)} role="img" tabindex="0"></rect>'
            f'<text class="cf-m" x="{cx}" y="{y + 23:.1f}" font-size="14" text-anchor="middle"{tip}>{name}</text>'
            f'<text class="cf-t" x="{cx}" y="{y + 44:.1f}" font-size="18" font-weight="700" text-anchor="middle"{tip}>{thousands(v)}</text>'
        )

    xs = {"Portfolio": 75, **{GROUPS[c]: x for c, x in CF_X.items()}}
    boxes = "".join(
        box(xs[r["name"]], CF_TOP - 40, r["name"], r["start"], "start") + box(xs[r["name"]], bottom, r["name"], r["end"], "end")
        for r in table
    )
    labels = f'<text class="cf-m" x="0" y="{CF_TOP - 52}" font-size="13">Start</text><text class="cf-m" x="0" y="{bottom + 72:.1f}" font-size="13">End</text>'
    label = (
        f"Cash flow between the taxable account, IRAs and Roth IRAs, {span.lower() if span.startswith('Whole') else span}, {dollars.lower()}; "
        "arrow thickness is proportional to the amount. The table below gives the balances."
    )
    return (
        f'<svg class="chart" viewBox="0 {CF_TOP - 72} 1130 {bottom + 56:.0f}" role="group" aria-label="{label}">'
        f"{bars}{''.join(parts)}{boxes}{labels}</svg>"
    )


# --- Summary strip and Compare ---------------------------------------------------------------------------------


def worse(x, higher_is_better: bool | None) -> bool:
    """Whether a plan-minus-baseline difference is unfavourable (SPEC 9.2). None: a neutral measure, never flagged."""
    return higher_is_better is not None and x is not None and x != 0 and (x > 0) != higher_is_better


def signed(x) -> str:
    x = round(x)
    return "0" if x == 0 else f"{'+' if x > 0 else '−'}{abs(x):,}"


def strip(cmp, s: Scenario, nominal: bool, settings) -> list[dict]:
    """Plan minus baseline, the figures that stay above every tab. `good` = +1 when more is better, -1 when less is.
    The heirs' tax stands at the plan's end; in present value it is discounted N more years, as the sweep does (SPEC 9.5)."""
    d = cmp.diff
    pv = end_pv(cmp, s, nominal, settings)
    heirs, net = (
        pv(cmp.heirs_benefit),
        pv(cmp.value_diff[-1]),
    )  # the net: ending portfolio less heirs' tax, a traditional IRA dollar is not a Roth dollar
    items = [
        ("Value of conversions", net, 1),
        ("Lifetime income tax", d.taxes if nominal else d.taxes_pv, -1),
        ("Heirs' tax avoided" + (", at plan end" if nominal else ""), heirs, 1),
    ]
    out = [{"label": a, "value": "not available" if x is None else signed(x), "bad": worse(x, g > 0)} for a, x, g in items]
    out.insert(1, break_even(cmp, s))
    return out


def end_pv(cmp, s: Scenario, nominal: bool, settings):
    """A figure standing at the plan's end in the view's dollars. One factor for the ending portfolio and the heirs' tax, so the net adds up:
    the one `Summary.ending_pv` uses (inflation alone under parity)."""
    factor = (1 + s.inflation) * (1 if s.parity else 1 + settings.discount_rate)
    return lambda x: x if nominal else rnd(x / factor ** len(cmp.years), s.round_to)


def plan_differences(cmp, s: Scenario) -> list[str]:
    """What sets the plan apart from its baseline (SPEC 9.1): conversions, the alternate Social Security set, baseline-only IRA withdrawals."""
    out = ["conversions"] if any(r.conversion for r in cmp.plan.rows) else []
    if s.ss_case != "primary":
        out.append("Social Security")
    if any(x for _, _, x in s.base_withdrawal_adjust):
        out.append("IRA withdrawals")
    return out


def lede(cmp, s: Scenario, nominal: bool, settings) -> str:
    """The Results headline (SPEC 11): the net of the strip, and when the plan pulls ahead for good (9.2). Credited to the
    conversions only when they are all that differs from the baseline; otherwise plan versus baseline, naming the differences."""
    net = end_pv(cmp, s, nominal, settings)(cmp.value_diff[-1])
    diffs = plan_differences(cmp, s)
    if not diffs:
        return "This plan has no conversions, so it matches the baseline."
    only_conv = diffs == ["conversions"]
    if not any(cmp.value_diff):
        return "This plan ends level with the baseline." + ("" if only_conv else f" It differs from the baseline in {_and(diffs)}.")
    amount = "level" if round(net) == 0 else f"${abs(net):,.0f} {'better' if net > 0 else 'worse'} off"
    head = (
        f"With these conversions you end {amount} after all taxes"
        if only_conv
        else f"Against the baseline, this plan ends {amount} after all taxes"
    )
    who = "Conversions" if only_conv else "The plan"
    y = cmp.break_even
    if y is None:
        tail = f". {who} {'don' if only_conv else 'doesn'}'t pay off before the plan ends."
    elif y == cmp.years[0].year:
        tail = ", and ahead from the first year."
    else:
        tail = f". {who} {'pay' if only_conv else 'pays'} off from {y}, at age{'s' if len(s.people) > 1 else ''} {ages_text(s, next(r for r in cmp.plan.rows if r.year == y), ' / ')}."
    return head + tail + ("" if only_conv else f" It differs from the baseline in {_and(diffs)}.")


def _and(xs: list[str]) -> str:
    """A serial-comma list: "a", "a and b", "a, b, and c"."""
    return xs[0] if len(xs) == 1 else f"{xs[0]} and {xs[1]}" if len(xs) == 2 else ", ".join(xs[:-1]) + ", and " + xs[-1]


def break_even(cmp, s: Scenario) -> dict:
    """SPEC 9.2: each person's age ("84 / 82") in the year the plan pulls ahead for good, with the year; `year` links to its Results row."""
    y = cmp.break_even
    text = (
        "not applicable"
        if not any(cmp.value_diff)
        else "never"
        if y is None
        else f"{ages_text(s, next(r for r in cmp.plan.rows if r.year == y), ' / ')} ({y})"
    )
    return {"label": "Break-even age", "value": text, "bad": False, "year": y}


def _spans(years: list[int]) -> str:
    """Consecutive years as runs, the way the Results warnings write them: "2030-2031, 2040"."""
    runs = []
    for y in sorted(set(years)):
        if runs and runs[-1][1] == y - 1:
            runs[-1][1] = y
        else:
            runs.append([y, y])
    return ", ".join(str(a) if a == b else f"{a}-{b}" for a, b in runs)


def cash_flags(cmp) -> list[dict]:
    """Each case's cash problems for the summary strip (SPEC 11.1), earliest first.
    "short": the taxable account negative (9.4), or out of money (all balances together below 0);
    the taxable line is left out when it starts in the same year as running out. "low": taxable below its
    minimum (9.4), only when nothing is short. Lines that match in both cases merge into one."""
    out = []
    for case, proj in (("Plan", cmp.plan), ("Baseline", cmp.baseline)):
        neg = [w.year for w in proj.warnings if getattr(w, "kind", None) == "negative" and w.data["account"] == "taxable"]
        low = [w.year for w in proj.warnings if getattr(w, "kind", None) == "taxable_min"]
        broke = [r.year for r in proj.rows if sum(r.end.values(), ZERO) < 0]
        lines = []
        if neg and not (broke and broke[0] <= min(neg)):
            lines.append(("short", neg, "taxable account negative"))
        if broke:
            lines.append(("short", broke, "out of money"))
        if not lines and low:
            lines.append(("low", low, "taxable account below its minimum"))
        out += [{"case": case, "level": lv, "year": min(ys), "years": _spans(ys), "text": tx} for lv, ys, tx in lines]
    plan, base = [c for c in out if c["case"] == "Plan"], [c for c in out if c["case"] == "Baseline"]
    if [{**c, "case": ""} for c in plan] == [{**c, "case": ""} for c in base]:
        return [{**c, "case": "Plan and baseline"} for c in plan]
    return out


def age_span(a: str, b: str) -> str:
    """Ages as typed ("" or 0 for no bound) in words: "ages 50 to 65", "age 70 to the end of the plan", "up to age 64", "the whole plan"."""
    a, b = a.strip(), b.strip()
    if not a.lstrip("0"):  # a blank From age is stored as 0: word both as no lower bound
        a = ""
    if not (a or b):
        return "the whole plan"
    if not b:
        return f"age {a} to the end of the plan"
    if not a:
        return f"up to age {b}"
    return f"age {a}" if a == b else f"ages {a} to {b}"


def fill_sums(v: dict[str, str]) -> dict[str, str]:
    """One line per step 2 target for its collapsed header, from the form's text: the level as Fill.label() words it and the ages
    ("22% bracket · ages 50 to 65"). Empty for a target that is None, or kept behind one that is (7.6.2: a hidden slot is not read)."""
    num = lambda k: D(re.sub(r"[,$\s]", "", v[k]))
    out, live = {}, v["fill"] == "1"
    for pre in form.FILL_PRE:
        kind = v[f"{pre}_kind"]
        live = live and kind != "none"
        if not live:
            out[pre] = ""
            continue
        plain = {"bracket": "Federal tax bracket", "irmaa": "IRMAA tier", "aca": "ACA income limit", "agi": "AGI amount"}[kind]
        try:  # the level as typed, worded by the engine's own label; a half-typed number leaves the kind's name
            value = {
                "bracket": lambda: num(f"{pre}_bracket") / 100,
                "irmaa": lambda: num(f"{pre}_irmaa"),
                "aca": lambda: num(f"{pre}_aca") / 100,
                "agi": lambda: num(f"{pre}_agi"),
            }[kind]()
            change = num(f"{pre}_change") / 100 if kind == "agi" and v[f"{pre}_change"].strip() else D(0)
            what = Fill(kind, value, 0, None, change).label()
            if change:
                what += f" ({'+' if change > 0 else '−'}{float(abs(change) * 100):g}% a year)"
        except (InvalidOperation, ValueError):
            what = plain
        out[pre] = f"{what} · {age_span(v[f'{pre}_from'], v[f'{pre}_to'])}"
    return out


def conv_sum(v: dict[str, str], names: tuple[str, str], sums: dict[str, str]) -> str:
    """One line for the collapsed conversion settings, from the form's text: the accounts, step 1, then each target's `fill_sums` line."""
    step1 = {"entered": "amounts you enter", "none": ""}.get(v["conv_mode"])
    if step1 is None:
        amount, change = v["conv_amount"].strip().lstrip("$"), v["conv_change"].strip().rstrip("%")
        try:  # with thousands separators unless it is not a plain number yet
            amount = f"{D(re.sub(r'[,\s]', '', amount)):,f}"  # as typed: cents only if typed
        except InvalidOperation:
            pass
        step1 = f"${amount}" + (f" ({change}% a year)" if change.strip("0.") else "") + f" · {age_span(v['conv_from'], v['conv_to'])}"
    targets = "; ".join(x for x in sums.values() if x)
    parts = [f"{names[0]} into {names[1]}", step1, f"{'then ' if step1 else ''}{targets}" if targets else ""]
    return " · ".join(x for x in parts if x) if step1 or targets else f"{parts[0]} · no conversions"


def setup_sums(v: dict[str, str]) -> dict[str, str]:
    """One line per collapsed Setup section: its current values, from the form's text."""

    def nonzero(k):
        try:
            return bool(D(re.sub(r"[,$\s]", "", v[k])))
        except InvalidOperation:
            return False

    on = lambda k: "on" if v[k] == "1" else "off"
    n = sum(nonzero(f"inh{k}_balance") and v[f"inh{k}_on"] == "1" for k in (1, 2))
    off = sum(nonzero(f"inh{k}_balance") and v[f"inh{k}_on"] != "1" for k in (1, 2))

    def amount(k):  # as typed unless it is a plain number
        try:
            return f"{D(re.sub(r'[,$\s]', '', v[k])):,.0f}"
        except InvalidOperation:
            return v[k]

    used = lambda *keys: any(v.get(k, "").strip() for k in keys)  # a slot with any of these filled is in use
    wd = sum(
        used(*(f"wd_{slug}_{i}_{f}" for f in ("amount", "start", "end"))) for slug, _, _, count in form.WD_ROWS for i in range(1, count + 1)
    )
    qcd_rows = [i for i in range(1, form.QCD_SLOTS + 1) if used(*(f"qcd{i}_{f}" for f in ("amount", "start", "years")))]
    qcds = sum(v[f"qcd{i}_on"] == "1" for i in qcd_rows)
    event_rows = [
        i
        for i in range(1, form.rows(v, "ev") + 1)
        if used(f"ev{i}_age", f"ev{i}_label") or any(nonzero(f"ev{i}_{f}") for f in ("in", "out", "ltcg"))
    ]
    events = sum(v.get(f"ev{i}_on", "1") == "1" for i in event_rows)
    ctb = sum(used(*(f"ctb_{slug}_{f}" for f in ("amount", "start", "end"))) for slug, _, _ in form.ACCOUNT_SLOTS)
    steps = sum(used(f"step{i}_age", f"step{i}_pct") for i in range(1, form.rows(v, "step") + 1))
    temps = sum(used(*(f"temp{i}_{f}" for f in ("amount", "start", "end"))) for i in range(1, form.rows(v, "temp") + 1))
    adjs = sum(used(f"{pre}{i}_year", f"{pre}{i}_amount") for pre in ("xadj", "aadj") for i in range(1, form.rows(v, pre) + 1))
    odd = lambda m: sum(v[f"{m}state_inc_{s}"] != x for s, x in form.SHARE_DEFAULT.items())
    state = {
        "none": "none",
        "flat": f"flat {v['state_rate']}% of {'AGI' if v['state_base'] == 'agi' else 'taxable income'}",
        "brackets": "brackets",
    }[v["state_method"]] + (f", then {v['m_state_method']} from {v['state_move_year']}" if v["state_move_year"].strip() else "")
    if odd("") or (v["state_move_year"].strip() and odd("m_")):
        state += ", income shares differ from federal"
    law = [f"brackets from {v['law_year'].strip()}"] if v["law_year"].strip() else []
    law += [f"Social Security tax-free from {v['ss_tax_ends'].strip()}"] if v["ss_tax_ends"].strip() else []
    plural = lambda n, word, off=0: (f"{n} {word}{'s' * (n != 1)}" if n else "none") + (f", {off} off" if off else "")
    return {
        "withdrawals": plural(wd, "schedule"),
        "contributions": plural(ctb, "account"),
        "steps": plural(steps, "step"),
        "temps": plural(temps, "expense"),
        "adjs": plural(adjs, "adjustment"),
        "state": state,
        "law": ", ".join(law) or "no change",
        "qcds": plural(qcds, "stream", len(qcd_rows) - qcds),
        "events": plural(events, "event", len(event_rows) - events),
        "spia": f"${amount('spia_price')} buys ${amount('spia_income')} a year from age {v['spia_start_age']}"
        if v["spia"] == "1"
        else "none",
        "health": f"ACA {on('aca')}, Medicare {on('medicare')}",
        "inherited": (f"{n} inherited IRA{'s' * (n != 1)}" if n else "none") + (f", {off} off" if off else ""),
        "returns": "one return per account" if v["ret_method"] == "a" else "by asset class",
        "comparison": f"{v['heirs_rate']}%, drawn {'by RMD' if v['heirs_pattern'] == 'rmd' else 'evenly'}",
        "rpm": f"parity mode {on('parity')}",
    }


def summary_rows(cmp, s: Scenario, ref: Scenario | None = None) -> list[tuple[str, str, str, str, bool]]:
    """`ref`: the other scenario of a
    two-scenario comparison; the break-even ages are the plan's people's, and the label says so when the other's differ."""
    p, b, d = cmp.plan_summary, cmp.baseline_summary, cmp.diff
    f = lambda x: "not available" if x is None else f"{round(x):,}".replace("-", "−")
    rows = [
        ("Ending portfolio", "ending", True),
        ("Ending portfolio, present value", "ending_pv", True),
        ("Federal tax, lifetime", "federal_tax", False),
        ("State tax, lifetime", "state_tax", False),
        ("Federal and state tax, present value", "taxes_pv", False),
        ("Medicare surcharges, lifetime (not in taxes)", "irmaa", False),
        ("After-tax income, lifetime", "after_tax_income", True),
        ("After-tax income, present value", "after_tax_income_pv", True),
        ("RMDs from your IRAs, lifetime", "rmds", None),
        (
            "Heirs' tax on the IRAs, drawn over 10 years after the plan, present value"
            if cmp.plan_heirs.years
            else "Heirs' tax, one-year estimate (RPM parity)",
            "heirs_tax",
            False,
        ),
    ]
    if p.aca_credit or p.aca_premium or b.aca_credit or b.aca_premium:  # SPEC 6.2: shown only when the ACA estimate is on
        rows += [("ACA premium tax credit, lifetime", "aca_credit", True), ("ACA net premium, lifetime", "aca_premium", False)]
    out = [
        (
            a,
            f(getattr(p, k)),
            f(getattr(b, k)),
            signed(getattr(d, k)) if getattr(d, k) is not None else "not available",
            worse(getattr(d, k), g),
        )
        for a, k, g in rows
    ]
    label = "Break-even age" + (", plan's ages" if ref and [x.birth_year for x in ref.people] != [x.birth_year for x in s.people] else "")
    out.append((label, "—", "—", break_even(cmp, s)["value"], False))  # neutral, as on the strip
    pe, be = aca_eligible_years(cmp.plan.rows), aca_eligible_years(cmp.baseline.rows)
    for i, (x, y) in enumerate(zip(pe, be) if aca_possible(s) else ()):
        out.append(
            (f"ACA-eligible years{f', person {i + 1}' * (len(pe) > 1)}", f(x), f(y), signed(x - y), False)
        )  # neutral: an eligibility count (6.2), not an outcome
    return out


# --- Sweep -----------------------------------------------------------------------------------------------------

SWEEP_MEASURES = {  # Outcome field -> (name, unit); years are counts, the rest present value (SPEC 9.5)
    "net": ("Value of conversions", "$"),  # first: the default
    "taxes": ("Lifetime tax with Medicare surcharges", "$"),
    "heirs_tax": ("Heirs' tax", "$"),
    "irmaa_years": ("Years with a Medicare surcharge", "years"),
    "aca_years": ("Years without the ACA credit", "years"),
}


def sweep_measures(s: Scenario) -> dict[str, tuple[str, str]]:
    """The measures that mean something for this plan: the Medicare and ACA counts need their inputs."""
    return {k: m for k, m in SWEEP_MEASURES.items() if (k != "irmaa_years" or s.medicare) and (k != "aca_years" or s.aca)}


def target_key(t: sweep.Target) -> str:
    """A target as a form value: "none", "bracket:0.22", "irmaa:2", "aca:1.5", "agi:80000"."""
    return "none" if t[0] is None else f"{t[0]}:{t[1].normalize():f}"


def target_of(key: str) -> sweep.Target | None:
    if key.startswith("agi:"):  # any amount: it is the plan's own, whatever it is
        try:
            amount = D(key[4:])
        except InvalidOperation:
            return None
        return ("agi", amount) if amount.is_finite() and 0 <= amount < 10**12 else None
    return next((t for t in sweep.BRACKET_TARGETS + sweep.IRMAA_TARGETS + sweep.ACA_TARGETS if target_key(t) == key), None)


def target_names(t: sweep.Target) -> tuple[str, str]:
    """(short, long) names: a chart axis label and a table row heading."""
    kind, v = t
    if kind is None:
        return "No fill", "No conversions"
    if kind == "bracket":
        return f"{v * 100:.0f}%", f"Top of the {v * 100:.0f}% bracket"
    if kind == "aca":
        return f"ACA {v * 100:.0f}%", f"ACA income at {v * 100:.0f}% of the poverty guideline"
    if kind == "agi":
        return f"AGI {charts.money(float(v))}", f"AGI at ${v:,.0f} (the plan's own amount)"
    return f"Tier {v}", f"IRMAA tier {v}" + (" (no surcharge)" if v == 0 else "")


def sweep_view(s: Scenario, sw: sweep.Sweep, current: tuple[sweep.Outcome, int], own_base: sweep.Outcome | None = None) -> dict:
    """Rows (with a bar per measure) and the baseline line for the whole-plan test. `current` is the plan as it stands (its outcome and fill warnings), for its own row
    when no target is the plan (entered amounts, a calculated schedule, a fill over other ages). `own_base` is the draft's own baseline when the test's
    plan has an account the draft lacks (a Conversion Roth with conversions off): then no row is the draft, and its row is measured against that."""
    measures = sweep_measures(s)
    c = s.conversions
    f = c.fills[0] if c and len(c.fills) == 1 else None  # several limits (7.6.2) are no single target
    mine = None  # the target the plan already is: the same fill over the same ages, or no conversions at all
    if f and (f.start_age, f.end_age) == (sw.start_age, sw.end_age) and not (c.schedule or any(a for _, a in c.entered)):  # no floor
        mine = (f.kind, f.value)
    elif c and not (c.fills or c.schedule or any(a for _, a in c.entered)) and own_base is None:
        mine = sweep.NO_FILL
    best = {}
    for m in measures:
        vals = [getattr(r.diff, m) for r in sw.rows]
        if len(set(vals)) > 1:  # a measure no target moves has no best
            best[m] = sw.best(m).target
    own = _sub(current[0], own_base or sw.baseline) if mine is None else None  # the plan's own row, when no target is it
    diffs = [r.diff for r in sw.rows] + ([own] if own else [])
    # one bar per measure, from the zero rule: its place and length as a share of the widest span over every row
    span = {m: (min(0, *(getattr(d, m) for d in diffs)), max(0, *(getattr(d, m) for d in diffs))) for m in measures}

    def cells(d):
        out = []
        for m in measures:
            x, (lo, hi) = getattr(d, m), span[m]
            whole = float(hi - lo) or 1.0
            out.append(
                dict(
                    text=signed(x),
                    bad=worse(x, sweep.HIGHER_IS_BETTER[m]),
                    left=float(min(x, 0) - lo) / whole * 100,
                    width=abs(float(x)) / whole * 100,
                    zero=float(-lo) / whole * 100,
                )
            )
        return out

    rows = [
        dict(
            key=target_key(r.target),
            name=target_names(r.target)[0],
            long=target_names(r.target)[1],
            warnings=r.warnings,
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
                key=None,
                name="Current plan",
                long="The plan as it stands",
                cells=cells(own),
                warnings=current[1],
                best=[],
                current=own_base is None,
            ),
        )
    b = sw.baseline
    line = f"Baseline: ending portfolio {b.ending:,}, lifetime tax {b.taxes:,}, heirs' tax {b.heirs_tax:,}."
    return dict(
        measures=measures,
        rows=rows,
        baseline=line,
        start_age=sw.start_age,
        end_age=sw.end_age,
        ages=age_span(str(sw.start_age), "" if sw.end_age is None else str(sw.end_age)),
    )


def limit_compare_view(lc: sweep.LimitCompare, s: Scenario, last_age: int) -> dict:
    """SPEC 9.5.1: the rows of a limit comparison. `act` is "use" (set limit n to the row's target; add it as limit 1 when the plan has none),
    "remove" (the Without row), or None (the draft)."""
    n = lc.n
    best = lc.best()
    old = s.conversions.fills[n - 1] if n else None

    def name(r: sweep.SweepRow) -> str:
        return f"Without target {n}" if r.target == sweep.NO_FILL else sweep.Fill(*r.target).label()

    def cells(r: sweep.SweepRow) -> list[tuple[str, bool]]:
        return [(signed(getattr(r.diff, m)), worse(getattr(r.diff, m), sweep.HIGHER_IS_BETTER[m])) for m in ("net", "taxes", "heirs_tax")]

    rows = [
        dict(
            name=f"Your draft · {old.label() if old else 'Step 1 only'}",
            cells=cells(lc.draft),
            warnings=lc.draft.warnings,
            act=None,
            top=best is lc.draft,
            key="",
        )
    ]
    for r in lc.rows:
        rows.append(
            dict(
                name=name(r),
                cells=cells(r),
                warnings=r.warnings,
                act="remove" if r.target == sweep.NO_FILL else "use",
                top=best is r,
                key=target_key(r.target),
            )
        )
    span = f"age {lc.start_age} to " + ("the end of the plan" if lc.end_age is None else str(lc.end_age))
    # rows the plan has no inputs for are not compared: say so when the span reaches the years they matter (SPEC 9.5.1)
    end = last_age if lc.end_age is None else min(lc.end_age, last_age)  # a blank To age runs to the owner's age in the plan's final year
    skipped = dict(aca=s.aca is None and lc.start_age < 65, medicare=s.medicare is None and end >= 65)
    return dict(n=n, rows=rows, heading=f"Target {n} · {span}" if n else f"Whole plan · {span}", span=span, skipped=skipped)
