"""ACA premium tax credit estimate (SPEC 6.2). Synthetic values; 2026 guideline 15,650 (one) / 21,150 (two), table in flywheel/data/2026.toml."""

import dataclasses
from decimal import Decimal as D

import pytest

from flywheel.engine import AcaConfig, Account, IncomeStream, MedicareConfig, Person, Scenario, Withdrawal, compare, project
from flywheel.engine.medicare import aca_credit, applicable_percentage

CENTS = D("0.01")
G1 = 15650  # 2026 guideline, one person
BASE = Scenario(
    start_year=2026,
    years=3,
    people=(Person(1966),),  # 60 in 2026
    accounts=(Account("ira", "ira", D(500000), D(0), withdrawals=(Withdrawal(D(23475), D(0), 60),)),),  # 23,475 = 150% of G1
    taxable_balance=D(0),
    taxable_return=D(0),
    qualified_share=D(0),
    round_to=CENTS,
    aca=AcaConfig((D(9000),)),  # no Medicare inputs: the estimate stands alone
)


def with_aca(s=BASE, **kw):
    return dataclasses.replace(s, aca=AcaConfig(**{"benchmark": (D(9000),), **kw}))


def test_applicable_percentage_tiers_and_cliff():
    f = lambda y, p: applicable_percentage(y, D(p))
    assert f(2026, 99.99) is None and f(2026, 100) == D("0.021") and f(2026, "132.99") == D("0.021")  # flat under 133%
    assert f(2026, 133) == D("0.0314") and f(2026, 150) == D("0.0419")
    assert f(2026, "141.5") == D("0.03665")  # straight line, halfway from 3.14% to 4.19%
    assert f(2026, 300) == D("0.0996") and f(2026, 400) == D("0.0996")  # 400% still eligible
    assert f(2026, "400.01") is None  # the cliff
    assert f(2027, 150) == D("0.043") and f(2027, 400) == D("0.1022")
    assert f(2031, 150) == f(2027, 150) and f(2031, "400.01") is None  # held after the last data year


def test_credit_formula():
    c = lambda magi, bench=9000, size=1, year=2026: aca_credit(year, size, D(magi), D(bench), D(0), CENTS)
    y = c(23475)  # 150% of 15,650: 4.19% x 23,475 = 983.6025 -> 983.60
    assert (y.benchmark, y.credit, y.premium) == (9000, D("8016.40"), D("983.60"))
    y = c(4 * G1)  # exactly 400%: 9.96% x 62,600 = 6,234.96
    assert (y.credit, y.premium) == (D("2765.04"), D("6234.96"))
    assert c(62600.01).credit == 0 and c(62600.01).premium == 9000  # over the cliff: nothing, however high the premium
    assert c(4 * G1, bench=5000).credit == 0 and c(4 * G1, bench=5000).premium == 5000  # never below 0
    assert c(15000).credit == 0 and c(G1).credit > 0  # under 100% no credit; at 100%: 2.10% x 15,650 = 328.65
    assert c(G1).premium == D("328.65")
    assert c(21150, size=2).premium == D("444.15") and c(21150).premium > c(21150, size=2).premium  # size 2: 100%; size 1: 135%
    assert c(23475, bench=0).credit == 0 and c(23475, bench=0).premium == 0
    # Form 8962: 30,000 / 15,650 = 191.69% -> 191%; 4.19% + 2.41% x 41/50 = 6.1662% -> 6.17%; 6.17% x 30,000 = 1,851
    assert c(30000).premium == D("1851.00")  # the exact ratio would give 1,859.88
    assert c(15651).premium == D("328.67")  # 100.006% -> 100%: 2.10% x 15,651 = 328.671 -> 328.67, still eligible


