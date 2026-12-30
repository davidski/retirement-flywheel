"""Golden regression against RPM v27: four synthetic households (golden_m6_cases.py) run with parity=True, year by year.

Expected values are RPM's results for the same inputs, stored per field and year in golden_m6.json ("A/plan" is the
plan, "A/base" the baseline with no conversions and default SS; case C has no baseline). A field passes when the engine
is within 100 (Round_To) in every year outside its KNOWN ranges. KNOWN lists every divergence from RPM explicitly, by
case, field and year range, with its id; those years are skipped (see test_known_divergence), never tolerated silently.
Ids: R10 (RPM keeps a survivor's larger Social Security benefit on the deceased's row) moves no total. Cases A and T
(A with t-r rebalancing) differ from RPM through V48, V53 and V54, and C through V21: RPM errors that the engine
does not reproduce even with parity on (SPEC 2, 13b). B matches except R10.
A KNOWN range in which the engine matches in every year fails test_known_divergence: delete it.

The engine is fed RPM's own data figures rather than its per-year files: one first-year set indexed from year 1 at the
federal indexing rate, 2026 single brackets with 2027 married brackets, deduction and thresholds, the married standard
deduction at twice the single chain, the IRMAA table of 2027 in plan year 1, and the senior deduction for the first
three plan years with no phase-out (D2).
"""

import copy
import json
from decimal import Decimal as D
from pathlib import Path

import pytest

import flywheel.engine.medicare as med
from flywheel.engine import load_year, project, rnd
from flywheel.engine.compare import derive_baseline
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
        sd = d["federal"]["senior_deduction"]  # D2: RPM grants it in the first three plan years, with a phase-out rate of 0
        sd["phase_out_rate"], sd["first_year"], sd["last_year"] = D(0), start_year, start_year + 2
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
# Years in a range are skipped, so a range can be wider than the years that actually differ; at least one must.
# R10 is an engine-versus-RPM difference of presentation. The rest are RPM errors the engine does not reproduce
# (SPEC 13b); the stored RPM figures stay as they are, and each range runs from the first year a field differs to
# the last. Everything downstream of the first difference moves with it (balances, earnings, taxes), so a field's
# range is the cascade, not one year. Which variance starts each cascade, from toggling the quirk in the old engine:
#   A, T (A with t-r): V48 inherited-IRA year counting: RPM opens inherited IRA 2 with its balance in plan year 1 and
#       takes its first RMD that year (start 2026, RMD 2027), and counts inherited IRA 1's arrival year as year 1;
#     V53 an inherited IRA held from year 1 is counted twice in RPM's rebalancing (IRA 1 earnings 2026);
#     V54 an inherited IRA arriving mid-plan (IRA 1 in 2030) is counted in the rebalancing total (IRA 1 earnings 2030).
#   C: V21 RPM does not deduct IRA 1's contributions (AGI 2026 is 7,000 higher; the larger tax moves the automatic
#     withdrawal and every balance after it).
# B has none of these. P2, P5, P7, P9, P10 and P16b (V47, V49, V50, V51, V52, V32) do not move any case.

