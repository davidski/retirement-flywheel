"""The Setup form: text <-> Scenario (SPEC 11.1)."""

import dataclasses
from decimal import Decimal as D

import pytest

from flywheel.app import form, views
from flywheel.engine import Event, Expense, IncomeStream, Person, Spia, StateRules
from flywheel.engine.compare import Settings, compare
from flywheel.engine.conversions import Conversions, Qcd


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
        dict(heirs_pattern="rmd", heirs_age="43", heirs_discount="1.5"),
        dict(heirs_pattern="even", heirs_age="70", heirs_discount="-1"),
        dict(heirs_discount="0"),
        dict(fill="1"),
        dict(fill="1", conv_mode="none", fill_bracket="12", fill_from="60", fill_to=""),
        dict(fill="1", fill_kind="irmaa", fill_irmaa="2", conv_mode="schedule"),
        dict(fill="1", fill_kind="aca", fill_aca="250", fill_from="55", fill_to="64", conv_mode="none"),
        dict(fill="1", fill_kind="agi", fill_agi="123000", fill_change="2.5"),
        dict(taxable_basis="250000"),
        dict(aca="1"),
        dict(aca="1", people="1", aca_bench1="7200", aca_growth="0", aca_expenses="0"),
        dict(aca="1", aca_bench2="0", aca_growth="-1.5"),
        dict(magi_2="250000", magi_1="180000", part_d="1", base_premiums="1", part_d_premium="35", irmaa_in_expenses="0"),
    ],
)
def test_round_trip_variants(over):
    b = form.build(values(**over))
    assert not b.errors and not b.problem, (b.errors, b.problem)
    back = form.values_of(b.scenario, b.settings)
    again = form.build(back)
    assert (again.scenario, again.settings) == (b.scenario, b.settings)


def test_heirs_settings_defaults_and_values():
    st = form.build(values()).settings
    assert (st.heirs_pattern, st.heirs_discount, st.heirs_age) == ("even", None, 50)  # blank discount = the scenario's inflation
    st = form.build(values(heirs_pattern="rmd", heirs_age="44", heirs_discount="1.5")).settings
    assert (st.heirs_pattern, st.heirs_discount, st.heirs_age) == ("rmd", D("0.015"), 44)
    assert form.values_of(*(lambda b: (b.scenario, b.settings))(form.build(values(heirs_discount=""))))["heirs_discount"] == ""
    assert form.clean("heirs_pattern", "fast") == "even"  # a choice snaps to its options


def test_a_blank_discount_rate_is_zero():
    b = form.build(values(discount_rate=""))
    assert not b.errors and b.settings.discount_rate == 0


def test_heirs_age_is_ignored_unless_the_rmd_pattern_is_chosen():
    b = form.build(values(heirs_pattern="even", heirs_age="abc"))
    assert not b.errors and b.settings.heirs_age == 50
    assert "heirs_age" in form.build(values(heirs_pattern="rmd", heirs_age="abc")).errors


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
        (dict(conv_source="p2_ira", people="1"), "conv_source"),
        (dict(conv_target="p2_roth"), "conv_target"),  # Roth 2 is person 2's: a conversion stays with the owner
        (dict(inh1_balance="1", inh1_year="1900"), "inh1_year"),
        (dict(heirs_divisor="0"), "heirs_divisor"),
        (dict(heirs_pattern="rmd", heirs_age="121"), "heirs_age"),
        (dict(heirs_pattern="rmd", heirs_age="4.5"), "heirs_age"),
        (dict(heirs_discount="x"), "heirs_discount"),
        (dict(heirs_discount="-60"), "heirs_discount"),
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
        dataclasses.replace(
            s,
            steps=tuple((20 + i, D("0.1")) for i in range(form.MAX_ROWS + 1)),
        ),  # more than the rows
        dataclasses.replace(s, temporary_expenses=tuple(Expense(D(1), 2030, 2031) for _ in range(form.MAX_ROWS + 1))),
        dataclasses.replace(s, states=(StateRules("State", brackets=tuple((D(i), D("0.01")) for i in range(form.MAX_ROWS + 1))),)),
        dataclasses.replace(s, expense_adjustments=tuple((2000 + i, D(1)) for i in range(form.MAX_ROWS + 1))),  # more than the rows
        dataclasses.replace(s, states=(StateRules("State", flat_rate=D("0.04"), agi_adjustments=((2027, D(5)),)),)),  # no input for these
        dataclasses.replace(s, events=tuple(Event(60 + i) for i in range(form.MAX_ROWS + 1))),  # more than the rows
        dataclasses.replace(s, qcds=tuple(Qcd("IRA 1", 71, D(1), 1) for _ in range(form.QCD_SLOTS + 1))),
        dataclasses.replace(s, events=(Event(70, 0, label="x" * (form.LABEL_MAX + 1)),)),
        dataclasses.replace(s, spia=Spia(D(1000), "taxable", 70, 70, D(1), cola=D(2))),  # a 200% COLA is past the input's range
        dataclasses.replace(s, conversions=Conversions("IRA 1", "Roth 1", withdrawals=((2099, D(5)),))),  # a year outside the plan
        dataclasses.replace(s, conversions=Conversions("IRA 1", "Roth 1", withdrawals=((2031, D(5)), (2030, D(5))))),  # out of order
        dataclasses.replace(s, incomes=(IncomeStream("pension", D(1), survivor=D("0.5")),) + s.incomes),
    ):
        with pytest.raises(ValueError):
            form.values_of(odd, b.settings)


def test_clean_snaps_choices_and_checkboxes():
    assert form.clean("ss_case", "evil") == "primary" and form.clean("auto", "yes") == "0" and form.clean("auto", "1") == "1"
    assert form.accepts("conv_2031") and not form.accepts("conv_x") and not form.accepts("_tab")


def test_the_example_projects_thirty_years_from_2027_without_warnings():
    b = form.build(form.DEFAULTS)
    assert [r.year for r in b.cmp.plan.rows] == list(range(2027, 2057))
    assert b.cmp.plan.warnings == []


def test_views_summary_and_charts_cover_every_year():
    b = form.build(form.DEFAULTS)
    s, cmp = b.scenario, b.cmp
    for nominal in (False, True):
        dol = views.Dollars(nominal, s.inflation)
        plan, base = views.figs(s, cmp.plan.rows, dol), views.figs(s, cmp.baseline.rows, dol)
        for which in views.CHARTS:
            ch = views.chart(
                which, s, cmp.plan.rows, cmp.baseline.rows, plan, base, value=(views.value_series(cmp, s, dol), cmp.break_even)
            )
            assert ch.svg.startswith("<svg") and len(ch.rows) == len(plan) and ch.key
        for cols in views.column_sets(s):
            t = views.year_table(s, plan, base, cols)
            assert len(t.rows) == len(plan) and all(len(r) == len(t.headers) for r in t.rows)
    assert dol(D(1000), 0) == 1000 and views.Dollars(False, D("0.1"))(D(110), 1) == 100
    assert [x["label"] for x in views.strip(cmp, s, False, Settings())][:2] == ["Value of conversions", "Break-even age"]


def test_year_detail_columns_add_up_and_net_is_the_taxable_change():
    """SPEC 11.1: per account, start + flows + earnings - tax = end; money in minus out = the taxable account's change."""
    features = (
        {**WD, **QCD, **EVENTS, **SPIA},
        dict(qcd1_amount="60000", qcd1_start="71", qcd1_years="9", p1_qcd_offset="3000", ev1_age="66", ev1_out="9000"),  # QCDs past the RMD
        dict(spia="1", spia_funding="ira", spia_purchase_age="66", spia_start_age="66"),
        dict(spia="1", spia_funding="roth", spia_annuitant="2", conv_mode="none"),
    )
    for over in ({}, dict(conv_mode="none", auto="0"), dict(people="1", inh1_balance="80000"), dict(ss_case="alternate"), *features):
        b = form.build(values(**over))
        s, rows = b.scenario, b.cmp.plan.rows
        dol = views.Dollars(True, s.inflation)
        plan = views.figs(s, rows, dol)
        for i in range(len(rows)):
            d = views.detail(s, rows, plan, i, dol)
            assert d["total_in"] - d["total_out"] == d["net"] == rows[i].end["taxable"] - rows[i].start["taxable"], (over, i)
            for n in d["names"]:
                assert sum(v[n] for k, v in list(d["walk"].items())[:-1]) == d["walk"]["End of year"][n] == rows[i].end[n], (over, i, n)


