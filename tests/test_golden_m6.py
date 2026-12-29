"""Golden regression against RPM v27: three synthetic households (golden_m6_cases.py) run with parity=True, year by year.

Expected values are RPM's results for the same inputs, stored per field and year in golden_m6.json ("A/plan" is the
plan, "A/base" the baseline with no conversions and default SS; case C has no baseline). A field passes when the engine
is within 100 (Round_To) in every year outside its KNOWN ranges. KNOWN lists every divergence from RPM explicitly, by
case, field and year range, with its id; those years are skipped (see test_known_divergence), never tolerated silently.
Ids: R4 and R5 are fixed; R7 (RPM sizes automatic withdrawals in one pass), R8 (RPM does not deduct IRA contributions)
and R9 (RPM's IRA earnings average leaves out automatic withdrawals) are known differences; R10 (RPM keeps a survivor's
larger Social Security benefit on the deceased's row) moves no total; 'open' is an unexplained gap, case A IRA 1 earnings
in 2030 and everything that follows from it.

The engine is fed RPM's own data figures rather than its per-year files: one first-year set indexed from year 1 at the
federal indexing rate, 2026 single brackets with 2027 married brackets, deduction and thresholds, the married standard
deduction at twice the single chain, and the IRMAA table of 2027 in plan year 1.
"""

import copy
import json
from decimal import Decimal as D
from pathlib import Path

import pytest

import engine.medicare as med
from engine import load_year, project, rnd
from engine.compare import derive_baseline
from tests.golden_m6_cases import cases, unexpected

TOL = D(100)
FIFTY, HUNDRED = D(50), D(100)
EXPECTED = json.loads((Path(__file__).parent / "golden_m6.json").read_text())

# ---- RPM's data figures ---------------------------------------------------------------------------------------------


def rpm_data_for(start_year, index, round_to):
    """year -> data: one first-year set, each later year indexed from the previous rounded one."""
    cache = {}

    def base():
        d = load_year(2027)
        d["federal"]["brackets"]["single"] = copy.deepcopy(load_year(2026)["federal"]["brackets"]["single"])
        d["year"] = start_year
        return d

    def data_for(year):
        if year not in cache:
            d = base()
            f, unit, up = d["federal"], min(round_to, HUNDRED), 1 + index
            add65 = dict(f["additional_65"])
            for n in range(1, year - start_year + 1):
                for k, v in f["standard_deduction"].items():
                    f["standard_deduction"][k] = rnd(v * up, FIFTY)
                for k, v in add65.items():
                    f["additional_65"][k] = rnd(v * up**n, FIFTY)
                for status in ("single", "mfj"):
                    f["brackets"][status] = [[rnd(lo * up, unit), rate] for lo, rate in f["brackets"][status]]
                    f["qdcg"][status] = {k: rnd(v * up, unit) for k, v in f["qdcg"][status].items()}
                sc = f["salt_cap"]
                if start_year + n <= sc["growth_through"]:
                    sc["cap"], sc["threshold"] = sc["cap"] * (1 + sc["growth"]), sc["threshold"] * (1 + sc["growth"])
                else:
                    sc["cap"] = sc["floor"]
            single = D(16600)
            for _ in range(year - start_year):
                single = rnd(single * up, FIFTY)
            f["standard_deduction"]["mfj"] = 2 * single
            d["year"] = year
            cache[year] = d
        return copy.deepcopy(cache[year])

    return data_for


@pytest.fixture(scope="module")
def runs():
    """{"A/plan": Projection, ...}, with the IRMAA table shifted one year (RPM's is the 2027 table in plan year 1)."""
    out, orig = {}, med.medicare_table
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(med, "medicare_table", lambda year, infl: orig(year + 1, infl))
        for key, s in cases().items():
            data_for = rpm_data_for(s.start_year, s.federal_index, s.round_to)
            out[f"{key}/plan"] = project(s, data_for)
            if s.conversions:
                out[f"{key}/base"] = project(derive_baseline(s), data_for)
    return out


# ---- compared fields: name -> engine getter(row) --------------------------------------------------------------------


def acct(kind, name):
    return lambda r: getattr(r, kind).get(name, D(0))


def hh(f):
    return lambda r: f(r.household) if r.household else D(0)


