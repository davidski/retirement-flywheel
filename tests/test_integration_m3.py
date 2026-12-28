"""Milestone 3 slice interactions: one test per place two slices meet (synthetic households only)."""
import dataclasses
from decimal import Decimal as D

from engine import StateRules, project

from test_golden_household import EXPECTED as HH, S as COUPLE


def test_state_taxes_couple_ss_and_pensions():
    """State x household (SPEC 8.2): taxable SS and each pension stream get their inclusion fraction;
    deduction and exemption count 2 while married, 1 after. Federal tax is the household golden's."""
    st = StateRules("Statia", flat_rate=D("0.05"), standard_deduction=D(1000), exemption=D(500),
                    include=(("ss", D(0)), ("pension1", D("0.5"))))
    p = project(dataclasses.replace(COUPLE, states=(st,)))
    for r in p.rows:
        h, t = r.household, r.tax
        count = 2 if h.mfj else 1
        assert h.by_stream["pension1"] == h.pension and h.by_stream["other1"] == h.other
        assert t.state.agi == t.agi - h.ss_taxable - h.pension / 2, r.year
        assert (t.state.deduction, t.state.exemption) == (1000 * count, 500 * count), r.year
        assert t.state.tax == (D("0.05") * (t.state.agi - 1500 * count)).quantize(D("0.01")), r.year
        assert t.total - t.state.tax == D(HH[r.year][12]), r.year  # federal unchanged