RPM_ERRORS = {
    "A/plan": {
        "start taxable": (2028, 2053),
        "start IRA 1": (2027, 2053),
        "start inherited 1": (2032, 2040),
        "start inherited 2": (2026, 2049),
        "start conversion": (2051, 2053),
        "start total": (2026, 2053),
        "earnings taxable": (2032, 2053),
        "earnings IRA 1": (2026, 2039),
        "earnings inherited 1": (2032, 2039),
        "earnings inherited 2": (2026, 2047),
        "earnings conversion": (2050, 2053),
        "RMD, owners": (2038, 2053),
        "RMD, inherited": (2027, 2049),
        "tax-exempt earnings": (2037, 2053),
        "undistributed earnings": (2035, 2053),
        "qualified dividends/LTCG": (2035, 2053),
        "AGI": (2027, 2053),
        "ordinary taxable income": (2027, 2053),
        "ordinary tax": (2029, 2049),
        "LTCG tax": (2037, 2039),
        "federal tax": (2029, 2049),
        "state AGI": (2027, 2053),
        "state taxable income": (2027, 2053),
        "state tax": (2031, 2048),
        "end taxable": (2027, 2053),
        "end IRA 1": (2026, 2053),
        "end inherited 1": (2031, 2039),
        "end inherited 2": (2026, 2048),
        "end conversion": (2050, 2053),
        "end total": (2026, 2053),
    },
    "A/base": {
        "start taxable": (2028, 2053),
        "start IRA 1": (2027, 2053),
        "start inherited 1": (2032, 2040),
        "start inherited 2": (2026, 2049),
        "start Roth 1": (2040, 2053),
        "start total": (2026, 2053),
        "earnings taxable": (2031, 2053),
        "earnings IRA 1": (2026, 2053),
        "earnings inherited 1": (2032, 2039),
        "earnings inherited 2": (2026, 2047),
        "earnings Roth 1": (2039, 2046),
        "RMD, owners": (2037, 2053),
        "RMD, inherited": (2027, 2049),
        "tax-exempt earnings": (2036, 2053),
        "undistributed earnings": (2037, 2053),
        "qualified dividends/LTCG": (2036, 2053),
        "AGI": (2027, 2053),
        "ordinary taxable income": (2027, 2053),
        "ordinary tax": (2030, 2049),
        "LTCG tax": (2034, 2036),
        "federal tax": (2030, 2052),
        "state AGI": (2027, 2053),
        "state taxable income": (2027, 2053),
        "state tax": (2034, 2040),
        "end taxable": (2027, 2053),
        "end IRA 1": (2026, 2053),
        "end inherited 1": (2031, 2039),
        "end inherited 2": (2026, 2048),
        "end Roth 1": (2039, 2053),
        "end total": (2026, 2053),
    },
    "C/plan": {
        "start taxable": (2027, 2051),
        "start IRA 1": (2028, 2028),
        "start IRA 2": (2029, 2051),
        "start total": (2027, 2051),
        "earnings taxable": (2048, 2051),
        "earnings IRA 1": (2028, 2028),
        "earnings IRA 2": (2029, 2051),
        "RMD, owners": (2036, 2051),
        "automatic withdrawals": (2027, 2029),
        "AGI": (2026, 2051),
        "ordinary taxable income": (2026, 2051),
        "ordinary tax": (2026, 2049),
        "federal tax": (2026, 2049),
        "state AGI": (2026, 2051),
        "state taxable income": (2026, 2051),
        "state tax": (2026, 2028),
        "MAGI (Medicare)": (2026, 2051),
        "end taxable": (2026, 2051),
        "end IRA 1": (2027, 2027),
        "end IRA 2": (2028, 2051),
        "end total": (2026, 2051),
    },
    "T/plan": {
        "start taxable": (2028, 2053),
        "start IRA 1": (2027, 2053),
        "start inherited 1": (2032, 2040),
        "start inherited 2": (2026, 2049),
        "start conversion": (2039, 2053),
        "start total": (2026, 2053),
        "earnings taxable": (2032, 2053),
        "earnings IRA 1": (2026, 2039),
        "earnings inherited 1": (2032, 2039),
        "earnings inherited 2": (2026, 2047),
        "earnings conversion": (2040, 2053),
        "RMD, owners": (2038, 2053),
        "RMD, inherited": (2027, 2049),
        "tax-exempt earnings": (2039, 2053),
        "undistributed earnings": (2035, 2053),
        "qualified dividends/LTCG": (2035, 2053),
        "AGI": (2027, 2053),
        "ordinary taxable income": (2027, 2053),
        "ordinary tax": (2029, 2049),
        "LTCG tax": (2036, 2040),
        "federal tax": (2029, 2049),
        "state AGI": (2027, 2053),
        "state taxable income": (2027, 2053),
        "state tax": (2031, 2040),
        "end taxable": (2027, 2053),
        "end IRA 1": (2026, 2053),
        "end inherited 1": (2031, 2039),
        "end inherited 2": (2026, 2048),
        "end conversion": (2038, 2053),
        "end total": (2026, 2053),
    },
    "T/base": {
        "start taxable": (2028, 2053),
        "start IRA 1": (2027, 2053),
        "start inherited 1": (2032, 2040),
        "start inherited 2": (2026, 2049),
        "start total": (2026, 2053),
        "earnings taxable": (2031, 2053),
        "earnings IRA 1": (2026, 2053),
        "earnings inherited 1": (2032, 2039),
        "earnings inherited 2": (2026, 2047),
        "RMD, owners": (2037, 2053),
        "RMD, inherited": (2027, 2049),
        "tax-exempt earnings": (2036, 2053),
        "undistributed earnings": (2037, 2053),
        "qualified dividends/LTCG": (2036, 2053),
        "AGI": (2027, 2053),
        "ordinary taxable income": (2027, 2053),
        "ordinary tax": (2030, 2049),
        "LTCG tax": (2034, 2036),
        "federal tax": (2030, 2052),
        "state AGI": (2027, 2053),
        "state taxable income": (2027, 2053),
        "state tax": (2034, 2049),
        "end taxable": (2027, 2053),
        "end IRA 1": (2026, 2053),
        "end inherited 1": (2031, 2039),
        "end inherited 2": (2026, 2048),
        "end total": (2026, 2053),
    },
}
RPM_ERROR_IDS = {"A": "V48, V53, V54", "T": "V48, V53, V54", "C": "V21"}