FIELDS = {
    **{f"start {label}": acct("start", a) for label, a in [
        ("taxable", "taxable"), ("IRA 1", "ira1"), ("IRA 2", "ira2"), ("inherited 1", "inh1"), ("inherited 2", "inh2"),
        ("Roth 1", "roth1"), ("Roth 2", "roth2"), ("conversion", "conv")]},  # fmt: skip
    "start total": lambda r: sum(r.start.values(), D(0)),
    **{f"earnings {label}": acct("earnings", a) for label, a in [
        ("taxable", "taxable"), ("IRA 1", "ira1"), ("IRA 2", "ira2"), ("inherited 1", "inh1"), ("inherited 2", "inh2"),
        ("Roth 1", "roth1"), ("Roth 2", "roth2"), ("conversion", "conv")]},  # fmt: skip
    "RMD, owners": lambda r: r.rmd - r.inherited_rmd,
    "RMD, inherited": lambda r: r.inherited_rmd,
    "conversion": lambda r: r.conversion,
    "contributions": lambda r: r.contributions,
    "scheduled withdrawals": lambda r: r.scheduled,
    "automatic withdrawals": lambda r: r.automatic,
    "SS, person 1": hh(lambda h: h.ss[0]),
    "SS, person 2": hh(lambda h: h.ss[1] if len(h.ss) > 1 else D(0)),
    "SS, total": hh(lambda h: sum(h.ss, D(0))),
    "taxable SS": hh(lambda h: h.ss_taxable),
    "pension": hh(lambda h: h.pension),
    "other income": hh(lambda h: h.other + h.earned),
    "tax-exempt earnings": lambda r: r.tax_exempt,
    "undistributed earnings": lambda r: r.undistributed,
    "qualified dividends/LTCG": lambda r: r.qualified_dividends,
    "AGI": lambda r: r.tax.agi,
    "deductions": lambda r: r.tax.deduction,
    "ordinary taxable income": lambda r: r.tax.ordinary_taxable,
    "ordinary tax": lambda r: r.tax.ordinary_tax,
    "LTCG tax": lambda r: r.tax.qd_tax,
    "NIIT": lambda r: r.tax.niit,
    "federal tax": lambda r: r.tax.total - r.tax.state.tax,
    "state AGI": lambda r: r.tax.state.agi,
    "state taxable income": lambda r: r.tax.state.taxable_income,
    "state tax": lambda r: r.tax.state.tax,
    "MAGI (Medicare)": lambda r: r.medicare.magi if r.medicare else D(0),
    "IRMAA": lambda r: r.medicare.irmaa if r.medicare else D(0),
    "living expenses (total)": lambda r: r.living_expenses + r.temporary_expenses,
    **{f"end {label}": acct("end", a) for label, a in [
        ("taxable", "taxable"), ("IRA 1", "ira1"), ("IRA 2", "ira2"), ("inherited 1", "inh1"), ("inherited 2", "inh2"),
        ("Roth 1", "roth1"), ("Roth 2", "roth2"), ("conversion", "conv")]},  # fmt: skip
    "end total": lambda r: sum(r.end.values(), D(0)),
}  # fmt: skip

# ---- known divergences: (case/projection, field, first year, last year, id) -----------------------------------------
# Years in a range are skipped, so a range can be wider than the years that actually differ.