def test_cash_flow_columns_balance_and_every_move_is_named():
    """SPEC 11.1 Cash flow: each column of the balance table adds up, for the whole plan and for one year, in both dollars;
    nothing lands in "Other" (every flow the engine has is named); the arrows are the engine's own figures."""
    features = (
        {**WD, **QCD, **EVENTS, **SPIA},
        dict(spia="1", spia_funding="ira", spia_purchase_age="66", spia_start_age="66"),
        dict(spia="1", spia_funding="roth", spia_annuitant="2", conv_mode="none"),
    )
    for over in ({}, dict(people="1", inh1_balance="80000", inh1_year="2030"), *features):
        b = form.build(values(**over))
        s, rows = b.scenario, b.cmp.plan.rows
        for nominal in (True, False):
            dol = views.Dollars(nominal, s.inflation)
            for year in (None, 2030):
                cf = views.cashflow(s, rows, dol, year)
                arrows = {(a["label"], a["src"], a["dst"]): a["amount"] for a in cf["arrows"]}
                assert all(t["start"] + t["into"] - t["out"] == t["end"] for t in cf["table"]), (over, nominal, year)
                assert "Other" not in {label for label, _, _ in arrows}, (over, nominal, year)
                assert any(label == "Inflation" for label, _, _ in arrows) == (year is None and not nominal), (over, nominal, year)
                assert "<svg" in cf["svg"] and 'role="img"' in cf["svg"]
                if nominal and year is None:
                    assert arrows[("Taxes", "taxable", "out")] == round(sum(r.tax.total for r in rows))
                    assert arrows[("Roth conversions", "ira", "roth")] == round(sum(r.conversion for r in rows)) if s.conversions else True
                    assert cf["table"][-1]["start"] == round(sum(rows[0].start.values()))
                    assert cf["table"][-1]["end"] == round(sum(rows[-1].end.values()))
                    assert arrows.get(("Inherited IRA", "out", "ira"), 0) == (80000 if "inh1_year" in over else 0)
    # today's dollars: the earnings arrows are the engine's earnings deflated year by year, give or take whole dollars
    s, rows = (lambda b: (b.scenario, b.cmp.plan.rows))(form.build(values()))
    dol = views.Dollars(False, s.inflation)
    arrows = {(a["label"], a["dst"]): a["amount"] for a in views.cashflow(s, rows, dol)["arrows"]}
    for c in ("taxable", "ira", "roth"):
        want = sum(
            dol(
                sum(
                    v
                    for n, v in r.earnings.items()
                    if (n == "taxable" and c == "taxable") or (c != "taxable" and any(a.name == n and a.kind == c for a in s.accounts))
                ),
                r.year - s.start_year,
            )
            for r in rows
        )
        assert abs(arrows[("Earnings", c)] - want) <= 3, c


def test_rounding_gap_goes_to_the_move_that_exists_and_nets_only_when_it_must():
    """A column with both Earnings and Losses keeps both when a whole-dollar gap is absorbed; the same gap does not
    flip which of them is shown."""
    both = lambda: {("Earnings", "out", "ira"): 100, ("Losses", "ira", "out"): 30}
    for gap, want in (
        (1, {("Earnings", "out", "ira"): 101, ("Losses", "ira", "out"): 30}),
        (-1, {("Earnings", "out", "ira"): 99, ("Losses", "ira", "out"): 30}),
    ):
        q = both()
        views._absorb(q, "ira", gap)
        assert q == want
    q = {("Losses", "ira", "out"): 30}  # only Losses: a positive gap eases it
    views._absorb(q, "ira", 1)
    assert q == {("Losses", "ira", "out"): 29}
    q = {("Earnings", "out", "ira"): 1, ("Losses", "ira", "out"): 30}  # the gap would take Earnings below zero: net
    views._absorb(q, "ira", -2)
    assert q == {("Losses", "ira", "out"): 31}
    q = {}  # neither: the gap is the move
    views._absorb(q, "ira", -2)
    assert q == {("Losses", "ira", "out"): 2}


def test_conversion_rows_place_the_conversion_in_the_brackets():
    b = form.build(values(conv_2027="300000"))
    s = b.scenario
    row = views.conversion_rows(s, b.cmp.plan.rows)[0]
    assert row["conversion"] == 300000 and row["rate"] >= D("0.24") and row["bar_conv"] > 0
    assert row["source"] == b.cmp.plan.rows[0].end["IRA 1"]
    none = views.conversion_rows(s, form.build(values(conv_mode="none")).cmp.plan.rows)
    # no ordinary taxable income: the whole 2027 MFJ 10% bracket (0 to 25,600) is room
    assert (none[0]["conversion"], none[0]["rate"], none[0]["room"]) == (0, D("0.10"), 25600)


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
    from flywheel.app.charts import Frame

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


CLASS = dict(ret_method="c", cr_stocks="7.25", cr_bonds="3.5", cr_te="2.75", cr_mm="1.25")
GLIDE = dict(
    **CLASS,
    rebal="t-r",
    stock_target="55.5",
    change_age="70",
    stock_target_after="35",
    mx_tx_stocks="50",
    mx_tx_bonds="20",
    mx_tx_te="20",
    mx_p1_ira_stocks="65",
    mx_p1_ira_bonds="25",
    m2_tx_stocks="30",
    m2_tx_bonds="30",
    m2_tx_te="30",
    m2_p1_ira_stocks="40",
    m2_p1_ira_bonds="60",
    undist_share="12.5",
)

g = lambda **kw: {**GLIDE, **kw}
c = lambda **kw: {**CLASS, **kw}


@pytest.mark.parametrize(
    "over",
    [
        dict(te_share="15", undist_share="40"),  # method a: only the 4.4 split
        dict(undist_share="10"),
        CLASS,  # method c, mode o, no glide path
        c(stock_target=""),  # a target is optional in mode o
        GLIDE,
        g(rebal="r-t", people="1", inh1_balance="50000", mx_inh1_stocks="80", mx_inh1_bonds="10", m2_inh1_stocks="10"),
        g(rebal="o", stock_target_after=""),
        c(inh2_balance="40000", mx_inh2_stocks="70", mx_inh2_bonds="20"),  # a lone second inherited IRA keeps its slot
        dict(inh2_balance="40000", inh2_rate="6", inh2_owner="2", undist_share="10"),  # method a
        g(te_share="5"),  # kept under method c, though the engine ignores it
    ],
)
def test_allocation_round_trips_every_field(over):
    b = form.build(values(**over))
    assert not b.errors and not b.problem, (b.errors, b.problem)
    al = b.scenario.allocation
    assert al and al.method == over.get("ret_method", "a")
    v = form.values_of(b.scenario, b.settings)
    again = form.build(v)
    assert again.scenario.allocation == al and (again.scenario, again.settings) == (b.scenario, b.settings)
    for k, x in over.items():  # the inputs that applied come back as typed (numerically)
        assert D(v[k]) == D(x) if x and x not in ("o", "t-r", "r-t", "a", "c") else v[k] == x


def test_allocation_is_built_from_the_inputs():
    al = form.build(values(**GLIDE)).scenario.allocation
    assert (al.mode, al.target, al.change_age, al.target_after) == ("t-r", D("0.555"), 70, D("0.35"))
    assert al.returns.tax_exempt == D("0.0275") and al.undistributed_share == D("0.125")
    assert al.mixes["taxable"].money_market == D("0.1") and al.mixes_after["taxable"].money_market == D("0.1")
    assert al.mixes["IRA 1"].money_market == D("0.1") and set(al.mixes) == {"taxable", "IRA 1", "Roth 1", "IRA 2", "Roth 2"}
    assert form.build(values(**g(change_age=""))).scenario.allocation.mixes_after is None
    assert form.build(values(**g(ret_method="a"))).scenario.allocation.method == "a"  # class inputs are ignored


@pytest.mark.parametrize(
    "over, key",
    [
        (c(mx_tx_stocks="70", mx_tx_bonds="30", mx_tx_te="5"), "mx_tx_stocks"),
        (c(mx_p1_roth_bonds="x"), "mx_p1_roth_bonds"),
        (c(rebal="r-t", stock_target=""), "stock_target"),
        (g(m2_p2_ira_stocks="80", m2_p2_ira_bonds="30"), "m2_p2_ira_stocks"),
        (g(stock_target_after=""), "stock_target_after"),
        (g(change_age="x"), "change_age"),
        (c(cr_bonds="-100"), "cr_bonds"),
        (dict(te_share="101"), "te_share"),
        (dict(undist_share=""), "undist_share"),
    ],
)
def test_allocation_errors_name_the_field(over, key):
    b = form.build(values(**over))
    assert key in b.errors and b.cmp is None and not b.problem, b


def test_class_inputs_are_ignored_and_unchecked_under_one_return_per_account():
    b = form.build(values(mx_tx_stocks="junk", cr_stocks="", change_age="x", rebal="r-t", stock_target=""))
    assert b.cmp and b.scenario.allocation is None
    assert form.build(values(mx_inh2_stocks="junk", **CLASS)).cmp  # an unused inherited row is not checked


def test_remainders_follow_the_typed_mix():
    r = form.remainders(
        values(mx_tx_stocks="50", mx_tx_bonds="20", mx_tx_te="15", mx_p1_ira_stocks="x", mx_p1_roth_stocks="90", mx_p1_roth_bonds="20")
    )
    assert (r["mx_tx"], r["mx_p1_ira"], r["mx_p1_roth"], r["m2_tx"]) == ("15", "–", "–", "10")


def test_values_of_shows_allocation_but_not_a_second_set_without_a_change_age():
    s = form.build(values(**CLASS)).scenario
    odd = dataclasses.replace(s, allocation=dataclasses.replace(s.allocation, target_after=D("0.5")))
    with pytest.raises(ValueError, match="does not show"):
        form.values_of(odd, form.build(form.DEFAULTS).settings)
    assert form.values_of(s, form.build(form.DEFAULTS).settings)["ret_method"] == "c"


def test_a_lone_second_inherited_ira_keeps_its_slot():
    b = form.build(values(**c(inh2_balance="40000", mx_inh2_stocks="70", mx_inh2_bonds="20")))
    assert [a.name for a in b.scenario.accounts if a.inherited] == ["Inherited 2"]
    v = form.values_of(b.scenario, b.settings)
    assert v["inh2_balance"] == "40000" and v["inh1_balance"] == "0" and v["mx_inh2_stocks"] == "70"
    assert b.scenario.allocation.mixes["Inherited 2"].bonds == D("0.2")


def test_prior_magi_sets_first_year_irmaa():
    from flywheel.engine.core import project

    low = project(form.build(values()).scenario).rows[0]
    high = project(form.build(values(magi_2="400000")).scenario).rows[0]
    assert high.medicare.irmaa > low.medicare.irmaa == 0
    assert form.build(values(magi_1="lots")).errors["magi_1"]


