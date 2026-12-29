"""Throwaway demo: a form around engine.project, a multi-year projection with table and SVG chart.
Stdlib only, localhost only. Synthetic default household."""

import sys
from decimal import Decimal, InvalidOperation
from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs

from app import store
from engine import Account, IncomeStream, MedicareConfig, Person, Scenario, Settings, SSBenefit, StateRules, compare
from engine.conversions import Conversions, Schedule

SETTINGS = Settings()  # the form's defaults for the comparison settings


def txt(d):
    """A Decimal as plain canonical text: 4.00 -> "4", 4E+5 -> "400000"."""
    return format(d.normalize(), "f")


# (group, [(field, label, default)]). Rates are entered in percent. Person-2 fields are ignored when people = 1.
GROUPS = [
    (
        "Plan",
        [
            ("start_year", "Start year", "2027"),
            ("years", "Years (1-40)", "30"),
            ("round_to", "Round to ($)", "100"),
            ("people", "People (1 or 2)", "2"),
        ],
    ),
    (
        "Household",
        [
            ("p1_birth", "Person 1 birth year", "1962"),
            ("p1_death", "Person 1 death age (blank = none)", "95"),
            ("p2_birth", "Person 2 birth year", "1964"),
            ("p2_death", "Person 2 death age (blank = none)", "95"),
        ],
    ),
    (
        "Accounts",
        [
            ("taxable_balance", "Taxable balance", "400000"),
            ("taxable_return", "Taxable return %", "4"),
            ("qualified_share", "Qualified share of taxable earnings %", "80"),
            ("taxable_minimum", "Taxable minimum (auto withdrawals)", "50000"),
            ("p1_ira", "P1 IRA balance", "900000"),
            ("p1_ira_return", "P1 IRA return %", "5"),
            ("p1_roth", "P1 Roth balance", "150000"),
            ("p1_roth_return", "P1 Roth return %", "5"),
            ("p2_ira", "P2 IRA balance", "450000"),
            ("p2_ira_return", "P2 IRA return %", "5"),
            ("p2_roth", "P2 Roth balance", "100000"),
            ("p2_roth_return", "P2 Roth return %", "5"),
        ],
    ),
    (
        "Spending",
        [
            ("living_expenses", "Living expenses, year 1", "90000"),
            ("inflation", "Inflation %", "2.5"),
            ("state_rate", "State flat tax % of AGI (0 = none)", "4"),
        ],
    ),
    (
        "Income",
        [
            ("p1_ss", "P1 Social Security at FRA, per year", "36000"),
            ("p1_ss_age", "P1 claiming age", "67"),
            ("p2_ss", "P2 Social Security at FRA, per year", "24000"),
            ("p2_ss_age", "P2 claiming age", "67"),
            ("pension", "P1 pension, per year", "18000"),
            ("pension_age", "Pension start age", "65"),
            ("pension_change", "Pension yearly change %", "0"),
        ],
    ),
    (
        "Roth conversions (P1 IRA to P1 Roth; 0 = none)",
        [
            ("conv_amount", "Start amount", "40000"),
            ("conv_change", "Yearly change %", "0"),
            ("conv_from", "From age", "65"),
            ("conv_to", "To age (blank = horizon)", "74"),
        ],
    ),
    (
        "Comparison with the baseline (no conversions)",
        [
            ("discount_rate", "Real discount rate %", txt(SETTINGS.discount_rate * 100)),
            ("heirs_rate", "Heirs' tax rate %", txt(SETTINGS.heirs_rate * 100)),
        ],
    ),
]
CHECKS = {
    "auto": ("Automatic withdrawals", True),
    "medicare": ("Medicare (IRMAA)", True),
    "parity": ("Parity (RPM quirk P11: no senior-deduction phase-out)", False),
}
DEFAULTS = {k: d for _, fs in GROUPS for k, _, d in fs}
LABEL = {k: lab for _, fs in GROUPS for k, lab, _ in fs}
MAX_BODY = 10_000
BIG = 10**12

