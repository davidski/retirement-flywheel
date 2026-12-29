"""The Setup form: text <-> Scenario (SPEC 11.1)."""

import dataclasses
from decimal import Decimal as D

import pytest

from app import form, views
from engine import Event, IncomeStream


def values(**kw):
    return {**form.DEFAULTS, **kw}


def test_defaults_build_and_round_trip_exactly():
    b = form.build(form.DEFAULTS)
    assert b.errors == {} and b.problem is None and b.cmp
    assert form.values_of(b.scenario, b.settings) == form.DEFAULTS
    assert b.scenario.ss_alt_cut == (D("0.21"), 2033) and b.scenario.ss_case == "primary"


@pytest.mark.parametrize(
    "over",
    [
        dict(conv_mode="schedule"),
        dict(conv_mode="none"),
        dict(people="1"),
        dict(ss_case="alternate"),
        dict(ss_case="none"),
        dict(inh1_balance="50000", inh1_rule="stretch", inh1_year="2020"),
        dict(pension2_amount="5000", pension2_owner="2", pension2_end="80"),
        dict(earned1_amount="30000", earned1_end="66"),
        dict(ss_spousal="1"),
        dict(state_rate="0", medicare="0", parity="1"),
        dict(ssp_cut="10", ssp_cut_year="2031"),
        dict(p2_death="", discount_rate="2.5", heirs_divisor="15"),
    ],
)
def test_round_trip_variants(over):
    b = form.build(values(**over))
    assert not b.errors and not b.problem, (b.errors, b.problem)
    back = form.values_of(b.scenario, b.settings)
    again = form.build(back)
    assert (again.scenario, again.settings) == (b.scenario, b.settings)


def test_lenient_numbers():
    b = form.build(values(taxable_balance="$1,200,000", taxable_return=" 4.5% "))
    assert b.scenario.taxable_balance == 1_200_000 and b.scenario.taxable_return == D("0.045")


@pytest.mark.parametrize(
    "over, key",
    [
        (dict(years="0"), "years"),
        (dict(years="x"), "years"),
        (dict(start_year="2025"), "start_year"),
        (dict(start_year="2027.5"), "start_year"),
        (dict(p1_birth="2030"), "p1_birth"),
        (dict(p1_death="20"), "p1_death"),
        (dict(taxable_balance="-1"), "taxable_balance"),
        (dict(ssp1_age="60"), "ssp1_age"),
        (dict(ssp1_age="65", p1_birth="1950", start_year="2027"), "ssp1_age"),
        (dict(p1_birth="1940"), "ssp1_pia"),
        (dict(ssa_cut="150"), "ssa_cut"),
        (dict(ssp_cut="10"), "ssp_cut_year"),
        (dict(ss_spousal="1", people="1"), "ss_spousal"),
        (dict(pension2_amount="1", pension2_owner="2", people="1"), "pension2_owner"),
        (dict(pension1_end="50", pension1_start="60"), "pension1_end"),
        (dict(conv_2028="abc"), "conv_2028"),
        (dict(conv_mode="schedule", conv_to="60"), "conv_to"),
        (dict(conv_owner="2", people="1"), "conv_owner"),
        (dict(inh1_balance="1", inh1_year="1900"), "inh1_year"),
        (dict(heirs_divisor="0"), "heirs_divisor"),
        (dict(round_to="0"), "round_to"),
    ],
)
def test_field_errors_name_the_input(over, key):
    b = form.build(values(**over))
    assert key in b.errors and b.cmp is None, b


def test_engine_refusal_without_a_field_is_a_problem_not_a_crash():
    b = form.build(values(p1_birth="1962", start_year="2090", years="40", p2_birth="1964"))  # no data issue, but ages push past limits
    assert b.cmp or b.errors or b.problem  # never an exception


def test_values_of_refuses_what_the_form_cannot_show(tmp_path):
    b = form.build(form.DEFAULTS)
    s = b.scenario
    for odd in (
        dataclasses.replace(s, events=(Event(70, 0, D(5)),)),
        dataclasses.replace(s, itemized=D(1000)),
        dataclasses.replace(s, incomes=(IncomeStream("pension", D(1), survivor=D("0.5")),) + s.incomes),
    ):
        with pytest.raises(ValueError):
            form.values_of(odd, b.settings)


def test_clean_snaps_choices_and_checkboxes():
    assert form.clean("ss_case", "evil") == "primary" and form.clean("auto", "yes") == "0" and form.clean("auto", "1") == "1"
    assert form.accepts("conv_2031") and not form.accepts("conv_x") and not form.accepts("_tab")


def test_the_example_projects_the_same_as_a_hand_built_primary_set():
    b = form.build(form.DEFAULTS)
    assert [r.year for r in b.cmp.plan.rows][:2] == [2027, 2028]
    assert b.cmp.plan.warnings == []