def test_fill_fields_build_the_engine_fill():
    f = form.build(
        values(fill="1", fill_kind="agi", fill_agi="123000", fill_change="2.5", fill_from="60", fill_to="70")
    ).scenario.conversions.fills[0]
    assert (f.kind, f.value, f.change, f.start_age, f.end_age) == ("agi", D(123000), D("0.025"), 60, 70)
    f = form.build(values(fill="1", fill_kind="aca", fill_aca="250", fill_to="")).scenario.conversions.fills[0]
    assert (f.kind, f.value, f.end_age) == ("aca", D("2.5"), None)
    c = form.build(values(fill="1", conv_mode="none")).scenario.conversions
    assert c.fills[0].kind == "bracket" and c.fills[0].value == D("0.22") and c.entered == () and c.schedule is None  # fill alone
    c = form.build(values(fill="1", conv_mode="schedule")).scenario.conversions
    assert c.schedule and c.fills  # the schedule is the floor
    c = form.build(values(fill="1")).scenario.conversions
    assert c.entered and c.fills
    assert form.build(values(fill="0", fill_kind="aca")).scenario.conversions.fills == ()


def test_fill_fields_that_do_not_apply_are_not_checked():
    b = form.build(values(fill="1", fill_kind="bracket", fill_agi="abc", fill_aca="x", fill_change="y"))
    assert not b.errors and b.cmp
    assert not form.build(values(fill="0", fill_from="abc", fill_aca="x")).errors  # off: nothing is read
    assert "fill_agi" in form.build(values(fill="1", fill_kind="agi", fill_agi="abc")).errors
    assert "fill_aca" in form.build(values(fill="1", fill_kind="aca", medicare="1", fill_aca="0")).errors


def test_fill_messages_name_the_field():
    assert form.build(values(fill="1", fill_from="70", fill_to="65")).errors == {"fill_to": "Ends before it starts"}
    assert "fill_kind" in form.build(values(fill="1", fill_kind="irmaa", medicare="0")).errors
    assert not form.build(values(fill="1", fill_kind="irmaa", medicare="1")).errors
    for medicare in ("0", "1"):  # the ACA limit needs no Medicare model (SPEC 6.2)
        assert not form.build(values(fill="1", fill_kind="aca", medicare=medicare)).errors
    assert "conv_source" in form.build(values(people="1", conv_source="p2_ira", fill="1", conv_mode="none")).errors
    assert form.clean("fill_kind", "other") == "bracket" and form.clean("fill_bracket", "37") == "22" and form.clean("fill", "yes") == "0"
    assert form.is_conv_key("fill_to") and form.is_conv_key("conv_2030") and form.is_conv_key("conv_amount") and not form.is_conv_key("aca")


def test_a_fill_that_the_engine_runs_changes_the_conversions():
    off = form.build(values()).scenario
    on = form.build(values(fill="1", conv_mode="none", fill_from="65", fill_to="66")).cmp.plan.rows
    assert sum(r.conversion for r in on) > 0 and sum(r.conversion for r in form.build(values(conv_mode="none")).cmp.plan.rows) == 0
    assert off.conversions.fills == ()


def test_aca_fields_build_the_engine_config():
    m = form.build(values(aca="1", aca_bench1="8000", aca_bench2="6000", aca_growth="4.5", aca_expenses="0")).scenario.aca
    assert (m.benchmark, m.growth, m.in_expenses) == ((D(8000), D(6000)), D("0.045"), False)
    assert form.build(values(aca="1", people="1")).scenario.aca.benchmark == (D(9000),)  # person 2's field is unused
    assert form.build(values()).scenario.aca is None
    assert form.build(values(aca="0", aca_bench1="abc")).errors == {}  # off: nothing is read


def test_aca_works_with_the_medicare_model_off_and_needs_numbers():
    b = form.build(values(aca="1", medicare="0"))
    assert not b.errors and b.scenario.medicare is None and b.scenario.aca is not None and b.cmp.plan.rows[0].aca is not None
    assert form.values_of(b.scenario, b.settings)["aca"] == "1"  # and it shows back in the form
    assert form.build(values(aca="1", aca_growth="x")).errors.keys() == {"aca_growth"}
    assert "aca_bench1" in form.build(values(aca="1", aca_bench1="")).errors


# --- excluded foreign income, entered ACA benchmarks, heirs' returns ------------------------------------------

FX = dict(fx1_year="2030", fx1_amount="12000", fx2_year="2028", fx2_amount="500")
ACAE = dict(acae1_year="2031", acae1_amount="9500", acae2_year="2029", acae2_person="2", acae2_amount="8800")
HEIRS = dict(hr_tx="2.5", hr_p1_ira="6", hr_p2_roth="0")


def test_excluded_foreign_income_builds_round_trips_and_stays_blank_by_default():
    assert form.build(values()).scenario.medicare.excluded_foreign_income == ()
    b = form.build(values(**FX))
    assert not b.errors, b.errors
    assert b.scenario.medicare.excluded_foreign_income == ((2030, D(12000)), (2028, D(500)))  # in the order entered
    back = form.values_of(b.scenario, b.settings)
    assert (back["fx1_year"], back["fx1_amount"], back["fx2_year"]) == ("2030", "12000", "2028")
    assert (form.build(back).scenario, form.build(back).settings) == (b.scenario, b.settings)
    more = dataclasses.replace(
        b.scenario, medicare=dataclasses.replace(b.scenario.medicare, excluded_foreign_income=tuple((2030 + i, D(i)) for i in range(5)))
    )
    assert form.rows(form.values_of(more, b.settings), "fx") == 5  # rows grow to fit


def test_excluded_foreign_income_raises_medicare_magi_and_is_unread_with_medicare_off():
    magi = lambda **kw: {r.year: r.medicare.magi for r in form.build(values(**kw)).cmp.plan.rows}
    assert (
        magi(fx1_year="2030", fx1_amount="500000")[2030] == magi()[2030] + 500000
        and magi(fx1_year="2030", fx1_amount="1")[2029] == magi()[2029]
    )
    assert form.build(values(medicare="0", fx1_year="2030", fx1_amount="abc")).errors == {}  # hidden: nothing is read


@pytest.mark.parametrize(
    "over, key",
    [
        (dict(fx1_year="2030"), "fx1_amount"),
        (dict(fx1_amount="5"), "fx1_year"),
        (dict(fx1_year="soon", fx1_amount="5"), "fx1_year"),
        (dict(fx1_year="2030", fx1_amount="-5"), "fx1_amount"),
        (dict(fx1_year="2030", fx1_amount="lots"), "fx1_amount"),
        (dict(fx1_year="2030", fx1_amount="1", fx2_year="2030", fx2_amount="2"), "fx2_year"),
    ],
)
def test_excluded_foreign_income_errors_name_the_field(over, key):
    assert key in form.build(values(**over)).errors


def test_entered_aca_benchmarks_build_round_trip_and_stay_empty_by_default():
    assert form.build(values(aca="1")).scenario.aca.entered == ()
    b = form.build(values(aca="1", **ACAE))
    assert not b.errors, b.errors
    assert b.scenario.aca.entered == ((2031, 0, D(9500)), (2029, 1, D(8800)))
    back = form.values_of(b.scenario, b.settings)
    assert (back["acae2_year"], back["acae2_person"], back["acae2_amount"]) == ("2029", "2", "8800")
    assert (form.build(back).scenario, form.build(back).settings) == (b.scenario, b.settings)
    assert form.build(values(aca="0", acae1_year="x", acae1_amount="y")).errors == {}  # off: nothing is read
    assert form.build(values(aca="1", medicare="0", **ACAE)).scenario.aca.entered  # stands alone, with Medicare off


def test_an_entered_aca_benchmark_replaces_that_years_figure():
    bench = lambda **kw: {
        r.year: r.aca.benchmark for r in form.build(values(aca="1", **kw)).cmp.plan.rows
    }  # person 2 is covered through 2028
    entered = bench(acae1_year="2028", acae1_person="2", acae1_amount="20000")
    assert entered[2027] == bench()[2027] and entered[2028] == 20000 != bench()[2028]


@pytest.mark.parametrize(
    "over, key",
    [
        (dict(acae1_year="2030"), "acae1_amount"),
        (dict(acae1_amount="5"), "acae1_year"),
        (dict(acae1_year="2030", acae1_amount="-5"), "acae1_amount"),
        (dict(acae1_year="2030", acae1_amount="x"), "acae1_amount"),
        (dict(acae1_year="2030", acae1_amount="5", acae1_person="3"), "acae1_person"),
        (dict(acae1_year="2030", acae1_amount="5", acae1_person=""), "acae1_person"),
        (dict(acae1_year="2030", acae1_amount="5", acae2_year="2030", acae2_amount="6"), "acae2_year"),
    ],
)
def test_entered_aca_errors_name_the_field(over, key):
    assert key in form.build(values(aca="1", **over)).errors


def test_entered_aca_for_person_2_is_refused_in_a_one_person_plan_and_one_per_person_year_is_fine():
    assert "acae1_person" in form.build(values(aca="1", people="1", acae1_year="2030", acae1_amount="5", acae1_person="2")).errors
    both = form.build(values(aca="1", acae1_year="2030", acae1_amount="5", acae2_year="2030", acae2_person="2", acae2_amount="6"))
    assert not both.errors


def test_heirs_returns_build_round_trip_and_are_blank_by_default():
    assert form.build(values()).settings.heirs_returns == ()
    b = form.build(values(**HEIRS))
    assert not b.errors, b.errors
    assert dict(b.settings.heirs_returns) == {"taxable": D("0.025"), "IRA 1": D("0.06"), "Roth 2": D(0)}  # 0 is a return, not blank
    back = form.values_of(b.scenario, b.settings)
    assert (back["hr_tx"], back["hr_p1_ira"], back["hr_p1_roth"], back["hr_p2_roth"]) == ("2.5", "6", "", "0")
    again = form.build(back)
    assert (again.scenario, again.settings) == (b.scenario, b.settings)


