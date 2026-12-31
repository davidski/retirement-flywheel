"""Chart rules (SPEC 11.1): one y-axis per panel, area and stacked charts start at zero, negatives drawn below a zero rule."""

import re

from flywheel.app import charts

AGES = list(range(65, 71))
YEARS = [2027 + i for i in range(6)]


def ytick_labels(svg):
    return re.findall(r'class="ch-ax">([^<]*)</text>', svg)


def test_no_second_axis_machinery_is_left():
    assert not hasattr(charts.Frame(AGES, YEARS, 0, 1), "right") and not hasattr(charts.Frame, "yr")
    assert "right axis" not in str(charts.taxes(AGES, YEARS, [1e3] * 6, [1e2] * 6, [0.1] * 6, [0.12] * 6).key)


def test_taxes_is_two_aligned_panels_with_the_year_axis_once():
    ch = charts.taxes(AGES, YEARS, [9e3] * 6, [1e3] * 6, [0.08] * 6, [0.12, 0.12, 0.22, 0.22, 0.12, 0.12])
    assert ch.svg.count("Tax paid") == 1 and ch.svg.count("Federal rates") == 1
    assert ch.svg.count('class="ch-tick"') == len(AGES)  # one tick row, under the lower panel
    assert ch.svg.count('class="ch-marg"') == 2  # the step line and its direct label's swatch
    assert "Marginal 22.0%" not in ch.svg and "Marginal 12.0%" in ch.svg  # labelled at the line end, not in a legend
    assert [c for c in ch.rows[2] if "%" in c] == ["8.0%", "22.0%"]  # the table keeps the rates


def test_balance_starts_at_zero_fills_to_zero_and_adds_a_difference_panel():
    plan, base = [1.60e6, 1.62e6, 1.65e6, 1.70e6, 1.72e6, 1.75e6], [1.61e6, 1.63e6, 1.64e6, 1.66e6, 1.70e6, 1.71e6]
    ch = charts.balance(AGES, YEARS, plan, base, [])
    assert "$0" in ytick_labels(ch.svg) and ch.svg.count(">Balances, plan minus baseline</text>") == 1
    f = charts.Frame(AGES, YEARS, 0, max(plan + base) * 1.04, h=230)  # the main panel's frame
    area = re.search(r'<polygon points="([^"]*)" class="ch-area"', ch.svg).group(1).split()
    assert area[0].endswith(f",{f.y(0):.1f}") and area[-1].endswith(f",{f.y(0):.1f}")  # the area is filled to $0
    assert "ch-area-pos" in ch.svg and "ch-area-neg" in ch.svg
    assert ch.rows[0][-1] == "−$10k"  # plan minus baseline, year 1


def test_balance_difference_panel_names_its_dollars_and_labels_the_final_value():
    plan, base = [1.60e6, 1.62e6, 1.65e6, 1.70e6, 1.72e6, 1.75e6], [1.61e6, 1.63e6, 1.64e6, 1.66e6, 1.70e6, 1.65e6]
    ch = charts.balance(AGES, YEARS, plan, base, [], unit="today's dollars")
    assert "Balances, plan minus baseline, today&#x27;s dollars" in ch.svg and ">+$100k</text>" in ch.svg


def test_balance_below_zero_gets_a_zero_rule():
    ch = charts.balance(AGES, YEARS, [5e4, 2e4, -3e4, -6e4, -9e4, -1e5], [5e4] * 6, [])
    assert "−$100k" in ytick_labels(ch.svg) and 'class="ch-zero"' in ch.svg


def test_stacked_draws_negatives_below_zero_and_totals_them():
    ch = charts.stacked(AGES, YEARS, {"Taxable": [-2e4, -1e4, 0, 1e4, 2e4, 3e4], "IRA": [1e5] * 6})
    assert 'class="ch-zero"' in ch.svg and any(t.startswith("−") for t in ytick_labels(ch.svg))
    assert ch.svg.count("<polygon") == 3  # IRA, Taxable above zero, Taxable below zero
    assert ch.rows[0][-1] == "$80k"  # the table's Total includes the negative, as the picture does


def test_stacked_without_negatives_starts_at_zero_with_no_zero_rule():
    ch = charts.stacked(AGES, YEARS, {"A": [1e4] * 6, "B": [2e4] * 6})
    assert ytick_labels(ch.svg)[0] == "$0" and 'class="ch-zero"' not in ch.svg
    assert [k for _, k in ch.key] == ["A", "B"] and ">B</text>" not in ch.svg  # named in the key under the chart only