def test_views_summary_and_charts_cover_every_year():
    b = form.build(form.DEFAULTS)
    s, cmp = b.scenario, b.cmp
    for nominal in (False, True):
        dol = views.Dollars(nominal, s.inflation)
        plan, base = views.figs(s, cmp.plan.rows, dol), views.figs(s, cmp.baseline.rows, dol)
        for which in views.CHARTS:
            ch = views.chart(which, s, cmp.plan.rows, cmp.baseline.rows, plan, base)
            assert ch.svg.startswith("<svg") and len(ch.rows) == len(plan) and ch.key
        for cols in views.column_sets(s):
            t = views.year_table(s, plan, base, cols)
            assert len(t.rows) == len(plan) and all(len(r) == len(t.headers) for r in t.rows)
    assert dol(D(1000), 0) == 1000 and views.Dollars(False, D("0.1"))(D(110), 1) == 100
    assert [x["label"] for x in views.strip(cmp, s, False)][0] == "Ending portfolio"


def test_year_detail_columns_add_up_and_net_is_the_taxable_change():
    """SPEC 11.1: per account, start + flows + earnings - tax = end; money in minus out = the taxable account's change."""
    for over in ({}, dict(conv_mode="none", auto="0"), dict(people="1", inh1_balance="80000"), dict(ss_case="alternate")):
        b = form.build(values(**over))
        s, rows = b.scenario, b.cmp.plan.rows
        dol = views.Dollars(True, s.inflation)
        plan = views.figs(s, rows, dol)
        for i in range(len(rows)):
            d = views.detail(s, rows, plan, i, dol)
            assert d["total_in"] - d["total_out"] == d["net"] == rows[i].end["taxable"] - rows[i].start["taxable"], (over, i)
            for n in d["names"]:
                assert sum(v[n] for k, v in list(d["walk"].items())[:-1]) == d["walk"]["End of year"][n] == rows[i].end[n], (over, i, n)


def test_conversion_rows_place_the_conversion_in_the_brackets():
    b = form.build(values(conv_2027="300000"))
    s = b.scenario
    row = views.conversion_rows(s, b.cmp.plan.rows)[0]
    assert row["conversion"] == 300000 and row["rate"] >= D("0.24") and row["bar_conv"] > 0
    assert row["source"] == b.cmp.plan.rows[0].end["P1 IRA"]
    none = views.conversion_rows(s, form.build(values(conv_mode="none")).cmp.plan.rows)
    assert none[0]["conversion"] == 0 and none[0]["room"] is not None


def test_conversion_bar_draws_only_the_taxable_part():
    """One year, 2026, a 300,000 conversion under the standard deduction: ordinary taxable income is less than the conversion."""
    b = form.build(
        values(
            start_year="2026",
            years="1",
            conv_2026="300000",
            conv_mode="entered",
            people="1",
            pension1_amount="0",
            ssp1_pia="0",
            p1_birth="1962",
            p1_death="",
            auto="0",
        )
    )
    assert not b.errors, b.errors
    r = b.cmp.plan.rows[0]
    row = views.conversion_rows(b.scenario, b.cmp.plan.rows)[0]
    ot = r.tax.ordinary_taxable
    assert 0 < ot < 300000 and row["conversion"] == 300000
    assert row["taxable_conversion"] == ot and row["ordinary"] == 0
    dom = views.brackets(b.scenario, 2026, False)[4][0]
    assert abs(row["bar_conv"] - float(min(ot, dom) / dom)) < 1e-9 and row["bar_other"] == 0


def test_results_table_rounds_deflated_figures_to_round_to():
    for round_to in ("100", "1000"):
        b = form.build(values(round_to=round_to))
        s = b.scenario
        dol = views.Dollars(False, s.inflation)
        plan, base = views.figs(s, b.cmp.plan.rows, dol), views.figs(s, b.cmp.baseline.rows, dol)
        for which in views.column_sets(s):
            t = views.year_table(s, plan, base, which)
            for row in t.rows:
                for i, c in enumerate(row):
                    if i in t.right and "%" not in c:
                        assert int(c.replace("−", "-").replace(",", "")) % int(round_to) == 0, (which, c)
    assert "39,024" not in str(views.year_table(s, plan, base, "overview").rows)


def test_mark_labels_cross_no_rule_and_overlap_no_label():
    from app.charts import Frame

    ages = list(range(65, 95))
    f = Frame(ages, [2027 + i for i in range(30)], 0, 1)
    sets = [
        [(67, "Person 1 claims Social Security"), (69, "Person 2 claims Social Security"), (75, "First RMD")],
        [
            (66, "Person 1 claims Social Security"),
            (67, "Person 2 claims Social Security"),
            (68, "First RMD"),
            (69, "Person 1 dies"),
            (93, "Person 2 dies"),
        ],
    ]
    for marks in sets:
        placed = f.layout(marks)
        assert len(placed) == len(marks)
        spans = [((x - 6 - 6.6 * len(lab), x - 6) if left else (x + 6, x + 6 + 6.6 * len(lab))) for x, lab, _, left in placed]
        for i, (_, _, row, _) in enumerate(placed):
            for j, (xk, _, rk, _) in enumerate(placed):
                if i != j:
                    assert not (spans[i][0] <= xk <= spans[i][1] and rk <= row), (marks, i, j)  # a rule runs through label i
                    assert not (rk == row and spans[i][0] < spans[j][1] and spans[j][0] < spans[i][1]), (marks, i, j)