C_IDS = "R7/R8/R9"  # case C: R8 from 2026, then R9 and R7 (2027-2029); the later years are the knock-on in balances
KNOWN = (
    # A, plan: IRA 1 earnings are 700 off in 2030 (open); balances, RMDs and taxes follow. 2038-2050 AGI is up to 200 off
    ("A/plan", "earnings IRA 1", 2030, 2030, "open"),
    ("A/plan", "start IRA 1", 2031, 2053, "open"),
    ("A/plan", "end IRA 1", 2030, 2053, "open"),
    ("A/plan", "start taxable", 2039, 2053, "open"),
    ("A/plan", "end taxable", 2038, 2053, "open"),
    ("A/plan", "start total", 2031, 2053, "open"),
    ("A/plan", "end total", 2030, 2053, "open"),
    ("A/plan", "AGI", 2038, 2050, "open"),
    ("A/plan", "ordinary taxable income", 2038, 2050, "open"),
    ("A/plan", "state AGI", 2038, 2050, "open"),
    ("A/plan", "state taxable income", 2038, 2050, "open"),
    # A, baseline: the same gap
    ("A/base", "earnings IRA 1", 2030, 2030, "open"),
    ("A/base", "start IRA 1", 2031, 2053, "open"),
    ("A/base", "end IRA 1", 2030, 2053, "open"),
    ("A/base", "start taxable", 2040, 2053, "open"),
    ("A/base", "end taxable", 2039, 2053, "open"),
    ("A/base", "start total", 2031, 2053, "open"),
    ("A/base", "end total", 2030, 2053, "open"),
    ("A/base", "AGI", 2047, 2053, "open"),
    ("A/base", "ordinary taxable income", 2049, 2053, "open"),
    ("A/base", "state AGI", 2047, 2053, "open"),
    ("A/base", "state taxable income", 2047, 2053, "open"),
    # B: after person 2 dies RPM leaves the survivor's benefit on person 2's row; SS total and everything taxed are equal
    ("B/plan", "SS, person 1", 2043, 2053, "R10"),
    ("B/plan", "SS, person 2", 2043, 2053, "R10"),
    ("B/base", "SS, person 1", 2043, 2053, "R10"),
    ("B/base", "SS, person 2", 2043, 2053, "R10"),
    # C, plan
    ("C/plan", "start taxable", 2027, 2050, C_IDS),
    ("C/plan", "start IRA 1", 2028, 2028, C_IDS),
    ("C/plan", "start IRA 2", 2029, 2051, C_IDS),
    ("C/plan", "start total", 2027, 2051, C_IDS),
    ("C/plan", "earnings IRA 1", 2027, 2028, C_IDS),
    ("C/plan", "earnings IRA 2", 2028, 2051, C_IDS),
    ("C/plan", "RMD, owners", 2036, 2051, C_IDS),
    ("C/plan", "automatic withdrawals", 2027, 2029, C_IDS),
    ("C/plan", "AGI", 2026, 2051, C_IDS),
    ("C/plan", "ordinary taxable income", 2026, 2051, C_IDS),
    ("C/plan", "ordinary tax", 2026, 2029, C_IDS),
    ("C/plan", "federal tax", 2026, 2029, C_IDS),
    ("C/plan", "state AGI", 2026, 2051, C_IDS),
    ("C/plan", "state taxable income", 2026, 2051, C_IDS),
    ("C/plan", "state tax", 2026, 2028, C_IDS),
    ("C/plan", "MAGI (Medicare)", 2026, 2051, C_IDS),
    ("C/plan", "end taxable", 2026, 2051, C_IDS),
    ("C/plan", "end IRA 1", 2027, 2027, C_IDS),
    ("C/plan", "end IRA 2", 2028, 2051, C_IDS),
    ("C/plan", "end total", 2026, 2051, C_IDS),
)
assert all(f in FIELDS and k in EXPECTED for k, f, *_ in KNOWN)


def skipped(key, field, year):
    return any(k == key and f == field and a <= year <= b for k, f, a, b, _ in KNOWN)


# ---- tests ----------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("key", [k for k in EXPECTED])
def test_no_unexpected_warnings(runs, key):
    assert not unexpected(runs[key].warnings)


@pytest.mark.parametrize("key,field", [(k, f) for k, v in EXPECTED.items() for f in v["fields"]])
def test_golden(runs, key, field):
    rows, want = runs[key].rows, EXPECTED[key]
    assert rows[0].year == want["first_year"] and len(rows) == len(want["fields"][field])
    bad = [
        (r.year, rpm, got)
        for r, rpm in zip(rows, want["fields"][field], strict=True)
        if not skipped(key, field, r.year) and abs(rpm - (got := FIELDS[field](r))) > TOL
    ]
    assert not bad, f"{key} {field}: (year, RPM, engine) {bad}"


@pytest.mark.parametrize("key,field,first,last,rid", KNOWN, ids=[f"{k}-{f}" for k, f, *_ in KNOWN])
def test_known_divergence(key, field, first, last, rid):
    pytest.skip(f"{rid}: {key} {field} {first}-{last} differs from RPM")
