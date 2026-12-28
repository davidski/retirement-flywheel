"""Throwaway demo: a form around engine.project (one year, IRA at 0% return). Stdlib only, localhost only."""
import sys
from dataclasses import fields, is_dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs

from engine import Account, MedicareConfig, Person, Scenario, project

# Defaults = docs/examples/golden-m1.md
DEFAULTS = {
    "year": "2027", "birth_year": "1952", "ira_balance": "984000",
    "taxable_balance": "1000000", "taxable_return": "0.04", "qualified_share": "0.8",
    "round_to": "0.01",
}
MAX_BODY = 10_000

CSS = """body{font:15px sans-serif;max-width:40rem;margin:2rem auto;padding:0 1rem}
label{display:block;margin:.4rem 0}input[type=text]{width:12rem}
table{border-collapse:collapse;margin:1rem 0}td,th{border:1px solid #ccc;padding:.25rem .6rem;text-align:left}
td+td{text-align:right}.err{color:#b00;font-weight:bold}"""


def page(values, parity, error=None, result=None):
    e = escape
    inputs = "".join(
        f'<label>{k} <input type="text" name="{k}" value="{e(values[k])}"></label>' for k in DEFAULTS
    )
    inputs += f'<label><input type="checkbox" name="parity"{" checked" if parity else ""}> parity (RPM quirk P11: no senior-deduction phase-out)</label>'
    out = f'<p class="err">{e(error)}</p>' if error else ""
    if result is not None:
        rows = "".join(f"<tr><td>{e(k)}</td><td>{e(v)}</td></tr>" for k, v in result)
        echo = "".join(f"<tr><td>{e(k)}</td><td>{e(str(v))}</td></tr>" for k, v in {**values, "parity": parity}.items())
        out += f"<h2>Result</h2><table>{rows}</table><h2>Inputs</h2><table>{echo}</table>"
    return (f"<!doctype html><meta charset=utf-8><title>RPMng demo</title><style>{CSS}</style>"
            f"<h1>RPMng demo</h1><form method=post>{inputs}<button>Run</button></form>{out}").encode()


def money(d):
    return str(Decimal(d).quantize(Decimal("0.01"), ROUND_HALF_UP))


def decimal(s):
    d = Decimal(s.strip())
    if not d.is_finite():
        raise ValueError("not a finite number")
    return d


def flat(obj, prefix=""):
    """Scalar fields of a row, nested dataclasses and dicts flattened to dotted labels."""
    items = obj.items() if isinstance(obj, dict) else ((f.name, getattr(obj, f.name)) for f in fields(obj))
    for k, v in items:
        if v is None:  # optional sections (Medicare, events, SPIA) are absent when unused
            continue
        if isinstance(v, dict) or is_dataclass(v):
            yield from flat(v, f"{prefix}{k}.")
        elif not isinstance(v, (tuple, list)):  # per-person tuples (household) are not scalars
            yield f"{prefix}{k}", v


def compute(values, parity):
    try:
        year = int(values["year"])
        s = Scenario(
            start_year=year, years=1, people=(Person(int(values["birth_year"])),),
            accounts=(Account("ira", "ira", decimal(values["ira_balance"]), Decimal(0)),),
            taxable_balance=decimal(values["taxable_balance"]), taxable_return=decimal(values["taxable_return"]),
            qualified_share=decimal(values["qualified_share"]), round_to=decimal(values["round_to"]), parity=parity,
            medicare=MedicareConfig(),  # the app models Medicare by default; the engine leaves it opt-in (SPEC 6)
        )
        row = project(s).rows[0]
    except FileNotFoundError:
        raise ValueError(f"no reference data for year {values['year']}") from None
    except (InvalidOperation, ArithmeticError):
        raise ValueError("bad number") from None
    return [(k, str(v) if isinstance(v, int) else money(v)) for k, v in flat(row)]


class Handler(BaseHTTPRequestHandler):
    def send(self, status, body):
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.send(200, page(DEFAULTS, False))

    def do_POST(self):
        try:
            n = int(self.headers.get("Content-Length", 0))
        except ValueError:
            n = MAX_BODY + 1
        if n > MAX_BODY:
            return self.send(400, page(DEFAULTS, False, "request too large"))
        form = parse_qs(self.rfile.read(n).decode("utf-8", "replace"))
        values = {k: form.get(k, [DEFAULTS[k]])[0] for k in DEFAULTS}
        parity = "parity" in form
        try:
            result = compute(values, parity)
        except (ValueError, KeyError) as exc:
            return self.send(400, page(values, parity, str(exc)))
        except Exception:  # never leak a traceback to the browser
            return self.send(500, page(values, parity, "internal error"))
        self.send(200, page(values, parity, result=result))

    def log_message(self, *args):
        pass


def serve(port=8000):
    return HTTPServer(("127.0.0.1", port), Handler)


if __name__ == "__main__":
    srv = serve(int(sys.argv[1]) if len(sys.argv) > 1 else 8000)
    print(f"http://127.0.0.1:{srv.server_port}/")
    srv.serve_forever()
