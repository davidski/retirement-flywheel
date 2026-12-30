"""Differential check of RPMng federal tax against PolicyEngine-US (docs/VALIDATION.md).

Not collected by pytest (needs policyengine-us, a large install). Run `just validate-pe [N] [seed]`.
Synthetic, seeded households only. Exits 1 if any line differs by more than TOL.
"""

import random
import sys
from decimal import Decimal as D

from policyengine_us import Simulation

from engine.income import taxable_ss
from engine.tax import federal_tax, rnd, year_data

YEARS = (2026, 2027)  # years with published reference data in data/
TOL = 1.0  # dollars; RPMng rounds each bracket to cents
CENTS = D("0.01")


def households(n: int, seed: int):
    rng = random.Random(seed)
    pick = lambda hi: rng.choice((0, rng.randrange(0, hi, 50)))  # half zero, half spread
    for i in range(n):
        mfj = rng.random() < 0.5
        yield {
            "id": i,
            "year": rng.choice(YEARS),
            "mfj": mfj,
            "ages": tuple(rng.randint(58, 85) for _ in range(2 if mfj else 1)),
            "ira": pick(400_000),
            "interest": pick(30_000),
            "ltcg": pick(250_000),
            "ss": pick(90_000 if mfj else 50_000),
        }


def boundaries():
    """Households $1 either side of each federal edge, from the same data files RPMng uses."""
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
    return [h | {"id": 100_000 + i} for i, h in enumerate(hs)]


def rpmng(h) -> dict:
    d = year_data(h["year"], round_to=CENTS)
    r = lambda x: rnd(x, CENTS)
    ordinary, ltcg = D(h["ira"] + h["interest"]), D(h["ltcg"])
    ss_tax = taxable_ss(D(h["ss"]), ordinary + ltcg, h["mfj"], d, r)
    t = federal_tax(d, h["ages"][0], ordinary + ss_tax, ltcg, D(h["interest"]) + ltcg, CENTS, mfj=h["mfj"], ages=h["ages"])
    return {
        "taxable_ss": ss_tax,
        "agi": t.agi,
        "taxable_income": t.taxable_income,
        "regular_tax": t.ordinary_tax + t.qd_tax,
        "niit": t.niit,
    }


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
        s["tax_units"][u] = {"members": ids}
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
    return [{k: float(c[i]) for k, c in cols.items()} for i in range(len(hs))]


def main(n: int = 300, seed: int = 2026) -> int:
    hs = list(households(n, seed)) + boundaries()
    n = len(hs)
    bad, worst = 0, 0.0
    for year in YEARS:
        group = [h for h in hs if h["year"] == year]
        for h, pe in zip(group, policyengine(group, year)):
            ours = rpmng(h)
            worst = max(worst, *(abs(float(ours[k]) - pe[k]) for k in PE_VARS))
            diffs = {k: (float(ours[k]), pe[k]) for k in PE_VARS if abs(float(ours[k]) - pe[k]) > TOL}
            if diffs:
                bad += 1
                print(f"MISMATCH {h}: " + ", ".join(f"{k} rpmng={a:.2f} pe={b:.2f}" for k, (a, b) in diffs.items()))
    print(
        f"{n - bad}/{n} households match PolicyEngine-US within ${TOL:.0f} (seed {seed}, incl. {len(boundaries())} boundary cases); largest difference ${worst:.2f}"
    )
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(*map(int, sys.argv[1:])))