def test_heirs_returns_in_any_order_open_editable():
    b = form.build(values())
    st = dataclasses.replace(b.settings, heirs_returns=(("IRA 2", D("0.03")), ("taxable", D("0.01")), ("IRA 1", D("0.05"))))
    v = form.values_of(b.scenario, st)
    assert (v["hr_p2_ira"], v["hr_tx"], v["hr_p1_ira"]) == ("3", "1", "5")


def test_a_heirs_return_changes_the_heirs_tax_and_one_for_an_absent_account_is_dropped():
    plain = form.build(values()).cmp.plan_heirs.ira_tax
    assert form.build(values(hr_p1_ira="20")).cmp.plan_heirs.ira_tax != plain
    absent = form.build(values(hr_inh1="9", hr_conv="9"))  # no inherited IRA or Conversion Roth in the plan
    assert not absent.errors and absent.settings.heirs_returns == ()


@pytest.mark.parametrize("over", [dict(hr_tx="x"), dict(hr_p1_ira="-60"), dict(hr_p1_ira="101"), dict(hr_inh2="n/a")])
def test_heirs_return_errors_name_the_field(over):
    (key,) = over
    assert key in form.build(values(**over)).errors


def test_the_new_rows_add_and_remove_like_the_other_tables():
    v = dict(values(aca="1", **FX, **ACAE))
    assert form.add_row(v, "fx") == "fx3_year" and form.add_row(v, "acae") == "acae3_year"
    assert form.accepts("acae40_person") and not form.accepts("fx1_person") and form.accepts("hr_tx")
    assert form.remove_row(v, "acae", 1) and (v["acae1_year"], v["acae1_person"]) == ("2029", "2") and form.rows(v, "acae") == 2
    assert not form.removable(values(), "acae", 1)  # a blank row's person is not a value


# --- scheduled withdrawals, QCDs, cash events and the SPIA -----------------------------------------------------

WD = dict(wd_p1_ira_1_amount="12000", wd_p1_ira_2_amount="500", wd_p1_ira_2_start="70", wd_p1_ira_2_end="80", wd_p1_ira_2_change="-2.5")
QCD = dict(qcd1_amount="5000", qcd1_start="71", qcd1_years="3", qcd2_source="p2_ira", qcd2_amount="1", qcd2_start="72", qcd2_years="1")
EVENTS = dict(ev1_age="70", ev1_in="50000", ev1_label="Gift", ev2_age="75", ev2_person="2", ev2_out="20000", ev2_ltcg="3000")
SPIA = dict(spia="1", spia_exclusion="30", spia_end_age="90", spia_cola="2", spia_survivor="50")


def full_rows():
    """Every slot of every kind in use."""
    v = {}
    for slug, _, _, count in form.WD_ROWS:
        for i in range(1, count + 1):
            v.update({f"wd_{slug}_{i}_amount": f"{i}00{len(slug)}", f"wd_{slug}_{i}_change": "1.5", f"wd_{slug}_{i}_start": f"{60 + i}"})
    for i in range(1, form.QCD_SLOTS + 1):
        v.update(
            {
                f"qcd{i}_source": ("p1_ira", "p2_ira", "inh1", "inh2")[i - 1],
                f"qcd{i}_start": "71",
                f"qcd{i}_amount": "100",
                f"qcd{i}_years": "2",
            }
        )
    for i in range(1, 7):  # past the one event shown to start with
        v.update(
            {
                f"ev{i}_age": str(60 + i),
                f"ev{i}_person": str(1 + i % 2),
                f"ev{i}_in": "1",
                f"ev{i}_out": "2",
                f"ev{i}_ltcg": "3",
                f"ev{i}_label": f"e{i}",
            }
        )
    return dict(v, inh1_balance="40000", inh2_balance="30000", inh2_owner="2", inh2_year="2025")


@pytest.mark.parametrize(
    "over",
    [
        WD,
        QCD,
        EVENTS,
        SPIA,
        {**WD, **QCD, **EVENTS, **SPIA},
        full_rows(),
        dict(wd_p1_roth_1_amount="0"),  # a $0 schedule is still a schedule
        dict(wd_p1_ira_1_amount="0", wd_p1_ira_2_amount="9"),  # slot 2 after a placeholder slot 1
        dict(wd_p2_roth_1_amount="7000", wd_p2_roth_1_start="0", wd_p2_roth_1_end="0"),  # ends at its start
        dict(inh1_balance="50000", wd_inh1_1_amount="9000", wd_inh1_1_end="99"),
        dict(qcd1_source="inh2", qcd1_amount="0", qcd1_start="0", qcd1_years="100", inh2_balance="9000"),
        dict(p1_qcd_offset="2500.5", p2_qcd_offset="100"),
        dict(people="1", p1_qcd_offset="12", **EVENTS | {"ev2_person": "1"}),
        dict(ev1_age="0"),  # an event with only an age
        dict(ev1_label="Roof, 2030 (≈ $9k) — 100%", ev1_age="65"),  # punctuation and non-ASCII
        dict(ev1_label="y" * form.LABEL_MAX, ev1_age="65"),
        dict(ev3_in="999999999999", ev3_age="120"),
        dict(
            ev1_age="127", ev1_in="1", wd_p1_ira_1_amount="1", wd_p1_ira_1_start="130", qcd1_amount="1", qcd1_start="71", qcd1_years="150"
        ),  # past 120: the engine has no ceiling
        dict(spia="1", spia_funding="ira", spia_annuitant="2"),
        dict(spia="1", spia_funding="roth", spia_annuitant="1", spia_survivor="100", spia_cola="-50"),
        dict(spia="1", spia_purchase_age="50", spia_start_age="50", spia_income="0", spia_end_age="50"),  # owned before the plan, $0 income
        dict(spia="1", people="1", spia_exclusion="100", spia_cola="100"),
        dict(spia="0", spia_price="1234"),  # off: the seeds are not part of the plan, so they reset on reopening
    ],
)
def test_round_trip_of_withdrawals_qcds_events_and_the_spia(over):
    b = form.build(values(**over))
    assert not b.errors and not b.problem, (b.errors, b.problem)
    v = form.values_of(b.scenario, b.settings)
    again = form.build(v)
    assert (again.scenario, again.settings) == (b.scenario, b.settings)
    assert form.values_of(again.scenario, again.settings) == v  # and the values are stable


def test_withdrawals_build_in_slot_order_per_account():
    s = form.build(values(**WD, inh1_balance="1", wd_inh1_1_amount="5", wd_p2_ira_1_amount="9")).scenario
    acct = {a.name: a.withdrawals for a in s.accounts}
    assert [(w.amount, w.change, w.start_age, w.end_age) for w in acct["IRA 1"]] == [(12000, 0, 0, None), (500, D("-0.025"), 70, 80)]
    assert [w.amount for w in acct["IRA 2"]] == [9] and [w.amount for w in acct["Inherited 1"]] == [5] and acct["Roth 1"] == ()
    assert (
        form.build(values()).scenario.qcds == ()
        and form.build(values()).scenario.spia is None
        and form.build(values()).scenario.events == ()
    )


def test_qcds_events_and_spia_build_the_engine_objects():
    s = form.build(values(**QCD, **EVENTS, **SPIA, p2_qcd_offset="40")).scenario
    assert s.qcds == (Qcd("IRA 1", 71, D(5000), 3), Qcd("IRA 2", 72, D(1), 1))
    assert s.events == (Event(70, 0, D(50000), D(0), D(0), "Gift"), Event(75, 1, D(0), D(20000), D(3000), ""))
    assert s.spia == Spia(D(200000), "taxable", 70, 70, D(14000), 90, D("0.02"), D("0.3"), 0, D("0.5"))
    assert [p.qcd_offset for p in s.people] == [0, 40]
    ira = form.build(values(spia="1", spia_funding="ira", spia_annuitant="2", spia_exclusion="junk")).scenario.spia  # not read: IRA-funded
    assert (ira.funding, ira.annuitant, ira.exclusion_ratio) == ("IRA 2", 1, 0)


def test_the_example_projects_the_effects_of_each_feature():
    base = form.build(values()).cmp.plan.rows
    on = form.build(values(**{**WD, **QCD, **EVENTS, **SPIA})).cmp.plan.rows
    assert sum(r.scheduled for r in on) > sum(r.scheduled for r in base)
    assert sum(r.qcd for r in on) > 0 and sum(r.spia.payment for r in on) > 0
    assert [r.events.cash_in for r in on if r.events and r.events.cash_in] == [50000]
    assert all(r.qcd_rmd <= min(r.rmd, r.qcd) for r in on)