CSS = """body{font:14px sans-serif;margin:1rem auto;max-width:96rem;padding:0 1rem}
fieldset{margin:.6rem 0}.g{display:grid;grid-template-columns:repeat(auto-fill,minmax(14rem,1fr));gap:.3rem 1rem}
.g label{display:block}.g input{width:100%;box-sizing:border-box}
.wide{overflow-x:auto}table{border-collapse:collapse;font-size:12px}
td,th{border:1px solid #ccc;padding:.15rem .4rem;text-align:right;white-space:nowrap}th{background:#eee}
.err{color:#b00;font-weight:bold}.ok{color:#060;font-weight:bold}th:first-child{text-align:left}.warn{color:#850}svg{max-width:100%}"""


def num(v, key, lo=0, hi=BIG):
    try:
        d = Decimal(v[key].strip())
    except InvalidOperation:
        raise ValueError(f"{LABEL[key]}: not a number") from None
    if not d.is_finite() or not lo <= d <= hi:
        raise ValueError(f"{LABEL[key]}: must be between {lo} and {hi}")
    return d


def whole(v, key, lo, hi):
    d = num(v, key, lo, hi)
    if d != d.to_integral_value():
        raise ValueError(f"{LABEL[key]}: must be a whole number")
    return int(d)


def pct(v, key, lo=-50, hi=100):
    return num(v, key, lo, hi) / 100


def opt_whole(v, key, lo, hi):
    return None if not v[key].strip() else whole(v, key, lo, hi)


def build(v, c):
    n = whole(v, "people", 1, 2)
    people = tuple(Person(whole(v, f"p{i}_birth", 1900, 2100), death_age=opt_whole(v, f"p{i}_death", 0, 120)) for i in (1, 2)[:n])
    accounts = []
    for i in (1, 2)[:n]:
        for kind, label in (("ira", "IRA"), ("roth", "Roth")):
            accounts.append(Account(f"P{i} {label}", kind, num(v, f"p{i}_{kind}"), pct(v, f"p{i}_{kind}_return"), i - 1))
    inflation = pct(v, "inflation", -10, 50)
    ss = tuple(
        SSBenefit(i - 1, num(v, f"p{i}_ss"), whole(v, f"p{i}_ss_age", 62, 70), cola=inflation) for i in (1, 2)[:n] if num(v, f"p{i}_ss") > 0
    )
    incomes = ()
    if num(v, "pension") > 0:
        incomes = (IncomeStream("pension", num(v, "pension"), pct(v, "pension_change"), whole(v, "pension_age", 0, 120)),)
    conv = None
    if num(v, "conv_amount") > 0:
        conv = Conversions(
            "P1 IRA",
            "P1 Roth",
            schedule=Schedule(num(v, "conv_amount"), pct(v, "conv_change"), whole(v, "conv_from", 0, 120), opt_whole(v, "conv_to", 0, 120)),
        )
    state = pct(v, "state_rate", 0, 20)
    return Scenario(
        start_year=whole(v, "start_year", 2026, 2100),
        years=whole(v, "years", 1, 40),
        people=people,
        accounts=tuple(accounts),
        taxable_balance=num(v, "taxable_balance"),
        taxable_return=pct(v, "taxable_return"),
        qualified_share=pct(v, "qualified_share", 0, 100),
        living_expenses=num(v, "living_expenses"),
        inflation=inflation,
        auto_withdrawals=c["auto"],
        taxable_minimum=num(v, "taxable_minimum"),
        round_to=num(v, "round_to", Decimal("0.01"), 10_000),
        federal_index=inflation,  # ponytail: brackets index with inflation after the last data year; no separate input
        parity=c["parity"],
        ss=ss,
        incomes=incomes,
        conversions=conv,
        states=(StateRules("State", flat_rate=state, flat_base="agi"),) if state else (),
        medicare=MedicareConfig() if c["medicare"] else None,  # the app models Medicare by default; the engine leaves it opt-in (SPEC 6)
    )


def settings_of(v):
    return Settings(discount_rate=pct(v, "discount_rate"), heirs_rate=pct(v, "heirs_rate", 0, 100))


