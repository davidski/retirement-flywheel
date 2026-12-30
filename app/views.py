"""View models: what each tab shows, computed from an engine Comparison. Pure, no I/O.

Dollars: views default to today's dollars, the nominal amount divided by (1 + inflation) ^ (years since the plan's
first year; a comparison's rows may start later, so the exponent is the row's year less the plan's start year). The
engine stays nominal; the Roth conversions tab always shows nominal figures, because bracket thresholds are the tax
law's dollars of that year.
"""

import csv
import io
import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from app import charts, form, notes
from app.form import _year_data
from engine import Scenario, YearRow, rnd, sweep
from engine.compare import _sub
from engine.medicare import ACA_HIGH, ACA_LOW, poverty_guideline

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
    return _year_data(year, s.federal_index, s.round_to)["federal"]["brackets"]["mfj" if mfj else "single"]


def marginal(s: Scenario, row: YearRow) -> Decimal:
    """Rate of the highest ordinary bracket with income (SPEC 9.2); 0 with none."""
    ot = row.tax.ordinary_taxable
    return max((r for lo, r in brackets(s, row.year, row.household.mfj) if lo <= ot), default=ZERO) if ot > 0 else ZERO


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
                "ages": " and ".join(str(r.year - p.birth_year) if a else "deceased" for p, a in zip(s.people, h.alive)),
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
                "aca_credit": d(aca.credit if aca else ZERO),
                "aca_premium": d(aca.premium if aca else ZERO),
                "aca_paid": d(aca_paid),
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


def column_sets(s: Scenario) -> dict[str, tuple[str, list[tuple[str, str, str]]]]:
    """name -> (label, [(figure key, header, kind)]). Account columns come from `acct_end:<name>` keys."""
    names = [k for k in ("taxable", *(a.name for a in s.accounts))]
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
                *([("qcd", "QCDs to charity", "money")] if s.qcds else []),
                ("scheduled", "Withdrawals", "money"),
                ("automatic", "Automatic withdrawals", "money"),
                *([("spia", "Annuity payments", "money")] if s.spia else []),
                *([("event_net", "Cash events, net", "money")] if s.events else []),
                ("spending", "Expenses", "money"),
                ("net_taxable", "Net to taxable", "money"),
            ],
        ),
        "accounts": ("Accounts", first + [(f"acct_end:{k}", f"{pretty(k)}, end", "money") for k in names] + [("end", "Total", "money")]),
    }
    if aca:  # SPEC 6.2: the premium tax credit estimate, reported whether or not the net premium is an expense
        sets["health"] = (
            "Health insurance",
            first
            + [
                ("aca_benchmark", "ACA benchmark premium", "money"),
                ("aca_credit", "ACA premium tax credit", "money"),
                ("aca_premium", "ACA net premium", "money"),
            ]
            + ([("irmaa", "IRMAA", "money"), ("premiums", "Base Medicare premiums", "money")] if s.medicare else []),
        )
    return sets


def year_table(s: Scenario, plan: list[dict], base: list[dict], which: str) -> Table:
    cols = column_sets(s)[which][1]
    rows = []
    for p, b in zip(plan, base):
        p = {**p, "vs": p["end"] - b["end"]}
        rows.append([_cell(kind, p["acct_end"][k.split(":")[1]] if k.startswith("acct_end:") else p[k], s.round_to) for k, _, kind in cols])
    return Table([h for _, h, _ in cols], rows, {i for i, (_, _, kind) in enumerate(cols) if kind != "text"}, [p["year"] for p in plan])


def csv_text(s: Scenario, plan: list[dict], base: list[dict], dol: Dollars) -> str:
    """Every column of every year-by-year tab, once each, plus the baseline's year-end portfolio, in the view's dollars."""
    cols = {}
    for _, cs in column_sets(s).values():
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
    extra = [  # the lines of the return that exist only with these inputs
        ("QCDs paid to charity", d(r.qcd)),
        ("QCD not excluded (IRA contribution offset)", d(r.qcd_taxable)),
        ("Taxable part of annuity payments (SPIA)", d(r.spia.taxable if r.spia else ZERO)),
        ("Long-term capital gain from cash events", d(r.events.ltcg if r.events else ZERO)),
        ("Long-term capital gain from taxable-account sales", d(r.realized_gain)),
    ]
    ret[3:3] = [(a, x) for a, x in extra if x != 0]  # before the AGI they feed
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
        "basis": None  # 4.5 is off with a blank basis input and under parity (P18)
        if s.taxable_basis is None or s.parity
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


