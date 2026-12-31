"""docs/examples/golden-m4.md: plan (conversions) against the derived baseline, every summary metric."""

from decimal import Decimal as D

from flywheel.engine import Account, MedicareConfig, Person, Scenario, StateRules
from flywheel.engine.compare import Settings, compare, derive_baseline, summarize
from flywheel.engine.conversions import Conversions

S = Scenario(
    start_year=2026,
    years=3,
    round_to=D(1),
    people=(Person(1953),),
    accounts=(Account("ira", "ira", D(900000), D("0.05")), Account("conv", "roth", D(0), D("0.05"))),
    taxable_balance=D(400000),
    taxable_return=D("0.03"),
    qualified_share=D(0),
    living_expenses=D(60000),
    inflation=D("0.02"),
    federal_index=D(0),  # frozen with RPM brackets
    medicare=MedicareConfig(),
    conversions=Conversions("ira", "conv", entered=((2026, D(200000)), (2027, D(50000)), (2028, D(30000)))),
    states=(StateRules("Statia", flat_rate=D("0.05"), flat_base="agi"),),
)
SETTINGS = Settings(D("0.03"), D("0.20"), D("14.8"))

# year: (rmd, conversion, agi, deduction, taxable income, ordinary tax, niit, state, irmaa, end taxable, end ira, end conv)
PLAN = {
    2026: (33962, 200000, 245571, 18150, 227421, 49231, 441, 12279, 0, 323620, 705189, 205000),
    2027: (27654, 50000, 86859, 23988, 62871, 8373, 0, 4343, 0, 286563, 660853, 266500),
    2028: (26864, 30000, 64843, 24700, 40143, 4561, 0, 3242, 5628, 245551, 635610, 310575),
}
BASE = {
    2026: (33962, 0, 45571, 24150, 21421, 2323, 0, 2279, 0, 380969, 910189, 0),
    2027: (35694, 0, 46740, 24700, 22040, 2389, 0, 2337, 0, 361783, 919112, 0),
    2028: (37362, 0, 47840, 24700, 23140, 2521, 0, 2392, 0, 342286, 926772, 0),
}


def rows(proj):
    return {
        r.year: tuple(
            D(x)
            for x in (
                r.rmd,
                r.conversion,
                r.tax.agi,
                r.tax.deduction,
                r.tax.taxable_income,
                r.tax.ordinary_tax,
                r.tax.niit,
                r.tax.state.tax,
                r.medicare.irmaa,
                r.end["taxable"],
                r.end["ira"],
                r.end["conv"],
            )
        )
        for r in proj.rows
    }


def test_golden_m4():
    c = compare(S, settings=SETTINGS)
    assert c.plan.warnings == c.baseline.warnings == []
    assert rows(c.plan) == {y: tuple(map(D, v)) for y, v in PLAN.items()}
    assert rows(c.baseline) == {y: tuple(map(D, v)) for y, v in BASE.items()}

    p, b, d = c.plan_summary, c.baseline_summary, c.diff
    # (ending, ending PV, federal, state, NIIT, IRMAA, taxes PV, after-tax income, its PV, RMDs, inherited RMDs)
    got = lambda s: (
        s.ending,
        s.ending_pv,
        s.federal_tax,
        s.state_tax,
        s.niit,
        s.irmaa,
        s.taxes_pv,
        s.after_tax_income,
        s.after_tax_income_pv,
        s.rmds,
        s.inherited_rmds,
    )
    assert got(p) == tuple(map(D, (1191736, 1027704, 62606, 19864, 441, 5628, 77217, 80988, 71089, 88480, 0)))
    assert got(b) == tuple(map(D, (1269058, 1094383, 7233, 7008, 0, 0, 12899, 152682, 138467, 107018, 0)))
    assert got(d) == tuple(map(D, (-77322, -66679, 55373, 12856, 441, 5628, 64318, -71694, -67378, -18538, 0)))
    assert (p.taxes, b.taxes, d.taxes) == (82470, 14241, 68229)

    assert [(y.year, y.figures.end) for y in c.years] == [(2026, -57349), (2027, -66979), (2028, -77322)]
    assert (c.years_above, c.years_below) == (0, 3)
    assert [y.end["conv"] for y in c.years] == [205000, 266500, 310575]


def test_golden_m4_heirs_one_year_estimate_under_parity():
    """SPEC 9.3 under parity keeps RPM's one-year estimate (the worked section of docs/examples/golden-m4.md)."""
    c = compare(S, settings=SETTINGS)
    (ps, h), (bs, hb) = summarize(S, c.plan, SETTINGS, parity=True), summarize(derive_baseline(S), c.baseline, SETTINGS, parity=True)
    assert (ps.heirs_tax, bs.heirs_tax, ps.heirs_tax - bs.heirs_tax) == (10062, 14578, -4516)
    assert bs.heirs_tax - ps.heirs_tax == 4516
    assert (h.taxable_earnings, h.taxable_tax, h.ira_balance, h.ira_rmd, h.ira_tax) == (7367, 1473, 635610, 42947, 8589)
    assert (hb.taxable_earnings, hb.taxable_tax, hb.ira_balance, hb.ira_rmd, hb.ira_tax) == (10269, 2054, 926772, 62620, 12524)


def test_golden_m4_parity_p3_present_value():
    """The P3 convention on the same projection (the switch itself would also turn on P1, P13 and P16a, so call summarize)."""
    c = compare(S, settings=SETTINGS)
    ps, _ = summarize(S, c.plan, SETTINGS, parity=True)
    bs, _ = summarize(derive_baseline(S), c.baseline, SETTINGS, parity=True)
    assert (ps.ending_pv, ps.taxes_pv, ps.after_tax_income_pv) == (1122999, 79274, 74905)
    assert (bs.taxes_pv, bs.after_tax_income_pv) == (13419, 143975)