def test_projection_reports_credit_and_benchmark_path():
    p = project(with_aca(growth=D("0.05"), entered=((2028, 0, D(12000)),)))
    y1, y2, y3 = (r.aca for r in p.rows)
    assert (y1.benchmark, y1.credit, y1.premium) == (9000, D("8016.40"), D("983.60"))
    assert y2.benchmark == D("9450.00") and y3.benchmark == D("12000")  # grows 5%; an entered amount replaces the year
    p4 = project(dataclasses.replace(with_aca(growth=D("0.05"), entered=((2028, 0, D(12000)),)), years=4)).rows[3].aca
    assert p4.benchmark == D("12600.00")  # later years grow from the entered figure
    assert all(r.aca.credit + r.aca.premium == r.aca.benchmark for r in p.rows)


def test_default_reports_only_and_option_pays_it_from_taxable():
    base = project(dataclasses.replace(BASE, aca=None))  # no ACA inputs
    off, on = project(BASE), project(with_aca(in_expenses=True))
    assert base.rows[0].aca is None
    assert [r.end for r in off.rows] == [r.end for r in base.rows] and off.rows[0].aca.premium == D("983.60")
    assert on.rows[0].end["taxable"] == base.rows[0].end["taxable"] - D("983.60")
    assert on.rows[0].tax == base.rows[0].tax and on.rows[0].living_expenses == base.rows[0].living_expenses  # not in living expenses


def test_people_aged_65_and_dead_are_not_covered():
    ira = Account("ira", "ira", D(500000), D(0), withdrawals=(Withdrawal(D(40000), D(0), 62),))
    s = dataclasses.replace(
        BASE, people=(Person(1964), Person(1961)), years=4, accounts=(ira,), aca=AcaConfig((D(9000), D(7000)))
    )  # ages 62..65, and 65..68
    assert [r.aca.benchmark for r in project(s).rows] == [9000, 9000, 9000, 0]  # person 1 turns 65 in year 4; person 2 is on Medicare
    s2 = dataclasses.replace(s, people=(Person(1964), Person(1966, death_age=61)), years=3)  # person 2: 60, last year 2027 (age 61)
    assert [r.aca.benchmark for r in project(s2).rows] == [16000, 16000, 9000]


def test_automatic_withdrawals_cover_the_net_premium():
    s = dataclasses.replace(
        BASE,
        accounts=(Account("ira", "ira", D(500000), D(0)),),
        incomes=(IncomeStream("pension", D(20000), start_age=60),),
        living_expenses=D(20000),  # spends the pension, so the shortfall is the tax and the premium
        auto_withdrawals=True,
        aca=AcaConfig((D(9000),), in_expenses=True),
    )
    for r in project(s).rows:
        # the shortfall is tax + net premium, and the premium follows the withdrawal's own income (AGI)
        assert abs(r.automatic - (r.tax.total + r.aca.premium)) <= 1 and abs(r.end["taxable"]) <= 1 and r.aca.credit > 0
    par = project(dataclasses.replace(s, parity=True)).rows[0]  # P13 sizes in one pass: the premium at no automatic withdrawal
    assert par.automatic == D("420.00") and par.aca.premium > par.automatic


def test_summary_sums_the_years_and_validation():
    c = compare(with_aca())
    assert c.plan_summary.aca_credit == sum(r.aca.credit for r in c.plan.rows) > 0
    assert c.plan_summary.aca_premium == sum(r.aca.premium for r in c.plan.rows) and c.diff.aca_credit == 0
    for bad in (
        dict(benchmark=(D(1), D(2), D(3))),
        dict(benchmark=(D(-1),)),
        dict(growth=D(-1)),
        dict(entered=((2027, 0, D(1)), (2027, 0, D(2)))),
        dict(entered=((2027, 1, D(1)),)),
    ):
        with pytest.raises(ValueError):
            AcaConfig(**{"benchmark": (D(1),), **bad})
    with pytest.raises(ValueError):  # one benchmark per person
        with_aca(benchmark=(D(1), D(2)))


def test_files_saved_before_the_aca_block_still_load():
    import json

    from flywheel.engine.serialize import dumps, loads

    doc = json.loads(dumps(dataclasses.replace(BASE, aca=None)))
    doc["scenario"].pop("aca")  # a file from before the field existed
    assert loads(json.dumps(doc))[0].aca is None
    assert loads(dumps(BASE))[0] == BASE