def test_cashflow_draws_negative_income_below_zero():
    ch = charts.cashflow(AGES, YEARS, {"Social Security": [3e4] * 6, "Other": [-5e3] * 6}, {"Taxes": [1e4] * 6})
    assert 'class="ch-zero"' in ch.svg and any(t.startswith("−") for t in ytick_labels(ch.svg))
    assert ch.svg.count("<rect") >= 12  # a bar for each source and year, the negative ones below the rule


def test_balance_all_negative_keeps_zero_in_range():
    """Review finding: with every balance negative the range excluded 0, where the area closes."""
    ch = charts.balance(AGES, YEARS, [-4e5] * 6, [-4e5] * 6, [])
    assert {"−$400k", "−$200k"} <= set(ytick_labels(ch.svg))  # the main panel spans down from 0


def test_ticks_always_reach_the_highest_value():
    """Bars ran past the top gridline into the panel title when the top was less than half a step over a tick."""
    for lo, hi in ((-19e3, 46e3), (0, 41e3), (0, 1.09e6), (-4e5, -1e3), (0, 7.3), (1.6e6, 1.75e6)):
        t = charts.ticks(lo, hi)
        assert t[0] <= lo and t[-1] >= hi, (lo, hi, t)


def test_sweep_best_label_stays_below_the_panel_title():
    names, vals = ["No fill", "10%", "12%", "35%"], [0.0, 22e3, 46e3, -19e3]  # the screenshot: a $20k step, top tick was $40k
    ch = charts.sweep(names, vals, charts.money, 2, True, "Ending portfolio")
    title_y = float(re.search(r'<text x="[^"]*" y="([^"]*)" class="ch-pt">', ch.svg).group(1))
    label_y = float(re.search(r'<text x="[^"]*" y="([^"]*)"[^>]*class="ch-ml ch-bl">', ch.svg).group(1))
    rect_top = min(float(y) for y in re.findall(r'<rect x="[^"]*" y="([^"]*)"', ch.svg))
    assert title_y + 12 < label_y < rect_top


def test_stacked_bars_start_at_zero_and_total_in_the_table():
    ch = charts.bars(AGES, YEARS, {"Owners' IRAs": [4e4] * 6, "Inherited IRAs": [0, 0, 1e4, 1e4, 0, 0]}, "RMDs")
    assert "$0" in ytick_labels(ch.svg) and ch.svg.count('class="f0"') == 6 and ch.svg.count('class="f1"') == 2  # a bar per year
    assert ch.headers[-1] == "Total" and ch.rows[2][-1] == "$50k"


def test_balance_area_draws_overdrawn_years_below_the_zero_rule():
    ch = charts.balance_area(AGES, YEARS, [5e4, 2e4, -1e4, -3e4, 1e4, 2e4], "Taxable account balance")
    assert "$0" in ytick_labels(ch.svg) and "ch-zero" in ch.svg and "ch-area-neg" in ch.svg
    assert ch.rows[3][-1] == "−$30k"  # not clamped


def test_rate_without_a_baseline_is_one_line_and_names_itself():
    ch = charts.rate(AGES, YEARS, [0.02, 0.03, 0.04, 0.03, 0.02, 0.01], name="Expenses as a share of investments")
    assert "ch-base" not in ch.svg and ch.headers == ["Age", "Year", "Plan"] and "Expenses as a share" in ch.label
    assert ch.rows[2][-1] == "4.0%"


def test_all_zero_series_get_distinct_dollar_ticks():
    for ch in (
        charts.bars(AGES, YEARS, {"Owners' IRAs": [0.0] * 6, "Inherited IRAs": [0.0] * 6}, "RMDs"),
        charts.balance_area(AGES, YEARS, [0.0] * 6, "Taxable"),
    ):
        ticks = [t for t in ytick_labels(ch.svg) if t.startswith("$")]
        assert len(ticks) == len(set(ticks)) > 1 and "$0" in ticks and "$1" not in ticks


def test_a_missing_share_is_a_gap_in_the_line_and_a_dash_in_the_table():
    ch = charts.rate(AGES, YEARS, [0.02, 0.03, None, 0.04, 0.05, 0.06], name="Expenses as a share of investments")
    assert ch.svg.count('<polyline points="') == 2 and ch.svg.count('class="ch-plan"') >= 2  # the line breaks at the gap year
    assert [r[-1] for r in ch.rows] == ["2.0%", "3.0%", "—", "4.0%", "5.0%", "6.0%"]
    assert charts.rate(AGES, YEARS, [None] * 6, name="x").rows[0][-1] == "—"  # an all-gap series still draws