def conv_summary(s: Scenario) -> str:
    """One sentence for Setup: how the conversions are set. The inputs live on the Roth conversions tab."""
    c = s.conversions
    if not c:
        return "No conversions are planned."
    owner = next(a.owner for a in s.accounts if a.name == c.source)
    who = f"Person {owner + 1}'s" if len(s.people) > 1 else "Your"
    parts = []
    if c.entered:
        total = sum((a for _, a in c.entered), ZERO)
        parts.append(f"{len(c.entered)} amounts entered by year, ${round(total):,} in all")
    if sc := c.schedule:
        ends = f"to {sc.end_age}" if sc.end_age is not None else "to the end of the plan"
        parts.append(f"${round(sc.amount):,} a year from age {sc.start_age} {ends}, changing {sc.change * 100:.1f}% a year")
    if f := c.fill:
        goal = {
            "bracket": f"the top of the {f.value * 100:.0f}% bracket",
            "irmaa": "no Medicare surcharge" if f.value == 0 else f"IRMAA tier {int(f.value)}",
            "aca": f"{f.value * 100:.0f}% of the poverty guideline (ACA)",
            "agi": f"an AGI of ${round(f.value):,}" + (f", changing {f.change * 100:.1f}% a year" if f.change else ""),
        }[f.kind]
        parts.append(f"fill to {goal}, ages {f.start_age} {'to ' + str(f.end_age) if f.end_age is not None else 'to the end of the plan'}")
    body = "; ".join(parts) if parts else "no amounts set"
    return f"{who} IRA to Roth: {body}." + (
        " With a fill, each year converts the larger of the amount and the fill." if f and len(parts) > 1 else ""
    )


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


def conversion_rows(s: Scenario, rows: list[YearRow], accounts: tuple[str, str] = ("IRA 1", "Roth 1")) -> list[dict]:
    """Nominal figures per year for the conversions grid: where the conversion sits in the federal brackets.
    `accounts` (source, target) names the accounts when the plan has no conversions (withdrawals alone also need none)."""
    c = s.conversions
    src, tgt = (c.source, c.target) if c else accounts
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
    return out


# --- Results ---------------------------------------------------------------------------------------------------