def test_files_with_aca_inside_medicare_are_migrated_and_round_trip():
    import json

    from flywheel.engine.serialize import dumps, loads

    s = dataclasses.replace(with_aca(growth=D("0.03"), entered=((2027, 0, D(9500)),), in_expenses=True), medicare=MedicareConfig())
    doc = json.loads(dumps(s))
    old = json.loads(json.dumps(doc))
    old["scenario"]["medicare"]["aca"] = old["scenario"].pop("aca")  # the milestone 7 layout
    got = loads(json.dumps(old))[0]
    assert got == s and got.medicare == MedicareConfig() and got.aca == s.aca
    assert loads(dumps(got))[0] == s and json.loads(dumps(got)) == doc  # saved back in the new place
    old["scenario"]["medicare"]["aca"] = None  # an explicit null in the old place changes nothing
    assert loads(json.dumps(old))[0].aca is None
    old["scenario"]["aca"], old["scenario"]["medicare"]["aca"] = doc["scenario"]["aca"], doc["scenario"]["aca"]
    with pytest.raises(ValueError, match="twice"):
        loads(json.dumps(old))


def test_the_estimate_needs_no_medicare_model_and_matches_it_when_on():
    off = project(BASE)
    assert BASE.medicare is None and off.rows[0].aca.credit == D("8016.40") and off.rows[0].aca.magi == D(23475)
    on = project(dataclasses.replace(BASE, medicare=MedicareConfig()))
    assert [r.aca for r in on.rows] == [r.aca for r in off.rows] and on.rows[0].medicare is not None
    assert all(r.medicare is None for r in off.rows)


def test_excluded_foreign_income_still_counts_when_the_medicare_inputs_give_it():
    s = dataclasses.replace(BASE, medicare=MedicareConfig(excluded_foreign_income=((2026, D(10000)),)))
    a, b = project(s).rows[0].aca, project(BASE).rows[0].aca
    assert a.magi == b.magi + 10000 and a.credit < b.credit


def test_eligible_years_shown_when_a_conversion_removes_them():
    from flywheel.app import views
    from flywheel.engine.conversions import Conversions

    s = dataclasses.replace(
        BASE,
        medicare=MedicareConfig(),
        accounts=(*BASE.accounts, Account("conv", "roth", D(0), D(0))),
        conversions=Conversions("ira", "conv", entered=((2027, D(50000)),)),  # 23,475 + 50,000 is over 400% of 15,650 in year 2
    )
    c = compare(s)
    dol = views.Dollars(True, s.inflation)
    plan = views.figs(s, c.plan.rows, dol)
    assert [f["aca_eligible_0"] for f in plan] == ["Yes", "", "Yes"]
    assert [h for k, h, _ in views.column_sets(s)["health"][1] if k.startswith("aca_eligible")] == ["ACA eligible"]
    assert views.year_table(s, plan, views.figs(s, c.baseline.rows, dol), "health").rows[1][-1] == ""
    assert views.csv_text(s, plan, views.figs(s, c.baseline.rows, dol), dol).splitlines()[1].count("Yes") == 1
    assert [r for r in views.summary_rows(c, s) if "ACA-eligible" in r[0]] == [("ACA-eligible years (RPM flag)", "2", "3", "−1", False)]
    # the flags do not depend on the Medicare model or the credit estimate
    bare = dataclasses.replace(s, medicare=None, aca=None)
    cb = compare(bare)
    assert [f["aca_eligible_0"] for f in views.figs(bare, cb.plan.rows, dol)] == ["Yes", "", "Yes"]
    assert [h for _, h, _ in views.column_sets(bare)["health"][1]] == ["Year", "Ages", "ACA eligible"]
    assert [r for r in views.summary_rows(cb, bare) if "ACA-eligible" in r[0]] == [("ACA-eligible years (RPM flag)", "2", "3", "−1", False)]
    old = dataclasses.replace(bare, people=(Person(1950),))  # 76: nobody can be flagged, so nothing is shown
    assert "health" not in views.column_sets(old)
    assert not any("ACA-eligible" in r[0] for r in views.summary_rows(compare(old), old))