@pytest.mark.parametrize(
    "over, key, msg",
    [
        (dict(wd_p1_ira_1_amount="x"), "wd_p1_ira_1_amount", "Enter a number"),
        (dict(wd_p1_ira_1_start="65"), "wd_p1_ira_1_amount", "Enter a number"),  # a start age with no amount
        (dict(wd_p1_ira_1_amount="-1"), "wd_p1_ira_1_amount", "at least 0"),
        (dict(wd_p1_ira_1_amount="1", wd_p1_ira_1_change="-60"), "wd_p1_ira_1_change", "from -50 to 50"),
        (dict(wd_p1_ira_1_amount="1", wd_p1_ira_1_start="70", wd_p1_ira_1_end="60"), "wd_p1_ira_1_end", "Ends before it starts"),
        (dict(wd_p1_ira_1_amount="1", wd_p1_ira_1_start="6.5"), "wd_p1_ira_1_start", "whole number"),
        (dict(wd_p1_ira_2_amount="1"), "wd_p1_ira_2_amount", "first withdrawal before the second"),
        (dict(wd_inh1_1_amount="1"), "wd_inh1_1_amount", "no balance"),
        (dict(qcd1_amount="100"), "qcd1_start", "Enter a number"),
        (dict(qcd1_amount="100", qcd1_start="71", qcd1_years="0"), "qcd1_years", "from 1 to 999"),
        (dict(qcd1_amount="100", qcd1_start="71", qcd1_years="2", qcd1_source="inh1"), "qcd1_source", "no balance"),
        (
            dict(qcd1_amount="100", qcd1_start="71", qcd1_years="2", qcd1_source="p2_ira", people="1"),
            "qcd1_source",
            "IRA 2 is not in the plan",
        ),
        (dict(p1_qcd_offset="-1"), "p1_qcd_offset", "at least 0"),
        (dict(ev1_in="5"), "ev1_age", "Enter a number"),  # amounts with no age
        (dict(ev1_label="memo"), "ev1_age", "Enter a number"),
        (dict(ev1_age="70", ev1_out="x"), "ev1_out", "Enter a number"),
        (dict(ev1_age="70", ev1_in="-5"), "ev1_in", "at least 0"),
        (dict(ev1_age="1000"), "ev1_age", "from 0 to 999"),
        (dict(ev1_age="70", ev1_person="2", people="1"), "ev1_person", "Person 2 is not in the plan"),
        (dict(ev1_age="70", ev1_label="z" * (form.LABEL_MAX + 1)), "ev1_label", "characters or fewer"),
        (dict(spia="1", spia_price="0"), "spia_price", "above 0"),
        (dict(spia="1", spia_price=""), "spia_price", "Enter a number"),
        (dict(spia="1", spia_purchase_age="72"), "spia_start_age", "before the purchase age"),
        (dict(spia="1", spia_end_age="60"), "spia_end_age", "Ends before it starts"),
        (dict(spia="1", spia_cola="-51"), "spia_cola", "from -50 to 100"),
        (dict(spia="1", spia_exclusion="101"), "spia_exclusion", "from 0 to 100"),
        (dict(spia="1", spia_survivor="150"), "spia_survivor", "from 0 to 100"),
        (dict(spia="1", spia_annuitant="2", people="1"), "spia_annuitant", "Person 2 is not in the plan"),
        (dict(people="1", earned2_amount="1000"), "earned2_amount", "set it to 0 or choose Two"),  # its row is hidden with one person
        (dict(people="1", pension2_owner="2", pension2_amount="1000"), "pension2_owner", "Person 2 is not in the plan"),
    ],
)
def test_messages_name_the_field(over, key, msg):
    b = form.build(values(**over))
    assert msg in b.errors.get(key, ""), b.errors
    assert b.cmp is None


def test_fields_that_are_hidden_or_off_are_not_read():
    assert form.build(values(spia="0", spia_price="x", spia_start_age="y", spia_income="")).errors == {}  # annuity off
    assert form.build(values(spia="1", spia_funding="roth", spia_exclusion="x")).errors == {}  # exclusion is taxable-funded only
    assert "spia_exclusion" in form.build(values(spia="1", spia_funding="taxable", spia_exclusion="x")).errors
    assert (
        form.build(values(people="1", wd_p2_ira_1_amount="x", wd_p2_roth_2_end="x", p2_qcd_offset="x")).errors == {}
    )  # IRA 2 and Roth 2 are person 2's, so not in the plan, and person 2's row is hidden
    one = form.build(values(people="1", p2_ira_owner="1", p2_ira="5000")).scenario  # a single person with two IRAs, as RPM allows
    assert [(a.name, a.owner) for a in one.accounts if not a.inherited] == [("IRA 1", 0), ("Roth 1", 0), ("IRA 2", 0)]
    assert form.build(values(qcd1_source="p1_ira", qcd1_years="", qcd2_amount="", ev1_in="0", ev1_label="  ")).errors == {}  # empty rows


def test_clean_keeps_labels_longer_than_other_values_and_snaps_the_new_choices():
    assert len(form.clean("ev1_label", "a" * 200)) == form.LABEL_MAX and len(form.clean("ev1_in", "1" * 200)) == 40
    assert (
        form.clean("spia_funding", "gold") == "taxable"
        and form.clean("qcd1_source", "x") == "p1_ira"
        and form.clean("ev1_person", "3") == "1"
        and form.clean("ev9_person", "3") == "1"  # an added row snaps as the first does
        and form.clean("ev9_on", "yes") == "0"
    )
    assert form.clean("spia", "yes") == "0" and form.accepts("ev6_label") and form.accepts("wd_inh2_1_end")
    assert form.accepts(f"ev{form.MAX_ROWS}_age") and not form.accepts(f"ev{form.MAX_ROWS + 1}_age")


CWD = {"cwd_2028": "1000", "cwd_2030": "2500.50", "cwd_2031": "0", "cwd_2029": "  "}  # several years, a zero and a blank


@pytest.mark.parametrize(
    "over",
    [
        dict(conv_mode="entered"),
        dict(conv_mode="schedule"),
        dict(conv_mode="none"),
        dict(conv_mode="none", fill="1"),
        dict(conv_mode="entered", fill="1", fill_kind="irmaa", fill_irmaa="1"),
        dict(conv_mode="schedule", fill="1", fill_kind="agi", fill_agi="90000"),
        dict(conv_mode="entered", people="1", conv_owner="1"),
    ],
)
def test_conversion_account_withdrawals_round_trip_in_every_mode(over):
    b = form.build(values(**CWD, **over))
    assert not b.errors and not b.problem, (b.errors, b.problem)
    assert b.scenario.conversions.withdrawals == ((2028, D(1000)), (2030, D("2500.50")), (2031, D(0)))  # blank dropped, zero kept
    v = form.values_of(b.scenario, b.settings)
    assert v["cwd_2028"] == "1000" and v["cwd_2031"] == "0" and "cwd_2029" not in v
    again = form.build(v)
    assert (again.scenario, again.settings) == (b.scenario, b.settings)
    assert form.values_of(again.scenario, again.settings) == v


def test_withdrawals_alone_make_the_conversion_account_and_blank_ones_do_not():
    assert form.build(values(conv_mode="none", cwd_2030="5")).scenario.conversions.withdrawals == ((2030, D(5)),)
    assert form.build(values(conv_mode="none", cwd_2030="")).scenario.conversions is None
    two = values(conv_mode="none", cwd_2030="5", conv_source="p2_ira", conv_target="p2_roth")
    assert form.build(two).scenario.conversions.target == "Roth 2"
    sep = form.build(values(conv_mode="none", cwd_2030="5", conv_target="conv", conv_balance="1000")).scenario
    assert sep.conversions.target == "Conversion Roth" and next(a for a in sep.accounts if a.name == "Conversion Roth").balance == 1000


def test_a_bad_withdrawal_names_its_year():
    for text in ("abc", "-5"):
        b = form.build(values(cwd_2029=text))
        assert "cwd_2029" in b.errors and b.cmp is None and form.is_conv_key("cwd_2029") and form.accepts("cwd_2029")


def test_a_withdrawal_over_the_account_is_capped_with_the_engine_warning():
    b = form.build(values(cwd_2028="9" + "0" * 9))
    assert not b.errors
    assert any(w.startswith("2028: scheduled withdrawal from Roth 1 capped at") for w in b.cmp.plan.warnings)


def test_a_withdrawal_shows_in_year_by_year_and_as_a_flow_of_the_conversion_account():
    plain, drawn = (form.build(values(**kw)) for kw in ({}, {"cwd_2030": "1000"}))
    i = 3  # 2030
    p, d = plain.cmp.plan.rows[i], drawn.cmp.plan.rows[i]
    assert d.scheduled - p.scheduled == 1000 and d.flows["Roth 1"] - p.flows["Roth 1"] == -1000
    s, rows = drawn.scenario, drawn.cmp.plan.rows
    dol = views.Dollars(True, s.inflation)
    det = views.detail(s, rows, views.figs(s, rows, dol), i, dol)
    assert det["walk"]["Withdrawals, deposits and cash flow"]["Roth 1"] == -1000  # the conversion is its own line
    assert det["total_in"] - det["total_out"] == det["net"]


def _notes(*ws, **conv):
    from flywheel.engine.conversions import Warn

    s = form.build(values(**conv)).scenario
    return views.conversion_notes(s, [Warn(f"{y}: {k}", k, y, d) for k, y, d in ws])


def test_warnings_group_into_runs_of_consecutive_years_with_a_link_to_the_first_row():
    over = lambda y: ("fill_over", y, dict(kind="aca", level=D(4), measure=D(105700), limit=D("90920.4")))
    lines, by_year = _notes(over(2029), over(2030), over(2031), over(2034), conv_mode="none", fill="1", fill_kind="aca", fill_aca="400")
    assert [(ln["year"], ln["text"]) for ln in lines] == [
        (
            2029,
            "2029-2031: ACA income already above 400% of the poverty guideline before any conversion, so nothing extra is converted (3 years)",
        ),
        (2034, "2034: ACA income already above 400% of the poverty guideline before any conversion, so nothing extra is converted"),
    ]
    assert by_year[2030] == [
        "ACA income is $105,700, above the $90,920 limit (400% of the poverty guideline) before any conversion, so nothing extra is converted this year."
    ] and set(by_year) == {2029, 2030, 2031, 2034}