# The picker's labelled categories, in order: group -> {chart key: label}.
CHART_GROUPS = {
    "Balances": {"balance": "Portfolio balance", "accounts": "Balance by account", "taxable_balance": "Taxable account balance"},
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


def chart(which: str, s: Scenario, rows, base_rows, plan: list[dict], base: list[dict], unit: str = ""):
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
        return charts.bars(ages, years, {"Taxable": tx, "Not taxable": [a - b for a, b in zip(ss, tx)]}, "Social Security, taxable and not")
    if which == "rmds":
        inh = fl("inherited_rmd")
        return charts.bars(
            ages, years, {"Owners' IRAs": [a - b for a, b in zip(fl("rmd"), inh)], "Inherited IRAs": inh}, "Required minimum distributions"
        )
    return charts.balance(ages, years, fl("end"), fl("end", base), marks(s, rows), unit=unit)


# --- Summary strip and Compare ---------------------------------------------------------------------------------


def signed(x) -> str:
    x = round(x)
    return "0" if x == 0 else f"{'+' if x > 0 else '−'}{abs(x):,}"


def strip(cmp, s: Scenario, nominal: bool, settings) -> list[dict]:
    """Plan minus baseline, the figures that stay above every tab. `good` = +1 when more is better, -1 when less is.
    The heirs' tax stands at the plan's end; in present value it is discounted N more years, as the sweep does (SPEC 9.5)."""
    d = cmp.diff
    flow = (1 + s.inflation) * (1 + settings.discount_rate)
    heirs = cmp.heirs_benefit if nominal else rnd(cmp.heirs_benefit / flow ** len(cmp.years), s.round_to)
    items = [
        ("Ending portfolio", d.ending if nominal else d.ending_pv, 1),
        ("Lifetime income tax", d.taxes if nominal else d.taxes_pv, -1),
        ("Investment growth and income, after tax", d.after_tax_income if nominal else d.after_tax_income_pv, 1),
        ("Heirs' tax avoided" + (", at plan end" if nominal else ""), heirs, 1),
    ]
    return [{"label": a, "value": signed(x or ZERO), "bad": bool(x) and (x > 0) != (g > 0)} for a, x, g in items] + [
        {"label": "Years ahead of baseline", "value": f"{cmp.years_above} of {len(cmp.years)}", "bad": False}
    ]


def setup_sums(v: dict[str, str]) -> dict[str, str]:
    """One line per collapsed Setup section: its current values, from the form's text."""

    def nonzero(k):
        try:
            return bool(D(re.sub(r"[,$\s]", "", v[k])))
        except InvalidOperation:
            return False

    on = lambda k: "on" if v[k] == "1" else "off"
    n = nonzero("inh1_balance") + nonzero("inh2_balance")

    def amount(k):  # as typed unless it is a plain number
        try:
            return f"{D(re.sub(r'[,$\s]', '', v[k])):,.0f}"
        except InvalidOperation:
            return v[k]

    used = lambda *keys: any(v.get(k, "").strip() for k in keys)  # a slot with any of these filled is in use
    wd = sum(
        used(*(f"wd_{slug}_{i}_{f}" for f in ("amount", "start", "end"))) for slug, _, _, count in form.WD_ROWS for i in range(1, count + 1)
    )
    qcds = sum(used(*(f"qcd{i}_{f}" for f in ("amount", "start", "years"))) for i in range(1, form.QCD_SLOTS + 1))
    events = sum(
        used(f"ev{i}_age", f"ev{i}_label") or any(nonzero(f"ev{i}_{f}") for f in ("in", "out", "ltcg"))
        for i in range(1, form.EVENT_SLOTS + 1)
    )
    ctb = sum(used(*(f"ctb_{slug}_{f}" for f in ("amount", "start", "end"))) for slug, _, _ in form.ACCOUNT_SLOTS)
    steps = sum(used(f"step{i}_age", f"step{i}_pct") for i in range(1, form.rows(v, "step") + 1))
    temps = sum(used(*(f"temp{i}_{f}" for f in ("amount", "start", "end"))) for i in range(1, form.rows(v, "temp") + 1))
    adjs = sum(used(f"{pre}{i}_year", f"{pre}{i}_amount") for pre in ("xadj", "aadj") for i in range(1, form.rows(v, pre) + 1))
    share = lambda odd: f"{odd} differ{'s' * (odd == 1)} from federal" if odd else "as in federal AGI"
    odd = lambda m: sum(v[f"{m}state_inc_{s}"] != x for s, x in form.SHARE_DEFAULT.items())
    state = {
        "none": "none",
        "flat": f"flat {v['state_rate']}% of {'AGI' if v['state_base'] == 'agi' else 'taxable income'}",
        "brackets": "brackets",
    }[v["state_method"]] + (f", then {v['m_state_method']} from {v['state_move_year']}" if v["state_move_year"].strip() else "")
    plural = lambda n, word: f"{n} {word}{'s' * (n != 1)}" if n else "none"
    return {
        "withdrawals": plural(wd, "schedule"),
        "contributions": plural(ctb, "account"),
        "steps": plural(steps, "step"),
        "temps": plural(temps, "expense"),
        "adjs": plural(adjs, "adjustment"),
        "state": state,
        "shares": share(odd("")),
        "m_shares": share(odd("m_")),
        "qcds": plural(qcds, "stream"),
        "events": plural(events, "event"),
        "spia": f"${amount('spia_price')} buys ${amount('spia_income')} a year from age {v['spia_start_age']}"
        if v["spia"] == "1"
        else "none",
        "health": f"ACA {on('aca')}, Medicare {on('medicare')}",
        "inherited": f"{n} inherited IRA{'s' * (n != 1)}" if n else "none",
        "returns": "one return per account" if v["ret_method"] == "a" else "by asset class",
        "comparison": f"discount {v['discount_rate']}%, heirs' tax {v['heirs_rate']}%",
        "rpm": f"parity mode {on('parity')}",
    }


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
            "Heirs' tax on the IRAs, drawn over 10 years after the plan, present value"
            if cmp.plan_heirs.years
            else "Heirs' tax, one-year estimate (RPM parity)",
            "heirs_tax",
        ),
    ]
    if p.aca_credit or p.aca_premium or b.aca_credit or b.aca_premium:  # SPEC 6.2: shown only when the ACA estimate is on
        rows += [("ACA premium tax credit, lifetime", "aca_credit"), ("ACA net premium, lifetime", "aca_premium")]
    return [
        (a, f(getattr(p, k)), f(getattr(b, k)), signed(getattr(d, k)) if getattr(d, k) is not None else "not available") for a, k in rows
    ]


# --- Sweep -----------------------------------------------------------------------------------------------------

SWEEP_MEASURES = {  # Outcome field -> (name, unit); years are counts, the rest present value (SPEC 9.5)
    "ending": ("Ending portfolio", "$"),
    "taxes": ("Lifetime tax with Medicare surcharges", "$"),
    "after_tax": ("Investment growth and income, after tax", "$"),
    "heirs_tax": ("Heirs' tax", "$"),
    "net": ("Ending portfolio less heirs' tax", "$"),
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


def sweep_view(s: Scenario, sw: sweep.Sweep, current: tuple[sweep.Outcome, int]) -> dict:
    """Rows, charts and the baseline line for the Sweep tab. `current` is the plan as it stands (its outcome and fill warnings), for its own row
    when no target is the plan (entered amounts, a calculated schedule, a fill over other ages)."""
    measures = sweep_measures(s)
    c = s.conversions
    f = c.fill if c else None
    mine = None  # the target the plan already is: the same fill over the same ages, or no conversions at all
    if f and (f.start_age, f.end_age) == (sw.start_age, sw.end_age) and not (c.schedule or any(a for _, a in c.entered)):  # no floor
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
                cells=cells(_sub(current[0], sw.baseline)),
                warnings=current[1],
                best=[],
                current=True,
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
