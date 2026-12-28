"""Throwaway demo: a form around engine.project, a multi-year projection with table and SVG chart.
Stdlib only, localhost only. Synthetic default household."""
import sys
from decimal import Decimal, InvalidOperation
from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs

from engine import Account, IncomeStream, MedicareConfig, Person, Scenario, SSBenefit, StateRules, project
from engine.conversions import Conversions, Schedule

# (group, [(field, label, default)]). Rates are entered in percent. Person-2 fields are ignored when people = 1.
GROUPS = [
    ("Plan", [("start_year", "Start year", "2027"), ("years", "Years (1-40)", "30"),
              ("round_to", "Round to ($)", "100"), ("people", "People (1 or 2)", "2")]),
    ("Household", [("p1_birth", "Person 1 birth year", "1962"), ("p1_death", "Person 1 death age (blank = none)", "95"),
                   ("p2_birth", "Person 2 birth year", "1964"), ("p2_death", "Person 2 death age (blank = none)", "95")]),
    ("Accounts", [("taxable_balance", "Taxable balance", "400000"), ("taxable_return", "Taxable return %", "4"),
                  ("qualified_share", "Qualified share of taxable earnings %", "80"), ("taxable_minimum", "Taxable minimum (auto withdrawals)", "50000"),
                  ("p1_ira", "P1 IRA balance", "900000"), ("p1_ira_return", "P1 IRA return %", "5"),
                  ("p1_roth", "P1 Roth balance", "150000"), ("p1_roth_return", "P1 Roth return %", "5"),
                  ("p2_ira", "P2 IRA balance", "450000"), ("p2_ira_return", "P2 IRA return %", "5"),
                  ("p2_roth", "P2 Roth balance", "100000"), ("p2_roth_return", "P2 Roth return %", "5")]),
    ("Spending", [("living_expenses", "Living expenses, year 1", "90000"), ("inflation", "Inflation %", "2.5"),
                  ("state_rate", "State flat tax % of AGI (0 = none)", "4")]),
    ("Income", [("p1_ss", "P1 Social Security at FRA, per year", "36000"), ("p1_ss_age", "P1 claiming age", "67"),
                ("p2_ss", "P2 Social Security at FRA, per year", "24000"), ("p2_ss_age", "P2 claiming age", "67"),
                ("pension", "P1 pension, per year", "18000"), ("pension_age", "Pension start age", "65"),
                ("pension_change", "Pension yearly change %", "0")]),
    ("Roth conversions (P1 IRA to P1 Roth; 0 = none)", [
        ("conv_amount", "Start amount", "40000"), ("conv_change", "Yearly change %", "0"),
        ("conv_from", "From age", "65"), ("conv_to", "To age (blank = horizon)", "74")]),
]
CHECKS = {"auto": ("Automatic withdrawals", True), "medicare": ("Medicare (IRMAA)", True),
          "parity": ("Parity (RPM quirk P11: no senior-deduction phase-out)", False)}
DEFAULTS = {k: d for _, fs in GROUPS for k, _, d in fs}
LABEL = {k: lab for _, fs in GROUPS for k, lab, _ in fs}
MAX_BODY = 10_000
BIG = 10**12

CSS = """body{font:14px sans-serif;margin:1rem auto;max-width:96rem;padding:0 1rem}
fieldset{margin:.6rem 0}.g{display:grid;grid-template-columns:repeat(auto-fill,minmax(14rem,1fr));gap:.3rem 1rem}
.g label{display:block}.g input{width:100%;box-sizing:border-box}
.wide{overflow-x:auto}table{border-collapse:collapse;font-size:12px}
td,th{border:1px solid #ccc;padding:.15rem .4rem;text-align:right;white-space:nowrap}th{background:#eee}
.err{color:#b00;font-weight:bold}.warn{color:#850}svg{max-width:100%}"""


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
    ss = tuple(SSBenefit(i - 1, num(v, f"p{i}_ss"), whole(v, f"p{i}_ss_age", 62, 70), cola=inflation)
               for i in (1, 2)[:n] if num(v, f"p{i}_ss") > 0)
    incomes = ()
    if num(v, "pension") > 0:
        incomes = (IncomeStream("pension", num(v, "pension"), pct(v, "pension_change"), whole(v, "pension_age", 0, 120)),)
    conv = None
    if num(v, "conv_amount") > 0:
        conv = Conversions("P1 IRA", "P1 Roth", schedule=Schedule(
            num(v, "conv_amount"), pct(v, "conv_change"), whole(v, "conv_from", 0, 120), opt_whole(v, "conv_to", 0, 120)))
    state = pct(v, "state_rate", 0, 20)
    return Scenario(
        start_year=whole(v, "start_year", 2026, 2100), years=whole(v, "years", 1, 40), people=people, accounts=tuple(accounts),
        taxable_balance=num(v, "taxable_balance"), taxable_return=pct(v, "taxable_return"),
        qualified_share=pct(v, "qualified_share", 0, 100), living_expenses=num(v, "living_expenses"), inflation=inflation,
        auto_withdrawals=c["auto"], taxable_minimum=num(v, "taxable_minimum"), round_to=num(v, "round_to", Decimal("0.01"), 10_000),
        federal_index=inflation,  # ponytail: brackets index with inflation after the last data year; no separate input
        parity=c["parity"], ss=ss, incomes=incomes, conversions=conv,
        states=(StateRules("State", flat_rate=state, flat_base="agi"),) if state else (),
        medicare=MedicareConfig() if c["medicare"] else None,  # the app models Medicare by default; the engine leaves it opt-in (SPEC 6)
    )


