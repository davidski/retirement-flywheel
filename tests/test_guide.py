"""docs/GETTING-STARTED.md quotes the shipped example's results. If this fails, update the guide's figures."""

from flywheel.app import form
from flywheel.engine.compare import compare
from flywheel.engine.sweep import sweep


def test_guide_claims_about_the_example():
    b = form.build(form.EXAMPLE)
    s, st = b.scenario, b.settings
    df = form.data_for(s)
    c = compare(s, settings=st, data_for=df)
    assert 120_000 <= c.diff.ending_pv <= 140_000  # "about $130,000 higher"
    assert c.years_above == 10 and len(c.years) == 30  # "10 of 30"
    assert c.break_even == c.years[0].year  # "ahead from the first year" once the heirs' tax is taken off
    best = max(sweep(s, st, data_for=df).rows, key=lambda r: r.diff.net)
    assert best.target == ("bracket", form.D("0.22"))  # "filling the 22% bracket"
    assert 215_000 <= best.diff.net <= 235_000  # "about $225,000"