@pytest.mark.parametrize(
    "kind, level_key, level, measure, words",
    [
        ("bracket", "fill_bracket", "22", "Ordinary taxable income", "the top of the 22% bracket"),
        ("irmaa", "fill_irmaa", "2", "MAGI for the IRMAA tier", "the top of IRMAA tier 2"),
        ("irmaa", "fill_irmaa", "0", "MAGI for the IRMAA tier", "the IRMAA threshold with no surcharge"),
        ("agi", "fill_agi", "90000", "AGI", "your AGI target"),
    ],
)
def test_each_fill_kind_names_its_measure_and_limit(kind, level_key, level, measure, words):
    lines, by_year = _notes(
        ("fill_over", 2030, dict(kind=kind, level=D(level), measure=D(5000), limit=D(4000))),
        conv_mode="none",
        fill="1",
        fill_kind=kind,
        **{level_key: level},
    )
    assert lines[0]["text"] == f"2030: {measure} already above {words} before any conversion, so nothing extra is converted"
    assert by_year[2030] == [
        f"{measure} is $5,000, above the $4,000 limit ({words}) before any conversion, so nothing extra is converted this year."
    ]


def test_the_other_warnings_of_the_tab_and_only_those():
    from flywheel.engine.conversions import Warn

    lines, by_year = _notes(
        ("fill_capped", 2030, dict(converted=D(7000), source="IRA 1")),
        ("conv_cap", 2030, dict(account="IRA 1", take=D(100), want=D(900))),
        ("conv_cap", 2031, dict(account="IRA 1", take=D(0), want=D(900))),
        ("cwd_cap", 2031, dict(account="Roth 1", take=D(50), want=D(60))),
        conv_mode="none",
    )
    assert [ln["text"] for ln in lines] == [
        "2030: the fill stopped at what the IRA 1 can convert, with room left under the target",
        "2030-2031: the conversion is cut to what the IRA 1 holds (2 years)",
        "2031: the withdrawal from Roth 1 is cut to what it holds after the conversion",
    ]
    assert by_year[2030][1] == "$900 was set to convert from the IRA 1, but only $100 is available, so that is converted."
    assert (
        by_year[2031][1] == "$60 was set to withdraw from the Roth 1, but it holds $50 after this year's conversion, so that is withdrawn."
    )
    other = Warn("2030: QCD from IRA 1 capped", "qcd_cap", 2030, {})  # kinds that belong elsewhere, and plain strings, are left out
    assert views.conversion_notes(form.build(form.DEFAULTS).scenario, [other, "2030: taxable ends low"]) == ([], {})


def test_engine_warnings_carry_their_data_and_keep_their_text():
    b = form.build(values(cwd_2028="9" + "0" * 9, conv_mode="none", fill="1", fill_kind="agi", fill_agi="1000"))
    ws = b.cmp.plan.warnings
    cap = next(w for w in ws if getattr(w, "kind", "") == "cwd_cap")
    assert (
        cap.year == 2028
        and cap.data["account"] == "Roth 1"
        and cap == f"2028: scheduled withdrawal from Roth 1 capped at {cap.data['take']} (wanted {cap.data['want']})"
    )
    over = [w for w in ws if getattr(w, "kind", "") == "fill_over"]
    assert (
        [w.year for w in over] == list(range(2027, 2037))
        and over[0].data["kind"] == "agi"
        and over[0].data["measure"] > over[0].data["limit"] == 1000
    )
    assert over[0] == f"2027: fill target already exceeded with no fill ({over[0].data['measure']} over 1000)"


def test_a_missing_conversion_account_is_an_error_only_when_conversions_or_withdrawals_exist():
    quiet = form.build(values(people="1", conv_source="p2_ira", conv_mode="none"))
    assert not quiet.errors and quiet.scenario.conversions is None  # nothing to place
    for over in (dict(conv_mode="entered"), dict(cwd_2030="5"), dict(fill="1")):
        assert (
            form.build(values(people="1", conv_source="p2_ira", **{"conv_mode": "none", **over})).errors.get("conv_source")
            == "IRA 2 is not in the plan"
        )
    assert views.conversion_rows(quiet.scenario, quiet.cmp.plan.rows)[0]["source"] == quiet.cmp.plan.rows[0].end["IRA 1"]


def test_strip_heirs_tax_matches_the_sweep_in_present_value():
    # The strip's heirs' figure stands at the plan's end; in present value it must agree with the sweep's row for the same fill.
    from flywheel.engine import sweep

    s = form.build(form.EXAMPLE).scenario
    st = Settings()
    row = next(r for r in sweep.sweep(s, st).rows if r.target == ("bracket", D("0.22")))
    c = s.conversions
    plan = dataclasses.replace(
        s,
        conversions=dataclasses.replace(
            c, entered=(), schedule=None, fills=(sweep.Fill("bracket", D("0.22"), *sweep.default_ages(s), D(0)),)
        ),
    )
    heirs = next(x for x in views.strip(compare(plan, settings=st), plan, False, st) if x["label"].startswith("Heirs"))
    assert heirs["label"] == "Heirs' tax avoided"
    assert abs(D(heirs["value"].replace("+", "").replace(",", "")) + row.diff.heirs_tax) <= s.round_to
    nominal = next(x for x in views.strip(compare(plan, settings=st), plan, True, st) if x["label"].startswith("Heirs"))
    assert nominal["label"] == "Heirs' tax avoided, at plan end"


def test_percentages_are_stored_to_two_decimals():
    b = form.build(values(undist_share="88.95169788079840989893899947"))
    assert b.errors == {} and b.scenario.allocation.undistributed_share == D("0.8895")


def test_values_of_names_what_it_cannot_show():
    b = form.build(form.DEFAULTS)
    odd = dataclasses.replace(b.scenario, states=(StateRules("State", flat_rate=D("0.04"), agi_adjustments=((2027, D(5)),)),))
    with pytest.raises(ValueError, match="states"):
        form.values_of(odd, b.settings)


def test_rmd_start_age_and_spouse_beneficiary_build_and_round_trip():
    b = form.build(values(p1_rmd_age="75", p2_rmd_age="", p1_ira_spouse="1", p2_ira_spouse="1"))
    assert not b.errors, b.errors
    s = b.scenario
    assert [p.rmd_start_age for p in s.people] == [75, None]
    ira = {a.name: a for a in s.accounts}
    assert ira["IRA 1"].spouse_birth_year == 1964 and ira["IRA 2"].spouse_birth_year == 1962  # each the partner's birth year
    assert ira["Roth 1"].spouse_birth_year is None
    back = form.values_of(s, b.settings)
    assert (back["p1_rmd_age"], back["p2_rmd_age"], back["p1_ira_spouse"], back["p2_ira_spouse"]) == ("75", "", "1", "1")
    assert form.build(back).scenario == s


def test_scenarios_with_these_inputs_open_editable_and_a_spouse_without_a_partner_does_not():
    b = form.build(form.DEFAULTS)
    s = b.scenario
    mine = dataclasses.replace(
        s,
        people=(dataclasses.replace(s.people[0], rmd_start_age=73), s.people[1]),
        accounts=tuple(dataclasses.replace(a, spouse_birth_year=1964) if a.name == "IRA 1" else a for a in s.accounts),
    )
    assert form.values_of(mine, b.settings)["p1_rmd_age"] == "73"
    one = form.build(values(people="1")).scenario  # the engine takes any spouse year for one person; the box needs a partner
    odd = dataclasses.replace(
        one, accounts=tuple(dataclasses.replace(a, spouse_birth_year=1970) if a.name == "IRA 1" else a for a in one.accounts)
    )
    with pytest.raises(ValueError):
        form.values_of(odd, b.settings)


@pytest.mark.parametrize(
    "over, key",
    [(dict(p1_rmd_age="71"), "p1_rmd_age"), (dict(p2_rmd_age="abc"), "p2_rmd_age"), (dict(p1_rmd_age="73.5"), "p1_rmd_age")],
)
def test_rmd_start_age_errors_name_the_field(over, key):
    assert key in form.build(values(**over)).errors


def test_the_inputs_are_ignored_for_one_person():
    b = form.build(values(people="1", p2_rmd_age="71", p1_ira_spouse="1"))
    assert not b.errors and b.scenario.accounts[0].spouse_birth_year is None  # no partner: the box means nothing


def test_the_setup_page_shows_the_new_inputs_and_keeps_them_through_an_edit_and_a_bad_value(tmp_path):
    from starlette.testclient import TestClient

    from flywheel.app import store
    from flywheel.app.web import create_app

    b = form.build(values(aca="1", **FX, **ACAE, **HEIRS))
    assert not b.errors, b.errors
    c = TestClient(create_app(tmp_path / "scn"), base_url="http://127.0.0.1:8765")
    store.save("Mine", b.scenario, b.settings, folder=c.app.folder)
    page = c.get("/s/mine/setup").text
    assert "can't be edited here yet" not in page
    for key in ("fx1_year", "fx2_amount", "acae1_year", "acae2_person", "acae2_amount", "hr_tx", "hr_p1_ira", "hr_inh2"):
        assert f'name="{key}"' in page, key
    assert 'addrow?add=fx"' in page and 'addrow?add=acae"' in page
    c.post("/s/mine/edit", data={"_tab": "setup", "fx1_amount": "x", "acae1_amount": "-1", "hr_tx": "abc"})
    bad = c.get("/s/mine/setup").text
    assert bad.count('aria-invalid="true"') >= 3 and "Enter a number" in bad
    c.post("/s/mine/edit", data={"_tab": "setup", "fx1_amount": "700", "acae1_amount": "9600", "hr_tx": "3"})
    assert c.post("/s/mine/save").status_code in (200, 303)
    s, st = store.load("Mine", folder=c.app.folder)[:2]
    assert s.medicare.excluded_foreign_income[0] == (2030, D(700)) and s.aca.entered[0] == (2031, 0, D(9600))
    assert dict(st.heirs_returns)["taxable"] == D("0.03")