def compute(v, c):
    """Form values -> (Scenario, plan Projection, Comparison with its baseline). ValueError carries a message
    fit for the form."""
    try:
        s = build(v, c)
        cmp = compare(s, settings=settings_of(v))
        return s, cmp.plan, cmp
    except FileNotFoundError:
        raise ValueError(f"no reference data for year {v['start_year']}") from None
    except (InvalidOperation, ArithmeticError, KeyError):
        raise ValueError("the engine rejected these numbers (out of range?)") from None
    except ValueError as e:
        if str(e).split(":")[0] in LABEL.values():
            raise
        raise ValueError(
            "the engine rejected these inputs (claiming age before current age, birth after start year, conversion ages, ...)"
        ) from None


def form_of(s, st):
    """The form values and checkboxes that build to scenario `s` with settings `st`: the inverse of `build`. Refuses
    (ValueError) a scenario the form cannot express, so a loaded file is shown exactly or not at all. Person-2 fields
    of a one-person scenario keep their defaults."""
    why = "this scenario was not made by the demo form (it uses inputs the form cannot show)"
    try:
        v, n = dict(DEFAULTS), len(s.people)
        acct = {a.name: a for a in s.accounts}
        v.update(
            start_year=str(s.start_year),
            years=str(s.years),
            round_to=txt(s.round_to),
            people=str(n),
            taxable_balance=txt(s.taxable_balance),
            taxable_return=txt(s.taxable_return * 100),
            qualified_share=txt(s.qualified_share * 100),
            taxable_minimum=txt(s.taxable_minimum),
            living_expenses=txt(s.living_expenses),
            inflation=txt(s.inflation * 100),
            state_rate=txt(s.states[0].flat_rate * 100) if s.states else "0",
            discount_rate=txt(st.discount_rate * 100),
            heirs_rate=txt(st.heirs_rate * 100),
        )
        for i, p in enumerate(s.people, 1):
            v[f"p{i}_birth"], v[f"p{i}_death"] = str(p.birth_year), "" if p.death_age is None else str(p.death_age)
            for kind, label in (("ira", "IRA"), ("roth", "Roth")):
                a = acct[f"P{i} {label}"]
                v[f"p{i}_{kind}"], v[f"p{i}_{kind}_return"] = txt(a.balance), txt(a.rate * 100)
            b = next((b for b in s.ss if b.owner == i - 1), None)
            v[f"p{i}_ss"] = txt(b.pia) if b else "0"
            if b:
                v[f"p{i}_ss_age"] = str(b.claim_age)
        v["pension"] = "0"
        if s.incomes:
            i = s.incomes[0]
            v.update(pension=txt(i.amount), pension_change=txt(i.change * 100), pension_age=str(i.start_age))
        v["conv_amount"] = "0"
        if s.conversions:
            sc = s.conversions.schedule
            v.update(
                conv_amount=txt(sc.amount),
                conv_change=txt(sc.change * 100),
                conv_from=str(sc.start_age),
                conv_to="" if sc.end_age is None else str(sc.end_age),
            )
        c = {"auto": s.auto_withdrawals, "medicare": s.medicare is not None, "parity": s.parity}
        if build(v, c) != s or settings_of(v) != st:
            raise ValueError(why)
        return v, c
    except (ValueError, KeyError, IndexError, AttributeError, TypeError, ArithmeticError):
        raise ValueError(why) from None


def fmt(x):
    return f"{x:,.0f}"