def compute(v, c):
    """Form values -> (Scenario, Projection). ValueError carries a message fit for the form."""
    try:
        s = build(v, c)
        return s, project(s)
    except FileNotFoundError:
        raise ValueError(f"no reference data for year {v['start_year']}") from None
    except (InvalidOperation, ArithmeticError, KeyError):
        raise ValueError("the engine rejected these numbers (out of range?)") from None
    except ValueError as e:
        if str(e).split(":")[0] in LABEL.values():
            raise
        raise ValueError("the engine rejected these inputs (claiming age before current age, birth after start year, "
                         "conversion ages, ...)") from None


def fmt(x):
    return f"{x:,.0f}"


def chart(rows):
    w, h, l, b, t = 760, 300, 70, 30, 10
    series = {"Total": [sum(r.end.values()) for r in rows], **{("Taxable" if k == "taxable" else k): [r.end[k] for r in rows] for k in rows[0].end}}
    lo, hi = min(0, min(min(s) for s in series.values())), max(1, max(max(s) for s in series.values()))
    x = lambda i: l + (w - l - 10) * i / max(len(rows) - 1, 1)
    y = lambda val: t + (h - t - b) * (hi - val) / (hi - lo)
    colors = ["#000", "#c60", "#06c", "#0a0", "#a0a", "#0aa", "#888"]
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h + 20}" font-size="11" font-family="sans-serif">']
    for val in (lo, (lo + hi) / 2, hi):
        out.append(f'<line x1="{l}" x2="{w - 10}" y1="{y(val):.1f}" y2="{y(val):.1f}" stroke="#ddd"/>'
                   f'<text x="{l - 4}" y="{y(val) + 4:.1f}" text-anchor="end">{val / 1_000_000:.2f}M</text>')
    for i in (0, len(rows) - 1):
        out.append(f'<text x="{x(i):.1f}" y="{h - b + 14}" text-anchor="middle">{rows[i].year}</text>')
    for j, (name, vals) in enumerate(series.items()):
        pts = " ".join(f"{x(i):.1f},{y(val):.1f}" for i, val in enumerate(vals))
        out.append(f'<polyline fill="none" stroke="{colors[j % 7]}" stroke-width="{2.5 if j == 0 else 1.5}" points="{pts}"/>'
                   f'<text x="{l + 110 * j}" y="{h + 12}" fill="{colors[j % 7]}">&#9632; {escape(name)}</text>')
    return "".join(out) + "</svg>"


def table(s, p):
    names = list(p.rows[0].end)
    lab = lambda k: "Taxable" if k == "taxable" else escape(k)
    head = ["Year", "Ages"] + [f"{lab(k)} start" for k in names] + [f"{lab(k)} end" for k in names] + [
        "RMD", "Conversion", "Social Security", "AGI", "Federal tax", "State tax", "IRMAA", "Expenses (with IRMAA)", "Auto withdrawal"]
    body = []
    for r in p.rows:
        hy = r.household
        ages = " / ".join(str(r.year - q.birth_year) if a else "&dagger;" for q, a in zip(s.people, hy.alive))
        cells = [str(r.year), ages] + [fmt(r.start[k]) for k in names] + [fmt(r.end[k]) for k in names] + [
            fmt(x) for x in (r.rmd, r.conversion, sum(hy.ss, Decimal(0)), r.tax.agi, r.tax.total - r.tax.state.tax, r.tax.state.tax,
                             r.medicare.irmaa if r.medicare else 0, r.living_expenses + r.temporary_expenses, r.automatic)]
        body.append("<tr>" + "".join(f"<td>{x}</td>" for x in cells) + "</tr>")
    return ('<div class="wide"><table><tr>' + "".join(f"<th>{x}</th>" for x in head) + "</tr>" + "".join(body) + "</table></div>")


def compare_slot(s, p):
    # COMPARE-WITH-BASELINE: milestone 4 (scenario compare) plugs in here. Return an HTML section built from `s`
    # (the Scenario) and `p` (its Projection); nothing here depends on it yet.
    return "<!-- compare with baseline: not built yet -->"


def page(v, c, error=None, result=None):
    e = escape
    form = "".join(
        f'<fieldset><legend>{e(g)}</legend><div class="g">' + "".join(
            f'<label>{e(lab)}<input type="text" name="{k}" value="{e(v[k])}"></label>' for k, lab, _ in fs) + "</div></fieldset>"
        for g, fs in GROUPS)
    form += "".join(f'<label><input type="checkbox" name="{k}"{" checked" if c[k] else ""}> {e(lab)}</label>' for k, (lab, _) in CHECKS.items())
    out = f'<p class="err">{e(error)}</p>' if error else ""
    if result:
        s, p = result
        out += (f"<h2>Projection: {len(p.rows)} years</h2>" + chart(p.rows) + "<h2>Year by year</h2>" + table(s, p)
                + "<h2>Warnings</h2>" + ("<ul>" + "".join(f'<li class="warn">{e(w)}</li>' for w in p.warnings) + "</ul>" if p.warnings else "<p>none</p>")
                + compare_slot(s, p))
    return (f"<!doctype html><meta charset=utf-8><title>RPMng demo</title><style>{CSS}</style>"
            f"<h1>RPMng demo</h1><form method=post>{form}<p><button>Run</button></p></form>{out}").encode()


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
        try:
            result = compute(v, c)
        except ValueError as exc:
            return self.send(400, page(v, c, str(exc)))
        except Exception:  # never leak a traceback to the browser
            return self.send(500, page(v, c, "internal error"))
        self.send(200, page(v, c, result=result))

    def log_message(self, *args):
        pass


def serve(port=8000):
    return HTTPServer(("127.0.0.1", port), Handler)


if __name__ == "__main__":
    srv = serve(int(sys.argv[1]) if len(sys.argv) > 1 else 8000)
    print(f"http://127.0.0.1:{srv.server_port}/")
    srv.serve_forever()