def test_a_row_added_or_cleared_keeps_a_clean_draft_clean_when_the_rendered_defaults_are_posted(tmp_path):
    import re

    from starlette.testclient import TestClient

    from flywheel.app import store
    from flywheel.app.web import create_app

    v = dict(values(aca="1"))
    assert form.add_row(v, "acae") == "acae3_year" and v["acae3_person"] == "1"  # the select has no blank option
    assert form.remove_row(v, "acae", 3) and form.remove_row(v, "acae", 2) and v["acae2_person"] == "1"
    b = form.build(values(aca="1"))
    c = TestClient(create_app(tmp_path / "scn"), base_url="http://127.0.0.1:8765")
    store.save("Mine", b.scenario, b.settings, folder=c.app.folder)
    c.get("/s/mine/setup")
    assert c.post("/s/mine/addrow?add=acae", data={}).status_code == 200
    page = c.get("/s/mine/setup").text
    posted = {"_tab": "setup"}  # what a browser sends for the new row: its inputs, and each select's chosen (or first) option
    for name in re.findall(r'<input[^>]*name="(acae\d+_(?:year|amount))"', page):
        posted[name] = re.search(rf'<input[^>]*name="{name}" value="([^"]*)"', page)[1]
    for name, body in re.findall(r'<select[^>]*name="(acae\d+_person)"[^>]*>(.*?)</select>', page, re.S):
        posted[name] = (re.search(r'<option value="([^"]*)" selected', body) or re.search(r'<option value="([^"]*)"', body))[1]
    assert "acae3_person" in posted and form.rows(c.app.drafts["Mine"].values, "acae") == 3
    r = c.post("/s/mine/edit", data=posted)
    assert not c.app.drafts["Mine"].dirty and "Unsaved" not in r.text


OFF = dict(
    inh1_on="0",
    inh1_balance="40000",
    inh1_year="2020",
    inh1_s1="50",
    inh1_s2="50",
    **{f"inh1_s{j}": "0" for j in range(3, 11)},
    wd_inh1_1_amount="3000",
)


def test_a_switched_off_inherited_ira_keeps_its_inputs_through_a_round_trip():
    b = form.build(values(**OFF))
    assert not b.errors and not b.problem, (b.errors, b.problem)
    acct = {a.name: a for a in b.scenario.accounts}["Inherited 1"]
    assert not acct.include and acct.balance == 40000 and acct.withdrawals[0].amount == 3000 and acct.inherited.schedule[0] == D("0.5")
    v = form.values_of(b.scenario, b.settings)  # opens in the editor, not read-only
    assert {k: v[k] for k in OFF} == OFF
    assert form.build(v).scenario == b.scenario
    on = form.build(values(**{**OFF, "inh1_on": "1"}))
    assert on.scenario.accounts[-1].include and on.cmp.plan.rows[-1].end != b.cmp.plan.rows[-1].end
    assert b.cmp == form.build(values(inh1_balance="0")).cmp  # the same comparison as with no slot


def test_a_switched_off_slot_is_checked_like_an_on_slot():
    for bad in (dict(inh1_s1="50"), dict(wd_inh1_1_amount="bad"), dict(wd_inh1_1_amount="1", wd_inh1_1_start="9", wd_inh1_1_end="1")):
        off = form.build(values(inh1_on="0", inh1_balance="40000", **bad)).errors
        assert off and off == form.build(values(inh1_on="1", inh1_balance="40000", **bad)).errors, bad
    assert form.build(values(inh1_on="0", inh1_balance="40000", wd_inh1_1_amount="3000")).errors == {}


def test_a_switched_off_slot_cannot_be_a_qcd_source():
    b = form.build(values(inh1_on="0", inh1_balance="9000", qcd1_source="inh1", qcd1_amount="1", qcd1_start="72", qcd1_years="3"))
    assert b.errors == {"qcd1_source": "Inherited IRA 1 is switched off"}


def test_setup_summary_says_a_slot_is_off():
    assert views.setup_sums(values(inh1_balance="5", inh2_balance="5"))["inherited"] == "2 inherited IRAs"
    assert views.setup_sums(values(inh1_balance="5", inh2_balance="5", inh2_on="0"))["inherited"] == "1 inherited IRA, 1 off"
    assert views.setup_sums(values(inh1_balance="5", inh1_on="0"))["inherited"] == "none, 1 off"


def test_an_empty_slot_gives_the_same_qcd_message_whether_or_not_it_is_ticked():
    q = dict(qcd1_source="inh1", qcd1_amount="1", qcd1_start="72", qcd1_years="3")
    errs = [form.build(values(inh1_on=on, inh1_balance="0", **q)).errors for on in ("1", "0")]
    assert errs[0] == errs[1] == {"qcd1_source": "This inherited IRA has no balance"}


def test_a_switched_off_qcd_stream_keeps_its_inputs_through_a_round_trip():
    off = dict(qcd1_on="0")
    b = form.build(values(**QCD, **off))
    assert not b.errors and not b.problem, (b.errors, b.problem)
    s = b.scenario
    assert [q.include for q in s.qcds] == [False, True] and s.qcds[0] == Qcd("IRA 1", 71, D(5000), 3, False)
    v = form.values_of(s, b.settings)  # opens in the editor, not read-only
    want = values(**QCD, **off)
    assert {k: v[k] for k in (*QCD, *off)} == {k: want[k] for k in (*QCD, *off)}
    assert form.build(v).scenario == s
    assert all(q.include for q in form.build(values(**QCD)).scenario.qcds)


def test_a_switched_off_qcd_stream_gives_the_comparison_without_it():
    assert form.build(values(**QCD, qcd1_on="0", qcd2_on="0")).cmp == form.build(values()).cmp
    assert form.build(values(**QCD)).cmp != form.build(values()).cmp


def test_a_switched_off_qcd_stream_is_checked_like_an_on_one():
    bad = dict(qcd1_amount="x", qcd1_start="72", qcd1_years="3", qcd2_source="inh2", qcd2_amount="1", qcd2_start="72", qcd2_years="1")
    on = form.build(values(**bad)).errors
    assert on and on == form.build(values(**bad, qcd1_on="0", qcd2_on="0")).errors and {"qcd1_amount", "qcd2_source"} <= on.keys()


def test_a_switched_off_qcd_stream_skips_the_qcd_checks():
    q = dict(qcd1_source="p1_ira", qcd1_amount="900000", qcd1_start="60", qcd1_years="10")
    assert form.build(values(**q)).cmp.plan.warnings != form.build(values(**q, qcd1_on="0")).cmp.plan.warnings == []


def test_setup_summary_counts_qcd_streams_that_are_off():
    assert views.setup_sums(values(**QCD))["qcds"] == "2 streams"
    assert views.setup_sums(values(**QCD, qcd2_on="0"))["qcds"] == "1 stream, 1 off"
    assert views.setup_sums(values(**QCD, qcd1_on="0", qcd2_on="0"))["qcds"] == "none, 2 off"


def test_a_switched_off_event_keeps_its_inputs_through_a_round_trip():
    off = dict(ev1_on="0", ev2_on="0")
    b = form.build(values(**EVENTS, **off))
    assert not b.errors and not b.problem, (b.errors, b.problem)
    s = b.scenario
    assert [e.include for e in s.events] == [False, False] and s.events[0] == Event(70, 0, D(50000), D(0), D(0), "Gift", False)
    v = form.values_of(s, b.settings)  # opens in the editor, not read-only
    want = values(**EVENTS, **off)
    assert {k: v[k] for k in (*EVENTS, *off)} == {k: want[k] for k in (*EVENTS, *off)}
    assert form.build(v).scenario == s
    assert all(e.include for e in form.build(values(**EVENTS)).scenario.events)


def test_a_switched_off_event_gives_the_comparison_without_it():
    assert form.build(values(**EVENTS, ev1_on="0", ev2_on="0")).cmp == form.build(values()).cmp
    assert form.build(values(**EVENTS)).cmp != form.build(values()).cmp


def test_a_switched_off_event_is_checked_like_an_on_one():
    bad = dict(ev1_age="x", ev1_in="5", ev2_age="80", ev2_in="1", ev2_label="y" * 500, ev2_person="2", p2_birth="")
    on = form.build(values(**bad)).errors
    assert on and on == form.build(values(**bad, ev1_on="0", ev2_on="0")).errors and {"ev1_age", "ev2_label"} <= on.keys()


def test_setup_summary_counts_events_that_are_off():
    assert views.setup_sums(values(**EVENTS))["events"] == "2 events"
    assert views.setup_sums(values(**EVENTS, ev2_on="0"))["events"] == "1 event, 1 off"
    assert views.setup_sums(values(**EVENTS, ev1_on="0", ev2_on="0"))["events"] == "none, 2 off"
    assert views.setup_sums(values(ev1_on="0"))["events"] == "none"  # an empty row is not an event


def test_unfavourable_differences_are_flagged_by_direction():
    assert views.worse(D(5), False) and views.worse(D(-5), True)  # more tax, less portfolio
    assert not views.worse(D(5), True) and not views.worse(D(0), False) and not views.worse(D(-5), None) and not views.worse(None, True)
    b = form.build(form.DEFAULTS)
    s, cmp = b.scenario, b.cmp
    rows = {r[0]: r for r in views.summary_rows(cmp, s)}
    d = cmp.diff
    assert rows["Federal tax, lifetime"][4] == (d.federal_tax > 0)
    assert rows["Ending portfolio"][4] == (d.ending < 0)
    assert not rows["RMDs from your IRAs, lifetime"][4]
    dol = views.Dollars(True, s.inflation)
    plan, base = views.figs(s, cmp.plan.rows, dol), views.figs(s, cmp.baseline.rows, dol)
    which, cols = next((k, [c[0] for c in cs]) for k, (_, cs) in views.column_sets(s).items() if any(c[0] == "vs" for c in cs))
    t, j = views.year_table(s, plan, base, which), cols.index("vs")
    assert {(i, j) for i, r in enumerate(t.rows) if r[j].startswith("−")} == t.bad