KNOWN = (
    # B: after person 2 dies RPM leaves the survivor's benefit on person 2's row; SS total and everything taxed are equal
    ("B/plan", "SS, person 1", 2043, 2053, "R10"),
    ("B/plan", "SS, person 2", 2043, 2053, "R10"),
    ("B/base", "SS, person 1", 2043, 2053, "R10"),
    ("B/base", "SS, person 2", 2043, 2053, "R10"),
    *((k, f, a, b, RPM_ERROR_IDS[k[0]]) for k, fields in RPM_ERRORS.items() for f, (a, b) in fields.items()),
)
assert all(f in FIELDS and k in EXPECTED for k, f, *_ in KNOWN)


def skipped(key, field, year):
    return any(k == key and f == field and a <= year <= b for k, f, a, b, _ in KNOWN)


# ---- tests ----------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("key", [k for k in EXPECTED])
def test_no_unexpected_warnings(runs, key):
    assert not unexpected(runs[key].warnings)


def differences(runs, key, field):
    """(year, RPM, engine) for every year the engine is more than TOL from RPM."""
    rows, want = runs[key].rows, EXPECTED[key]
    assert rows[0].year == want["first_year"] and len(rows) == len(want["fields"][field])
    got = [(r.year, rpm, FIELDS[field](r)) for r, rpm in zip(rows, want["fields"][field], strict=True)]
    return [(y, rpm, g) for y, rpm, g in got if abs(rpm - g) > TOL]


@pytest.mark.parametrize("key,field", [(k, f) for k, v in EXPECTED.items() for f in v["fields"]])
def test_golden(runs, key, field):
    bad = [x for x in differences(runs, key, field) if not skipped(key, field, x[0])]
    assert not bad, f"{key} {field}: (year, RPM, engine) {bad}"


@pytest.mark.parametrize("key,field,first,last,rid", KNOWN, ids=[f"{k}-{f}" for k, f, *_ in KNOWN])
def test_known_divergence(runs, key, field, first, last, rid):
    assert any(first <= y <= last for y, *_ in differences(runs, key, field)), (
        f"{key} {field} {first}-{last} ({rid}) no longer diverges: delete it"
    )
    pytest.skip(f"{rid}: {key} {field} {first}-{last} differs from RPM")