def test_expense_share_is_none_without_a_start_balance():
    from decimal import Decimal as D

    from flywheel.app import views

    plan = [{"age": 65 + i, "ages": str(65 + i), "year": 2027 + i, "expense_share": D("0.04") if i != 1 else None} for i in range(3)]
    ch = views.chart("expense_share", None, None, None, plan, plan)
    assert [r[-1] for r in ch.rows] == ["4.0%", "—", "4.0%"]


def test_a_one_year_run_between_gaps_is_a_dot_in_the_series_colour():
    svg = charts.rate(AGES, YEARS, [0.02, None, 0.03, None, 0.04, 0.05], name="x").svg
    assert svg.count("<circle") == 2 and 'class="ch-plan ch-dot"' in svg and svg.count('<polyline points="') == 1
    assert charts.rate(AGES, YEARS, [0.02, 0.03, 0.04, 0.03, 0.02, 0.01], name="x").svg.count("<circle") == 0


def test_bars_leave_out_a_series_that_is_zero_every_year():
    ch = charts.bars(AGES, YEARS, {"Owners' IRAs": [4e4] * 6, "Inherited IRAs": [0] * 6}, "RMDs")
    assert [k for _, k in ch.key] == ["Owners' IRAs"] and "Inherited IRAs" not in ch.headers


def test_mix_shares_sum_to_one_and_skip_empty_years():
    ch = charts.stacked([65, 66], [2027, 2028], {"Pre-tax": [300.0, 0.0], "Roth": [100.0, 0.0]}, share=True)
    assert ch.rows == [["65", "2027", "75%", "25%"], ["66", "2028", "0%", "0%"]]


def test_every_year_has_a_hover_cell_with_the_tables_values():
    ch = charts.balance(AGES, YEARS, [1.6e6] * 6, [1.61e6] * 6, [])
    tips = re.findall(r'class="ch-hit" role="img" data-rove data-tip="([^"]*)"', ch.svg)
    assert len(tips) == len(AGES) and ch.svg.count('class="ch-guide"') == len(AGES)
    assert tips[0] == "2027, age 65&#10;Plan: $1.6M&#10;Baseline: $1.61M&#10;Plan minus baseline: −$10k"
    assert ch.svg.count('tabindex="0"') == 1 and ch.svg.count('tabindex="-1"') == len(AGES) - 1  # one tab stop
    assert 'aria-label="2027, age 65, Plan: $1.6M,' in ch.svg
    assert ch.svg.count("data-rove") == len(AGES) and ch.svg.startswith(
        '<svg viewBox="0 0 1180 458" role="group"'
    )  # not an img: the cells are named


def test_hover_names_both_ages_for_a_household():
    ages = [charts.Age(a, f"{a} and {a - 2}") for a in AGES]
    ch = charts.rate(ages, YEARS, [0.04] * 6)
    assert 'data-tip="2027, ages 65 and 63&#10;Plan: 4.0%"' in ch.svg


def test_sweep_bars_carry_hover_tips():
    ch = charts.sweep(["No fill", "12%"], [0.0, 46e3], charts.money, 1, True, "Ending portfolio")
    assert 'data-tip="12%\nEnding portfolio: ' in ch.svg and "\nBest target" in ch.svg


def test_shared_draws_both_charts_on_the_wider_axis():
    small = lambda: charts.bars(AGES, YEARS, {"A": [1000.0] * 6}, "Small")
    big = lambda: charts.bars(AGES, YEARS, {"A": [90000.0] * 6}, "Big")
    a, b = charts.shared(small, big)
    assert ytick_labels(a.svg) == ytick_labels(b.svg) == ytick_labels(big().svg)
    assert ytick_labels(small().svg) != ytick_labels(a.svg)  # alone, the small chart has its own, narrower axis


def test_value_area_draws_negatives_below_the_zero_rule_with_a_labelled_mark():
    vals = [-30e3, -10e3, 5e3, 20e3, 40e3, 60e3]  # behind through the second year, ahead from the third
    ch = charts.balance_area(AGES, YEARS, vals, "Value", [(AGES[2], "Break-even")])
    assert 'class="ch-zero"' in ch.svg and ">Break-even</text>" in ch.svg
    assert ytick_labels(ch.svg)[0].startswith("−") and [r[2] for r in ch.rows][:2] == ["−$30k", "−$10k"]  # nothing clamped