def test_compare_break_even_row_for_two_scenarios_needs_the_same_people():
    s = form.build(form.EXAMPLE).scenario
    other = dataclasses.replace(s, living_expenses=s.living_expenses + 10000)
    row = lambda ref: [r for r in views.summary_rows(compare(s, ref), s, ref=ref) if "Break-even" in r[0]]
    assert len(row(other)) == 1 and row(other)[0][4] is False  # neutral
    older = dataclasses.replace(other, people=(dataclasses.replace(s.people[0], birth_year=s.people[0].birth_year - 1), *s.people[1:]))
    shown = row(older)  # still shown, with the plan's people's ages, and labelled so
    assert [r[0] for r in shown] == ["Break-even age, plan's ages"] and shown[0][3] == row(other)[0][3]


def test_strip_net_is_one_present_value_in_either_mode():
    for parity in (False, True):
        s = dataclasses.replace(form.build(form.EXAMPLE).scenario, parity=parity)
        st = Settings()
        cmp = compare(s, settings=st)
        factor = (1 + s.inflation) * (1 if parity else 1 + st.discount_rate)  # the ending portfolio's own factor
        net, heirs = (next(x for x in views.strip(cmp, s, False, st) if x["label"].startswith(k))["value"] for k in ("Value", "Heirs"))
        num = lambda v: D(v.replace("+", "").replace(",", "").replace("−", "-"))
        assert abs(num(net) - (cmp.diff.ending_pv + num(heirs))) <= s.round_to  # the figures shown add up
        assert abs(num(net) - cmp.value_diff[-1] / factor ** len(cmp.years)) <= s.round_to


def test_break_even_age_names_a_person_who_has_died_by_then():
    from test_golden_m4 import S as GOLDEN

    # GOLDEN over 12 years with a 200k conversion in 2026 breaks even in 2030; person 2 (born 1955) dies at 73, in 2028.
    s = dataclasses.replace(
        GOLDEN,
        years=12,
        people=(GOLDEN.people[0], Person(1955, death_age=73)),
        conversions=Conversions("ira", "conv", entered=((2026, D(200000)),)),
    )
    assert views.break_even(compare(s), s)["value"] == "77 / deceased (2030)"


def test_results_headline_names_a_later_break_even_or_never():
    plan = lambda **kw: form.build({**form.EXAMPLE, **{f"conv_{y}": "0" for y in range(2027, 2037)}, **kw}).scenario
    later = plan(conv_2027="300000", conv_2028="300000", conv_2029="300000")  # IRMAA billed two years late: behind, then ahead from 2034
    c = compare(later)
    assert views.lede(c, later, False, Settings()).endswith(f". Conversions pay off from {c.break_even}, at ages 72 / 70.")
    short = plan(conv_2027="500000", p1_death="74", p2_death="72")  # the plan ends before the payback
    assert views.lede(compare(short), short, False, Settings()).endswith(". Conversions don't pay off before the plan ends.")
    flat = plan()
    assert views.lede(compare(flat), flat, False, Settings()) == "This plan has no conversions, so it matches the baseline."


def test_results_headline_credits_conversions_only_when_nothing_else_differs():
    plan = lambda **kw: form.build({**form.EXAMPLE, **{f"conv_{y}": "0" for y in range(2027, 2037)}, **kw}).scenario
    alt = plan(ss_case="alternate")  # no conversions; the baseline switches back to the primary set
    c = compare(alt)
    assert any(c.value_diff)
    lede = views.lede(c, alt, False, Settings())
    assert lede.startswith("Against the baseline, this plan ends ") and "onversions" not in lede.split(".")[0]
    assert lede.endswith(" It differs from the baseline in Social Security.")
    both = dataclasses.replace(alt, conversions=plan(conv_2027="100000").conversions)
    assert views.lede(compare(both), both, False, Settings()).endswith(" It differs from the baseline in conversions and Social Security.")


@pytest.mark.parametrize(
    "text, want",
    [
        ("67", (67, 0)),
        ("66y 3m", (66, 3)),
        ("66 3", (66, 3)),
        ("66.25", (66, 3)),
        ("795", (66, 3)),
        ("62y 0m", (62, 0)),
        ("70y 0m", (70, 0)),
        ("", (67, 0)),
    ],
)
def test_the_claiming_age_is_read_in_years_and_months_like_the_full_retirement_age(text, want):
    b = form.build(values(ssp1_age=text, p1_birth="1965"))  # 62 in 2027
    assert b.errors == {} and (b.scenario.ss[0].claim_age, b.scenario.ss[0].claim_months) == want


@pytest.mark.parametrize("text", ["70y 1m", "61y 11m", "67y 12m", "abc", "67.3"])
def test_a_claiming_age_outside_62y_to_70y_or_not_in_whole_months_is_refused(text):
    assert "ssp1_age" in form.build(values(ssp1_age=text)).errors


def test_the_birth_month_is_optional_and_places_the_claim_in_the_calendar():
    b = form.build(values(p1_birth="1960", p1_birth_month="11", ssp1_age="66y 3m", start_year="2026"))
    assert b.errors == {} and b.scenario.people[0].birth_month == 11
    v = form.values_of(b.scenario, b.settings)
    assert (v["p1_birth_month"], v["ssp1_age"]) == ("11", "66y 3m")
    assert form.build(values(p1_birth_month="")).scenario.people[0].birth_month == 1  # blank: January
    assert form.values_of(form.build(values(p1_birth_month="1")).scenario, Settings())["p1_birth_month"] == ""


def test_a_claim_that_falls_before_the_plan_starts_names_the_input_and_the_birth_month_can_fix_it():
    early = dict(p1_birth="1960", start_year="2027", ssp1_age="66y 11m")  # January 1960 + 66y 11m: December 2026
    assert "ssp1_age" in form.build(values(**early)).errors
    assert form.build(values(**early, p1_birth_month="2")).errors == {}  # January 2027


def _several(**kw):
    base = dict(
        conv_mode="none",
        fill="1",
        fill_kind="aca",
        fill_aca="400",
        fill_from="0",
        fill_to="",
        fill2_kind="irmaa",
        fill2_irmaa="0",
        fill2_from="0",
        fill2_to="",
        fill3_kind="agi",
        fill3_agi="90000",
        fill3_change="0",
        fill3_from="0",
        fill3_to="",
    )
    return form.build(values(**{**base, **kw})).scenario


def _over(slot, *years):
    from flywheel.engine.conversions import Warn

    return [Warn(f"{y}: x", "fill_over", y, dict(kind="aca", level=D(4), measure=D(105700), limit=D("90920.4"), slot=slot)) for y in years]


def test_a_target_already_exceeded_names_the_other_targets_that_are_then_not_used():
    s = _several()  # every target covers the whole plan
    (line,) = views.conversion_notes(s, _over(0, 2034, 2035, 2036))[0]
    assert line["text"] == (
        "2034-2036: ACA income already above target 1 (ACA 400%) before any conversion, so nothing extra is converted (3 years); "
        "targets 2 and 3 are not used in those years"
    )
    (line,) = views.conversion_notes(s, _over(1, 2034))[0]
    assert "; targets 1 and 3 are not used in that year" in line["text"]


def test_only_targets_active_in_a_warned_year_are_named_and_a_partial_overlap_says_which_years():
    born = _several().people[0].birth_year
    # target 2 runs in 2036 and 2037 only; target 3 not at all in 2034-2037 (it starts later)
    s = _several(fill2_from=str(2036 - born), fill2_to=str(2037 - born), fill3_from=str(2040 - born))
    (line,) = views.conversion_notes(s, _over(0, 2034, 2035, 2036, 2037))[0]
    assert line["text"].endswith("(4 years); target 2 (2036-2037) is not used")
    (line,) = views.conversion_notes(s, _over(0, 2034, 2035))[0]
    assert "not used" not in line["text"]  # nobody else is active in those years: no clause
    (line,) = views.conversion_notes(s, _over(0, 2036, 2037))[0]
    assert line["text"].endswith("(2 years); target 2 is not used in those years")
    # a single target has no others, and the wording without a slot stays as it was
    one = _several(fill2_kind="none", fill3_kind="none")
    assert "not used" not in views.conversion_notes(one, _over(0, 2034, 2035))[0][0]["text"]


def test_targets_exceeded_in_the_same_years_do_not_call_each_other_unused():
    s = _several()
    lines = views.conversion_notes(s, _over(0, 2038, 2039, 2040) + _over(1, 2038, 2039, 2040))[0]
    assert [ln["text"].split("; ", 1)[1] for ln in lines] == ["target 3 is not used in those years"] * 2  # only the one not itself exceeded
    # target 2 exceeded in only part of the run: named for the years it is not itself exceeded
    (first, second) = views.conversion_notes(s, _over(0, 2038, 2039, 2040) + _over(1, 2039))[0]
    assert first["text"].endswith("; targets 2 (2038, 2040) and 3 are not used")  # not "2038-2040": 2039 is target 2's own


def test_the_settings_summary_keeps_the_amount_as_precise_as_typed():
    names = ("IRA 1", "Roth 1")
    v = lambda a: {**values(conv_mode="schedule", conv_change="0", conv_from="65", conv_to="74"), "conv_amount": a}
    assert views.conv_sum(v("12345.67"), names, {}).startswith("IRA 1 into Roth 1 · $12,345.67 · ")
    assert views.conv_sum(v("$40000"), names, {}).startswith("IRA 1 into Roth 1 · $40,000 · ")
    assert views.conv_sum(v("1,250.5"), names, {}).startswith("IRA 1 into Roth 1 · $1,250.5 · ")
    assert "$12,346" not in views.conv_sum(v("12345.67"), names, {})