def chart(rows, base=None):
    """End balances by account and in total; `base` (the baseline's rows) adds its total as a dashed line."""
    w, h, l, b, t = 760, 300, 70, 30, 10  # noqa: E741
    series = {"Total": [sum(r.end.values()) for r in rows]}
    if base:
        series["Baseline total"] = [sum(r.end.values()) for r in base]
    series.update({("Taxable" if k == "taxable" else k): [r.end[k] for r in rows] for k in rows[0].end})
    lo, hi = min(0, min(min(s) for s in series.values())), max(1, max(max(s) for s in series.values()))
    x = lambda i: l + (w - l - 10) * i / max(len(rows) - 1, 1)
    y = lambda val: t + (h - t - b) * (hi - val) / (hi - lo)
    colors = ["#000", "#c60", "#06c", "#0a0", "#a0a", "#0aa", "#888"]
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h + 20}" font-size="11" font-family="sans-serif">']
    for val in (lo, (lo + hi) / 2, hi):
        out.append(
            f'<line x1="{l}" x2="{w - 10}" y1="{y(val):.1f}" y2="{y(val):.1f}" stroke="#ddd"/>'
            f'<text x="{l - 4}" y="{y(val) + 4:.1f}" text-anchor="end">{val / 1_000_000:.2f}M</text>'
        )
    for i in (0, len(rows) - 1):
        out.append(f'<text x="{x(i):.1f}" y="{h - b + 14}" text-anchor="middle">{rows[i].year}</text>')
    k = 0  # colour index: the baseline reuses the total's black, dashed
    for j, (name, vals) in enumerate(series.items()):
        dashed = name == "Baseline total"
        color = colors[0 if dashed else k % 7]
        k += not dashed
        dash = ' stroke-dasharray="6 4"' if dashed else ""
        pts = " ".join(f"{x(i):.1f},{y(val):.1f}" for i, val in enumerate(vals))
        out.append(
            f'<polyline fill="none" stroke="{color}" stroke-width="{2.5 if j == 0 else 1.5}"'
            f'{dash} points="{pts}"/>'
            f'<text x="{l + 110 * j}" y="{h + 12}" fill="{color}">{"- - " if dashed else "&#9632; "}{escape(name)}</text>'
        )
    return "".join(out) + "</svg>"


def table(s, p):
    names = list(p.rows[0].end)
    lab = lambda k: "Taxable" if k == "taxable" else escape(k)
    head = (
        ["Year", "Ages"]
        + [f"{lab(k)} start" for k in names]
        + [f"{lab(k)} end" for k in names]
        + ["RMD", "Conversion", "Social Security", "AGI", "Federal tax", "State tax", "IRMAA", "Expenses (with IRMAA)", "Auto withdrawal"]
    )
    body = []
    for r in p.rows:
        hy = r.household
        ages = " / ".join(str(r.year - q.birth_year) if a else "&dagger;" for q, a in zip(s.people, hy.alive))
        cells = (
            [str(r.year), ages]
            + [fmt(r.start[k]) for k in names]
            + [fmt(r.end[k]) for k in names]
            + [
                fmt(x)
                for x in (
                    r.rmd,
                    r.conversion,
                    sum(hy.ss, Decimal(0)),
                    r.tax.agi,
                    r.tax.total - r.tax.state.tax,
                    r.tax.state.tax,
                    r.medicare.irmaa if r.medicare else 0,
                    r.living_expenses + r.temporary_expenses,
                    r.automatic,
                )
            ]
        )
        body.append("<tr>" + "".join(f"<td>{x}</td>" for x in cells) + "</tr>")
    return '<div class="wide"><table><tr>' + "".join(f"<th>{x}</th>" for x in head) + "</tr>" + "".join(body) + "</table></div>"


def compare_slot(cmp):
    """COMPARE-WITH-BASELINE (SPEC 9): plan, baseline and plan minus baseline, lifetime figures."""
    p, b, d = cmp.plan_summary, cmp.baseline_summary, cmp.diff
    n = lambda x: "n/a" if x is None else fmt(x)  # parity P3 has no baseline PV of the ending portfolio
    rows = [
        ("Ending portfolio", "ending"),
        ("Ending portfolio, present value", "ending_pv"),
        ("Federal + state taxes, lifetime", "taxes"),
        ("After-tax income, lifetime", "after_tax_income"),
        ("RMDs from owners' IRAs, lifetime", "rmds"),
        ("Heirs' tax, year after the plan", "heirs_tax"),
    ]
    body = "".join(f"<tr><th>{lab}</th>" + "".join(f"<td>{n(getattr(x, k))}</td>" for x in (p, b, d)) + "</tr>" for lab, k in rows)
    return (
        '<h2>Plan against baseline (no Roth conversions)</h2><div class="wide"><table class="cmp"><tr><th></th><th>Plan</th>'
        f"<th>Baseline</th><th>Plan &minus; baseline</th></tr>{body}</table></div>"
        f"<p>Heirs' tax benefit (baseline minus plan, SPEC 9.3): <b>{fmt(cmp.heirs_benefit)}</b>. "
        f"The plan's portfolio ends above the baseline's in {cmp.years_above} years and below it in {cmp.years_below}. "
        "After-tax income is RPM's: account growth + income - tax, not spendable income.</p>"
    )


