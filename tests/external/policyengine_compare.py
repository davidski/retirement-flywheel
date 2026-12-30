"""Differential check of Retirement Flywheel federal tax against PolicyEngine-US (docs/VALIDATION.md).

Not collected by pytest (needs policyengine-us, a large install). Run `just validate-pe [N] [seed]`.
Synthetic, seeded households only. Exits 1 if any line differs by more than TOL.

ACA: households aged 64 or under also compare the premium tax credit, with the web UI's default benchmark
($9,000 a person, app/form.py) entered as PolicyEngine's SLCSP. Retirement Flywheel does not apply Form 8962's rounding (SPEC 6.2);
a credit gap that this rounding explains is counted as that known divergence, not as a mismatch.
"""

import random
import sys
from decimal import Decimal as D

from policyengine_us import Simulation

from engine.income import taxable_ss
from engine.medicare import aca_credit, aca_magi, applicable_percentage, poverty_guideline
from engine.tax import federal_tax, rnd, year_data

YEARS = (2026, 2027)  # years with published reference data in data/
TOL = 1.0  # dollars; Retirement Flywheel rounds each bracket to cents
CENTS = D("0.01")
BENCHMARK = 9000  # web UI default per person (app/form.py)


def households(n: int, seed: int):
    """n general households, then n/2 pre-Medicare ones with incomes in the ACA range."""
    rng = random.Random(seed)
    pick = lambda hi: rng.choice((0, rng.randrange(0, hi, 50)))  # half zero, half spread
    for i in range(n + n // 2):
        mfj, aca = rng.random() < 0.5, i >= n
        scale = 0.3 if aca else 1
        yield {
            "id": i,
            "year": rng.choice(YEARS),
            "mfj": mfj,
            "ages": tuple(rng.randint(50, 64) if aca else rng.randint(58, 85) for _ in range(2 if mfj else 1)),
            "ira": pick(int(400_000 * scale)),
            "interest": pick(int(30_000 * scale)),
            "ltcg": pick(int(250_000 * scale)),
            "ss": pick(int((90_000 if mfj else 50_000) * scale)),
        }


def boundaries():
    """Households $1 either side of each federal edge, from the same data files Retirement Flywheel uses."""
    hs = []
    for year in YEARS:
        f = year_data(year)["federal"]
        ss_t = year_data(year)["household"]["social_security_tax"]
        for st in ("single", "mfj"):
            mfj, sd = st == "mfj", f["standard_deduction"][st]
            ages = (60, 60) if mfj else (60,)
            base = {"year": year, "mfj": mfj, "ages": ages, "ira": 0, "interest": 0, "ltcg": 0, "ss": 0}
            for edge in [lo for lo, _ in f["brackets"][st][1:]]:  # ordinary bracket edges, by taxable income
                hs += [base | {"ira": int(sd + edge + e)} for e in (-1, 0, 1)]
            for k in ("zero_top", "fifteen_top"):  # LTCG stacked on $20k ordinary taxable income
                hs += [base | {"ira": int(sd) + 20000, "ltcg": int(f["qdcg"][st][k]) - 20000 + e} for e in (-1, 0, 1)]
            for e in (-1, 0, 1):
                hs.append(base | {"interest": int(f["niit"][st]) + e})  # NIIT threshold
                hs.append(base | {"ages": tuple(66 for _ in ages), "ira": int(f["senior_deduction"]["phase_out_threshold"][st]) + e})
                for k in ("base", "additional"):  # SS: provisional income at each Pub. 915 threshold, $20k benefits
                    edge = ss_t["base"][st] + (ss_t["additional"][st] if k == "additional" else 0)
                    hs.append(base | {"ss": 20000, "ira": edge - 10000 + e})
        a = year_data(year)["aca"]
        for size in (1, 2):  # ACA MAGI $1 around each applicable-percentage tier start and the 400% cliff
            g = int(poverty_guideline(year, size, D(0)))
            for pct in [100, *a["aca_tier_from"][1:], a["aca_cliff"]]:
                hs += [
                    {"year": year, "mfj": size == 2, "ages": (60,) * size, "ira": g * pct // 100 + e, "interest": 0, "ltcg": 0, "ss": 0}
                    for e in (-1, 0, 1)
                ]
    return [h | {"id": 100_000 + i} for i, h in enumerate(hs)]


def rpmng(h) -> dict:
    d = year_data(h["year"], round_to=CENTS)
    r = lambda x: rnd(x, CENTS)
    ordinary, ltcg = D(h["ira"] + h["interest"]), D(h["ltcg"])
    ss_tax = taxable_ss(D(h["ss"]), ordinary + ltcg, h["mfj"], d, r)
    t = federal_tax(d, h["ages"][0], ordinary + ss_tax, ltcg, D(h["interest"]) + ltcg, CENTS, mfj=h["mfj"], ages=h["ages"])
    out = {
        "taxable_ss": ss_tax,
        "agi": t.agi,
        "taxable_income": t.taxable_income,
        "regular_tax": t.ordinary_tax + t.qd_tax,
        "niit": t.niit,
    }
    if aca_household(h):
        size, magi = len(h["ages"]), aca_magi(t.agi, D(0), D(0), D(h["ss"]) - ss_tax, CENTS)
        out["aca_ptc"] = aca_credit(h["year"], size, magi, D(BENCHMARK * size), D(0), CENTS).credit
        out["aca_ptc_8962"] = form_8962_credit(h["year"], size, magi, D(BENCHMARK * size))
    return out


def aca_household(h) -> bool:
    return max(h["ages"]) <= 64


def form_8962_credit(year, size, magi, benchmark) -> D:
    """The credit with Form 8962's rounding, which Retirement Flywheel leaves out (SPEC 6.2): the income ratio to a whole
    percent (fraction dropped), the applicable figure to 4 decimals. Eligibility still judged on the exact ratio."""
    ratio = magi * 100 / poverty_guideline(year, size, D(0))
    if applicable_percentage(year, ratio) is None:
        return D(0)
    figure = applicable_percentage(year, D(int(ratio))).quantize(D("0.0001"))
    return max(D(0), benchmark - rnd(figure * magi, CENTS))


def situation(hs, year: int) -> dict:
    y = str(year)
    s = {k: {} for k in ("people", "tax_units", "families", "spm_units", "households", "marital_units")}
    for h in hs:
        ids = [f"p{h['id']}_{j}" for j in range(len(h["ages"]))]
        for j, (pid, age) in enumerate(zip(ids, h["ages"])):
            p = {"age": {y: age}, "social_security_retirement": {y: h["ss"] / len(ids)}}
            if j == 0:  # head holds all non-SS income
                p |= {
                    "taxable_ira_distributions": {y: h["ira"]},
                    "taxable_interest_income": {y: h["interest"]},
                    "long_term_capital_gains": {y: h["ltcg"]},
                }
            s["people"][pid] = p
        u = f"u{h['id']}"
        s["tax_units"][u] = {"members": ids, "slcsp": {y: BENCHMARK * len(ids)}}
        s["families"][u] = {"members": ids}
        s["spm_units"][u] = {"members": ids}
        s["marital_units"][u] = {"members": ids}
        s["households"][u] = {"members": ids, "state_name": {y: "TX"}}  # no state income tax
    return s


PE_VARS = {
    "taxable_ss": "taxable_social_security",
    "agi": "adjusted_gross_income",
    "taxable_income": "taxable_income",
    "regular_tax": "income_tax_main_rates",  # + capital_gains_tax below; before AMT and credits
    "niit": "net_investment_income_tax",
}


def policyengine(hs, year: int) -> list[dict]:
    sim = Simulation(situation=situation(hs, year))
    calc = lambda v: sim.calculate(v, year, map_to="tax_unit")  # taxable_social_security is per person
    cols = {k: calc(v) for k, v in PE_VARS.items()}
    cols["regular_tax"] = calc("income_tax_main_rates") + calc("capital_gains_tax")
    cols["aca_ptc"] = calc("aca_ptc")
    return [{k: float(c[i]) for k, c in cols.items()} for i in range(len(hs))]


def main(n: int = 300, seed: int = 2026) -> int:
    hs = list(households(n, seed)) + boundaries()
    n = len(hs)
    bad, worst, n_aca, gaps = 0, 0.0, 0, []
    for year in YEARS:
        group = [h for h in hs if h["year"] == year]
        for h, pe in zip(group, policyengine(group, year)):
            ours = rpmng(h)
            keys = [*PE_VARS, "aca_ptc"] if aca_household(h) else list(PE_VARS)
            diffs = {k: (float(ours[k]), pe[k]) for k in keys if abs(float(ours[k]) - pe[k]) > TOL}
            if "aca_ptc" in keys:
                n_aca += 1
                gap = abs(float(ours["aca_ptc"]) - pe["aca_ptc"])
                if "aca_ptc" in diffs and abs(float(ours["aca_ptc_8962"]) - pe["aca_ptc"]) <= TOL:
                    del diffs["aca_ptc"]  # the known Form 8962 rounding divergence
                    gaps.append(gap)
            worst = max(worst, *(abs(float(ours[k]) - pe[k]) for k in PE_VARS))
            if diffs:
                bad += 1
                print(f"MISMATCH {h}: " + ", ".join(f"{k} flywheel={a:.2f} pe={b:.2f}" for k, (a, b) in diffs.items()))
    print(
        f"{n - bad}/{n} households match PolicyEngine-US within ${TOL:.0f} (seed {seed}, incl. {len(boundaries())} boundary cases); "
        f"largest tax-line difference ${worst:.2f}"
    )
    if gaps:
        print(
            f"ACA: {n_aca} households; {len(gaps)} differ only by Form 8962 rounding (largest ${max(gaps):.2f}, median ${sorted(gaps)[len(gaps) // 2]:.2f})"
        )
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(*map(int, sys.argv[1:])))