def page(v, c, error=None, result=None, name="", notice=None):
    e = escape
    form = "".join(
        f'<fieldset><legend>{e(g)}</legend><div class="g">'
        + "".join(f'<label>{e(lab)}<input type="text" name="{k}" value="{e(v[k])}"></label>' for k, lab, _ in fs)
        + "</div></fieldset>"
        for g, fs in GROUPS
    )
    form += "".join(
        f'<label><input type="checkbox" name="{k}"{" checked" if c[k] else ""}> {e(lab)}</label>' for k, (lab, _) in CHECKS.items()
    )
    saved = store.names()
    opts = "".join(f"<option>{e(x)}</option>" for x in saved)
    form += (
        '<fieldset><legend>Scenarios</legend><div class="g">'
        f'<label>Scenario name<input type="text" name="scenario_name" value="{e(name)}"></label>'
        f'<label>Saved scenarios<select name="load"{"" if saved else " disabled"}>{opts}</select></label></div>'
        '<button name="action" value="save">Save</button> '
        f'<button name="action" value="load"{"" if saved else " disabled"}>Load</button></fieldset>'
    )
    out = f'<p class="err">{e(error)}</p>' if error else ""
    out += f'<p class="ok">{e(notice)}</p>' if notice else ""
    if result:
        s, p, cmp = result
        out += (
            f"<h2>Projection: {len(p.rows)} years</h2>"
            + chart(p.rows, cmp.baseline.rows)
            + compare_slot(cmp)
            + "<h2>Year by year</h2>"
            + table(s, p)
            + "<h2>Warnings</h2>"
            + ("<ul>" + "".join(f'<li class="warn">{e(w)}</li>' for w in p.warnings) + "</ul>" if p.warnings else "<p>none</p>")
        )
    return (
        f"<!doctype html><meta charset=utf-8><title>RPMng demo</title><style>{CSS}</style>"
        f'<h1>RPMng demo</h1><form method=post>{form}<p><button name="action" value="run">Run</button></p></form>{out}'
    ).encode()


class Handler(BaseHTTPRequestHandler):
    def send(self, status, body):
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.send(200, page(DEFAULTS, {k: d for k, (_, d) in CHECKS.items()}))

    def do_POST(self):
        defaults_c = {k: d for k, (_, d) in CHECKS.items()}
        try:
            n = int(self.headers.get("Content-Length", 0))
        except ValueError:
            n = MAX_BODY + 1
        if n < 0 or n > MAX_BODY:
            return self.send(400, page(DEFAULTS, defaults_c, "request too large"))
        form = parse_qs(self.rfile.read(n).decode("utf-8", "replace"), keep_blank_values=True)
        v = {k: form.get(k, [d])[0] for k, d in DEFAULTS.items()}
        c = {k: k in form for k in CHECKS}  # an unchecked box is absent
        name, action = form.get("scenario_name", [""])[0].strip(), form.get("action", ["run"])[0]
        notice = None
        try:
            if action == "load":  # replaces the form with the saved scenario, then runs it
                name = form.get("load", [""])[0]
                try:
                    v, c = form_of(*store.load(name))
                except FileNotFoundError:
                    raise ValueError("no saved scenario with that name") from None
                except OSError:
                    raise ValueError("could not read that scenario") from None
                notice = f"Loaded {name}"
            elif action not in ("run", "save"):
                raise ValueError("unknown action")
            result = compute(v, c)
            if action == "save":
                try:
                    store.save(name, result[0], settings_of(v))
                except OSError:
                    raise ValueError("could not write the scenario") from None
                notice = f"Saved {name}"
        except ValueError as exc:
            return self.send(400, page(v, c, str(exc), name=name))
        except Exception:  # never leak a traceback to the browser
            return self.send(500, page(v, c, "internal error", name=name))
        self.send(200, page(v, c, result=result, name=name, notice=notice))

    def log_message(self, *args):
        pass


def serve(port=8000):
    return HTTPServer(("127.0.0.1", port), Handler)


if __name__ == "__main__":
    srv = serve(int(sys.argv[1]) if len(sys.argv) > 1 else 8000)
    print(f"http://127.0.0.1:{srv.server_port}/")
    srv.serve_forever()
