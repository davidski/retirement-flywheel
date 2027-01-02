"""The Setup form: text values <-> Scenario (SPEC 11.1 editor scope). Pure, no I/O.

`values` is a dict of strings, one per input (what the browser sent). `build` turns it into a Scenario and Settings,
or into per-field messages; `values_of` is its inverse and refuses a scenario the form cannot show exactly.
"""

import re
from dataclasses import dataclass, field, replace
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from flywheel.engine import (
    AcaConfig,
    Account,
    Allocation,
    ClassReturns,
    Event,
    Expense,
    IncomeStream,
    Inherited,
    MedicareConfig,
    Mix,
    Person,
    Scenario,
    Settings,
    Spia,
    SSBenefit,
    StateRules,
    Withdrawal,
)
from flywheel.engine.compare import Comparison, compare
from flywheel.engine.conversions import Contribution, Conversions, Fill, Qcd, Schedule
from flywheel.engine.inherited import DEFAULT_SCHEDULE
from flywheel.engine.state import STREAMS
from flywheel.engine.tax import LawChange

D = Decimal
BIG = D(10) ** 12
SLOTS = ("pension1", "pension2", "other1", "other2", "earned1", "earned2")  # SPEC 5.2: two pensions, two other, one earned each
CONV_YEAR = re.compile(r"(?:conv|cwd)_\d{4}")  # per-year grid cells: conversion and conversion-account withdrawal
# The mix table's rows: input slug, engine account name, label. Only the taxable row has a tax-exempt cell (SPEC 4.2).
MIX_ROWS = (
    ("tx", "taxable", "Taxable"),
    ("p1_ira", "IRA 1", "IRA 1"),
    ("p1_roth", "Roth 1", "Roth 1"),
    ("p2_ira", "IRA 2", "IRA 2"),
    ("p2_roth", "Roth 2", "Roth 2"),
    ("conv", "Conversion Roth", "Conversion Roth (if in use)"),
    ("inh1", "Inherited 1", "Inherited IRA 1 (if in use)"),
    ("inh2", "Inherited 2", "Inherited IRA 2 (if in use)"),
)
# Scheduled withdrawals (SPEC 7.2): two schedules per IRA and Roth, one per inherited IRA. Slots are numbered from 1.
WD_ROWS = tuple((slug, name, label, 1 if slug.startswith("inh") else 2) for slug, name, label in MIX_ROWS[1:] if slug != "conv")
BASE_ADJ_SLUGS = ("p1_ira", "p2_ira")  # traditional IRAs: the only accounts with a baseline-only withdrawal adjustment (SPEC 9.1)
# IRA and Roth slots, like RPM's IRA 1/2 and Roth 1/2: any slot may belong to either person. The input slugs keep their
# historical p1_/p2_ names: p2_ira is IRA 2, whoever owns it.
ACCOUNT_SLOTS = (("p1_ira", "IRA 1", "ira"), ("p1_roth", "Roth 1", "roth"), ("p2_ira", "IRA 2", "ira"), ("p2_roth", "Roth 2", "roth"))
SLOT_NAME = {slug: name for slug, name, _ in ACCOUNT_SLOTS} | {"conv": "Conversion Roth"}
WO_NAMES = (*SLOT_NAME.values(), "Inherited 1", "Inherited 2")  # every account the plan can have: one withdrawal-order slot each (SPEC 7.7)
WO_KEYS = tuple(f"wo{i}" for i in range(1, len(WO_NAMES) + 1))
QCD_SOURCES = tuple(row for row in MIX_ROWS if row[0] in ("p1_ira", "p2_ira", "inh1", "inh2"))  # traditional and inherited IRAs (SPEC 7.5)
QCD_SLOTS, EVENT_SLOTS, LABEL_MAX = 4, 1, 120  # EVENT_SLOTS: cash events shown to start with; Add event adds more
STEP_SLOTS, TEMP_SLOTS, BRACKET_ROWS, ADJ_SLOTS = (
    4,
    4,
    12,
    2,
)  # rows shown to start with: expense steps, temporary expenses, state bracket rows (SPEC 8.2.1), one-off adjustments
FILL_PRE = ("fill", "fill2", "fill3")  # SPEC 7.6.2: a limit's keys; slot 1's are the ones from before there were several
FILL_SLOT = dict(kind="none", bracket="22", irmaa="0", aca="400", agi="100000", change="0", **{"from": "65", "to": "74"})  # slots 2, 3
FX_SLOTS, ACAE_SLOTS = 2, 2  # excluded foreign income (SPEC 6.1) and entered ACA benchmarks (SPEC 6.2)
# Numbered tables grow by "Add row" (and to fit a scenario that has more rows) up to MAX_ROWS. Key prefix -> (its fields, rows to start with);
# "m_" prefixes the second state's inputs (the move, SPEC 8.2.1).
MAX_ROWS = 40
ROWS = {
    "step": (("age", "pct"), STEP_SLOTS),
    "temp": (("amount", "start", "end"), TEMP_SLOTS),
    "xadj": (("year", "amount"), ADJ_SLOTS),  # one-off expense adjustments
    "aadj": (("year", "amount"), ADJ_SLOTS),  # one-off AGI adjustments
    "fx": (("year", "amount"), FX_SLOTS),  # excluded foreign income, added to Medicare MAGI
    "acae": (("year", "person", "amount"), ACAE_SLOTS),  # entered ACA benchmark premiums
    "ev": (("on", "person", "age", "label", "in", "out", "ltcg"), EVENT_SLOTS),  # cash events (SPEC 5.4)
    **{f"{m}{t}": (("lo", "rate"), BRACKET_ROWS) for m in ("", "m_") for t in ("sb", "sm")},
}
# A scheduled federal law change (SPEC 8 step 6): seven ordinary rates, six bracket tops per filing status, two standard deductions.
LAW_RATES, LAW_TOPS = (
    tuple(f"law_r{i}" for i in range(1, 8)),
    {"s": tuple(f"law_ts{i}" for i in range(1, 7)), "m": tuple(f"law_tm{i}" for i in range(1, 7))},
)
LAW_FIGURES = (*LAW_RATES, *LAW_TOPS["s"], *LAW_TOPS["m"], "law_std_s", "law_std_m")
ROW_BLANK = {
    "person": "1",
    "on": "1",
    "in": "0",
    "out": "0",
    "ltcg": "0",
}  # what a blank row holds where it is not "": a select with no empty option (the browser posts the first), a checkbox, or an amount that defaults to 0
ROW_KEY = re.compile(r"(\w+?)(\d+)_(\w+)")
STREAM_LABELS = {  # the state's income shares (SPEC 8.2): label of each stream in engine.state.STREAMS
    "ss": "Social Security",
    "ira": "IRA distributions and conversions",
    "ltcg": "Long-term capital gains",
    "exempt_interest": "Tax-exempt interest (added; outside federal AGI)",
    "pension1": "Pension 1",
    "pension2": "Pension 2",
    "other1": "Other income 1",
    "other2": "Other income 2",
}
SS_FIELDS = ("cola", "fra", "extra", "extra_from", "extra_to", "current")  # per person and set: ss{p|a}{1|2}_<field>
SHARE_DEFAULT = {s: "0" if s == "exempt_interest" else "100" for s in STREAMS}


def _defaults() -> dict[str, str]:
    v = {
        "start_year": "2027",
        "years": "30",
        "round_to": "100",
        "people": "2",
        "auto": "1",
        "taxable_minimum": "50000",
        "wo_custom": "0",
        **dict.fromkeys(WO_KEYS, ""),
        "parity": "0",
        "exclude_taxes": "0",
        "medicare": "1",
        "magi_2": "0",
        "magi_1": "0",
        "part_d": "0",
        "base_premiums": "0",
        "part_d_premium": "0",
        "irmaa_in_expenses": "1",
        "aca": "0",
        "aca_bench1": "9000",
        "aca_bench2": "9000",
        "aca_growth": "5",
        "aca_expenses": "1",
        "p1_birth": "1962",
        "p1_birth_month": "",
        "p1_death": "95",
        "p2_birth": "1964",
        "p2_birth_month": "",
        "p2_death": "95",
        "taxable_balance": "400000",
        "taxable_basis": "",
        "taxable_return": "4",
        "qualified_share": "80",
        "p1_ira": "900000",
        "p1_ira_return": "5",
        "p1_roth": "150000",
        "p1_roth_return": "5",
        "p2_ira": "450000",
        "p2_ira_return": "5",
        "p2_roth": "100000",
        "p2_roth_return": "5",
        "living_expenses": "90000",
        "inflation": "2.5",
        "state_rate": "4",
        "state_name": "State",
        "state_method": "flat",
        "state_base": "agi",
        "state_same": "1",
        "state_deduction": "standard",
        "state_std": "0",
        "state_exempt": "0",
        "state_escalation": "",
        "itemized": "0",
        "itemized_change": "0",
        "itemized_end": "",
        "fed_index": "",
        "ss_tax_ends": "",
        "single_year": "",
        "ss_case": "primary",
        "ss_spousal": "0",
        "ssp1_pia": "3000",
        "ssp1_age": "67y 0m",
        "ssp2_pia": "2000",
        "ssp2_age": "67y 0m",
        "ssp_cut": "",
        "ssp_cut_year": "",
        "ssa1_pia": "3000",
        "ssa1_age": "67y 0m",
        "ssa2_pia": "2000",
        "ssa2_age": "67y 0m",
        "ssa_cut": "21",
        "ssa_cut_year": "2033",
        "conv_mode": "entered",
        "conv_source": "p1_ira",
        "conv_target": "p1_roth",
        "conv_balance": "0",
        "conv_return": "5",
        "conv_amount": "40000",
        "conv_change": "0",
        "conv_from": "65",
        "conv_to": "74",
        "fill": "0",
        "fill_kind": "bracket",
        "fill_bracket": "22",
        "fill_irmaa": "0",
        "fill_aca": "400",
        "fill_agi": "100000",
        "fill_change": "0",
        "fill_from": "65",
        "fill_to": "74",
        **{f"{pre}_{k}": d for pre in FILL_PRE[1:] for k, d in FILL_SLOT.items()},
        "discount_rate": "3",
        "heirs_rate": "20",
        "heirs_divisor": "14.8",
        "heirs_pattern": "even",
        "heirs_discount": "",
        "heirs_age": "50",
    }
    for slug, _, _ in ACCOUNT_SLOTS:
        v[f"{slug}_owner"] = slug[1]
        v.update({f"ctb_{slug}_amount": "", f"ctb_{slug}_change": "0", f"ctb_{slug}_start": "", f"ctb_{slug}_end": ""})
    for tag in ("p", "a"):
        for i in (
            1,
            2,
        ):  # per person: COLA (blank: inflation), FRA in months (blank: from the birth year), extra benefit
            v.update({f"ss{tag}{i}_{f}": "0" if f == "extra" else "" for f in SS_FIELDS})
            v.update({f"ss{tag}{i}_pia_y": "", f"ss{tag}{i}_current_y": ""})  # the exact yearly amount behind the monthly one, if any
    for k in (1, 2):
        v.update(
            {
                f"inh{k}_on": "1",
                f"inh{k}_balance": "0",
                f"inh{k}_owner": "1",
                f"inh{k}_rate": "5",
                f"inh{k}_year": "2024",
                f"inh{k}_rule": "ten_year",
            }
        )
        v.update({f"inh{k}_first": ""} | {f"inh{k}_s{j}": "" for j in range(1, 11)})  # blank: the default age and schedule
    for i in range(1, STEP_SLOTS + 1):
        v.update({f"step{i}_age": "", f"step{i}_pct": ""})
    for i in range(1, TEMP_SLOTS + 1):
        v.update({f"temp{i}_amount": "", f"temp{i}_start": "", f"temp{i}_end": ""})
    for pre in ("xadj", "aadj"):
        v.update({f"{pre}{i}_{f}": "" for i in range(1, ADJ_SLOTS + 1) for f in ("year", "amount")})
    v.update({f"fx{i}_{f}": "" for i in range(1, FX_SLOTS + 1) for f in ("year", "amount")})
    v.update({f"acae{i}_{f}": "1" if f == "person" else "" for i in range(1, ACAE_SLOTS + 1) for f in ("year", "person", "amount")})
    v.update({f"hr_{slug}": "" for slug, _, _ in MIX_ROWS})  # heirs' return per account; blank: its final-year rate
    v.update({k: "" for k in ("law_year", *LAW_FIGURES)})  # blank: no change in tax law
    for pre in ("sb", "sm"):  # state brackets, single and joint; the first bound is always 0
        v.update({f"{pre}{i}_lo": "0" if i == 1 else "" for i in range(1, BRACKET_ROWS + 1)})
        v.update({f"{pre}{i}_rate": "" for i in range(1, BRACKET_ROWS + 1)})
    v.update({f"state_inc_{s}": x for s, x in SHARE_DEFAULT.items()})
    v.update({f"m_{k}": x for k, x in v.items() if k.startswith(("state_", "sb", "sm"))})  # the second state starts as a copy of the first
    v["state_move_year"] = ""  # blank: no move
    v["m_state_name"] = "State 2"  # names are not editable; a scenario opened with others (A, B) keeps them
    for slot in SLOTS:
        v.update({f"{slot}_amount": "0", f"{slot}_change": "0", f"{slot}_start": "", f"{slot}_end": ""})
    v["pension1_amount"], v["pension1_start"] = "18000", "65"
    for slot, owner in (("pension1", "1"), ("pension2", "2"), ("other1", "1"), ("other2", "2")):
        v[f"{slot}_owner"] = owner
    v.update({f"conv_{y}": "40000" for y in range(2027, 2037)})  # ages 65-74 of person 1
    v.update(  # SPEC 4.2-4.4; method "a" builds no class inputs, so these only seed the table when the user switches to "c"
        ret_method="a",
        rebal="o",
        cr_stocks="7",
        cr_bonds="3",
        cr_te="2.5",
        cr_mm="1.5",
        stock_target="60",
        change_age="",
        stock_target_after="60",
        te_share="0",
        undist_share="0",
    )
    for slug, _, _, count in WD_ROWS:  # a blank amount, start and end age leave the slot out
        for i in range(1, count + 1):
            v.update({f"wd_{slug}_{i}_amount": "", f"wd_{slug}_{i}_change": "0", f"wd_{slug}_{i}_start": "", f"wd_{slug}_{i}_end": ""})
            if slug in BASE_ADJ_SLUGS:
                v[f"wd_{slug}_{i}_badj"] = ""
    for i in range(1, QCD_SLOTS + 1):
        v.update({f"qcd{i}_on": "1", f"qcd{i}_source": "p1_ira", f"qcd{i}_start": "", f"qcd{i}_amount": "", f"qcd{i}_years": ""})
    v.update(p1_qcd_offset="0", p2_qcd_offset="0", p1_rmd_age="", p2_rmd_age="", p1_ira_spouse="0", p2_ira_spouse="0")
    for i in range(1, EVENT_SLOTS + 1):
        v.update(
            {
                f"ev{i}_on": "1",
                f"ev{i}_age": "",
                f"ev{i}_person": "1",
                f"ev{i}_in": "0",
                f"ev{i}_out": "0",
                f"ev{i}_ltcg": "0",
                f"ev{i}_label": "",
            }
        )
    v.update(  # SPEC 5.3: these only seed the section until the user turns the annuity on
        spia="0",
        spia_annuitant="1",
        spia_price="200000",
        spia_funding="taxable",
        spia_purchase_age="70",
        spia_start_age="70",
        spia_income="14000",
        spia_end_age="",
        spia_cola="0",
        spia_exclusion="0",
        spia_survivor="0",
    )
    for pre in ("mx", "m2"):
        for slug, _, _ in MIX_ROWS:
            v.update({f"{pre}_{slug}_stocks": "60", f"{pre}_{slug}_bonds": "30" if slug == "tx" else "40"})
        v[f"{pre}_tx_te"] = "0"
    return v


DEFAULTS = _defaults()
EXAMPLE = {  # the shipped example: large IRAs and Social Security at 70, so ten years of conversions come out clearly ahead
    **DEFAULTS,
    "taxable_balance": "600000",
    "p1_ira": "1600000",
    "p2_ira": "800000",
    "ssp1_age": "70y 0m",
    "ssp2_age": "70y 0m",
    "ssa1_age": "70y 0m",
    "ssa2_age": "70y 0m",
    "conv_amount": "100000",
    **{f"conv_{y}": "100000" for y in range(2027, 2037)},
}
CHECKBOXES = (
    "auto",
    "wo_custom",
    "p1_ira_spouse",
    "p2_ira_spouse",
    "parity",
    "medicare",
    "ss_spousal",
    "exclude_taxes",
    "part_d",
    "base_premiums",
    "irmaa_in_expenses",
    "aca",
    "aca_expenses",
    "fill",
    "spia",
    "state_same",
    "m_state_same",
    "inh1_on",
    "inh2_on",
    *(f"qcd{i}_on" for i in range(1, QCD_SLOTS + 1)),
    *(f"ev{i}_on" for i in range(1, EVENT_SLOTS + 1)),
)
FILL_KINDS = ("bracket", "irmaa", "aca", "agi")
FILL_CHOICES = ("none", *FILL_KINDS)
FILL_RATES = ("10", "12", "22", "24", "32", "35")  # an ordinary rate with a top (SPEC 7.6.1: the top rate is refused)
CONV_KEYS = (
    "conv_mode",
    "conv_source",
    "conv_target",
    "conv_balance",
    "conv_return",
    "conv_amount",
    "conv_change",
    "conv_from",
    "conv_to",
)  # the Roth conversions tab owns these
CHOICES = {
    "people": ("1", "2"),
    "ret_method": ("a", "c"),
    "rebal": ("o", "t-r", "r-t"),
    "ss_case": ("primary", "alternate", "none"),
    "p1_birth_month": ("", *map(str, range(1, 13))),  # blank: January
    "p2_birth_month": ("", *map(str, range(1, 13))),
    "state_method": ("none", "flat", "brackets"),
    "state_base": ("agi", "taxable"),
    "state_deduction": ("standard", "itemized"),
    "state_inc_ss": ("100", "0"),
    "conv_mode": ("entered", "schedule", "none"),
    "conv_source": ("p1_ira", "p2_ira"),
    "conv_target": ("p1_roth", "p2_roth", "conv"),
    **{k: ("", *WO_NAMES) for k in WO_KEYS},
    **{f"{slug}_owner": ("1", "2") for slug, _, _ in ACCOUNT_SLOTS},
    **{f"{pre}_kind": FILL_CHOICES for pre in FILL_PRE},
    **{f"{pre}_bracket": FILL_RATES for pre in FILL_PRE},
    **{f"{pre}_irmaa": ("0", "1", "2", "3", "4") for pre in FILL_PRE},
    "heirs_pattern": ("even", "rmd"),
    "inh1_owner": ("1", "2"),
    "inh2_owner": ("1", "2"),
    "inh1_rule": ("ten_year", "stretch"),
    "inh2_rule": ("ten_year", "stretch"),
    **{f"{s}_owner": ("1", "2") for s in SLOTS[:4]},
    "spia_annuitant": ("1", "2"),
    "spia_funding": ("taxable", "ira", "roth"),
    **{f"qcd{i}_source": tuple(s for s, _, _ in QCD_SOURCES) for i in range(1, QCD_SLOTS + 1)},
    **{f"ev{i}_person": ("1", "2") for i in range(1, EVENT_SLOTS + 1)},
}
CHOICES.update({f"m_{k}": c for k, c in CHOICES.items() if k.startswith("state_")})
CHOICES["m_state_method"] = ("flat", "brackets")  # a move needs a state to move to


PERSON2 = {  # person 2 as a one-person scenario reopens: blank, not the example couple's values
    "p2_birth": "",
    "p2_birth_month": "",
    "p2_death": "",
    "single_year": "",
    "p2_ira": "0",
    "p2_roth": "0",
    "ssp2_pia": "0",
    "ssa2_pia": "0",
    "earned2_amount": "0",
    "ss_spousal": "0",
}


def rows(v: dict[str, str], pre: str) -> int:
    """How many rows of a numbered table to show and read: the starting rows, or more where `v` has them."""
    return max([ROWS[pre][1]] + [int(m[2]) for k in v if (m := ROW_KEY.fullmatch(k)) and m[1] == pre])


def add_row(v: dict[str, str], pre: str) -> str | None:
    """Give the table one more blank row (kept in `v`); the first key of the new row, or None at MAX_ROWS."""
    n = rows(v, pre) + 1
    if n > MAX_ROWS:
        return None
    v.update({f"{pre}{n}_{f}": ROW_BLANK.get(f, "") for f in ROWS[pre][0]})
    return f"{pre}{n}_{ROWS[pre][0][0]}"


def remove_row(v: dict[str, str], pre: str, i: int) -> bool:
    """Delete row `i` of a numbered table and move the later rows up. The last row goes, unless the table is at its starting
    rows, when it is cleared instead. False if there is no such row. A bracket table's first bound stays 0."""
    n, fields = rows(v, pre), ROWS[pre][0]
    if not 1 <= i <= n:
        return False
    for j in range(i, n):
        v.update({f"{pre}{j}_{f}": v[f"{pre}{j + 1}_{f}"] for f in fields})
    for f in fields:
        if n > ROWS[pre][1]:
            del v[f"{pre}{n}_{f}"]
        else:
            v[f"{pre}{n}_{f}"] = ROW_BLANK.get(f, "")
    if f"{pre}1_lo" in v:
        v[f"{pre}1_lo"] = "0"
    return True


def removable(v: dict[str, str], pre: str, i: int) -> bool:
    """Whether Remove would change row `i`: a row past the starting rows goes; otherwise only when it or a later row has a value."""
    n = rows(v, pre)
    return n > ROWS[pre][1] or any(
        v.get(f"{pre}{j}_{f}", "") not in ("", ROW_BLANK.get(f, "")) for j in range(i, n + 1) for f in ROWS[pre][0] if (j, f) != (1, "lo")
    )


def accepts(key: str) -> bool:
    m = ROW_KEY.fullmatch(key)
    return (
        key in DEFAULTS
        or bool(CONV_YEAR.fullmatch(key))
        or bool(m and m[1] in ROWS and m[3] in ROWS[m[1]][0] and 0 < int(m[2]) <= MAX_ROWS)
    )


def conv_accounts(v: dict[str, str]) -> tuple[str, str]:
    """The conversion's source and target account names as the Roth conversions tab sets them."""
    return SLOT_NAME[v["conv_source"]], SLOT_NAME[v["conv_target"]]


def add_limit(v: dict[str, str]) -> str | None:
    """SPEC 7.6.2: turn the first empty slot after the limits in use into a limit (a 22% bracket to start with); its Limit key, or None
    when all three are in use or there is no first limit."""
    if v["fill_kind"] == "none" or v["fill"] != "1":
        return None
    pre = next((p for p in FILL_PRE[1:] if v[f"{p}_kind"] == "none"), None)
    if pre is None:
        return None
    v.update({f"{pre}_{k}": d for k, d in FILL_SLOT.items()} | {f"{pre}_kind": "bracket"})
    return f"{pre}_kind"


def remove_limit(v: dict[str, str], n: int) -> bool:
    """SPEC 7.6.2: remove limit `n` (1 to 3) from the values, shifting the later ones up so no gap is left; the last becomes None with its
    defaults. Removing the only limit is the Limit select's None. False if there is no such slot."""
    if n not in (1, 2, 3):
        return False
    if n == 1 and v["fill2_kind"] == "none":
        v["fill"] = "0"
        return True
    if n == 1:  # limit 2 becomes the first, which is on
        v["fill"] = "1"
    for i in range(n - 1, 2):
        v.update({f"{FILL_PRE[i]}_{k}": v[f"{FILL_PRE[i + 1]}_{k}"] for k in FILL_SLOT})
    v.update({f"fill3_{k}": d for k, d in FILL_SLOT.items()})
    return True


def is_conv_key(key: str) -> bool:
    """An input of the Roth conversions tab: its messages show there, not in Setup."""
    return bool(CONV_YEAR.fullmatch(key)) or key in CONV_KEYS or key.startswith("fill")


def clean(key: str, text: str) -> str:
    """A submitted value, kept only if it could be one: checkboxes and choices are snapped to their options."""
    text = text.strip()[: LABEL_MAX if key.endswith("_label") else 40]
    if (m := ROW_KEY.fullmatch(key)) and m[1] in ROWS:
        key = f"{m[1]}1_{m[3]}"  # a row past the first is checked as the first is
    if key in CHECKBOXES:
        return "1" if text == "1" else "0"
    if key in CHOICES and text not in CHOICES[key]:
        return DEFAULTS[key]
    return text


@dataclass
class Built:
    scenario: Scenario | None = None
    settings: Settings | None = None
    cmp: Comparison | None = None  # the plan against its baseline, computed once to be sure the engine accepts it
    errors: dict[str, str] = field(default_factory=dict)  # input key -> message
    problem: str | None = None  # the engine refused a combination the fields cannot be blamed for


class _Parse:
    def __init__(self, v):
        self.v, self.err = v, {}

    def _fail(self, k, msg):
        self.err.setdefault(k, msg)

    def dec(self, k, lo=D(0), hi=BIG):
        text = re.sub(r"[,$%\s]", "", self.v.get(k, ""))
        if text == "":
            return self._fail(k, "Enter a number")
        try:
            d = D(text)
        except InvalidOperation:
            return self._fail(k, "Enter a number")
        if not d.is_finite() or not lo <= d <= hi:
            return self._fail(k, f"Enter a number from {lo:,.0f} to {hi:,.0f}" if hi < BIG else f"Enter a number of at least {lo:,.0f}")
        return d

    def opt(self, k, lo=D(0), hi=BIG):
        """Blank = None."""
        return None if self.v.get(k, "").strip() == "" else self.dec(k, lo, hi)

    def whole(self, k, lo, hi, blank_ok=False):
        d = self.opt(k, D(lo), D(hi)) if blank_ok else self.dec(k, D(lo), D(hi))
        if d is not None and d != d.to_integral_value():
            return self._fail(k, "Enter a whole number")
        return None if d is None else int(d)

    def age_months(self, k, lo=744, hi=804):
        """An age as whole months, `lo` to `hi` (default the full retirement age, 62 to 67; a claiming age is 62 to 70).
        Blank = None. One number up to 70 is years ("67",
        "66.5"); one from 744 is months, as saved files and RPM have it ("798"); two numbers are years then months, whatever
        is between them ("66y 6m", "66 6", "66:6")."""
        text = self.v.get(k, "").strip()
        if not text:
            return None
        nums = re.findall(r"\d+(?:\.\d+)?", text)
        try:
            if len(nums) == 1 and D(nums[0]) >= 744:
                months = D(nums[0])
            elif len(nums) == 1 and re.fullmatch(r"\s*\d+(?:\.\d+)?\s*(y|yrs?|years?)?\s*", text, re.I):
                months = D(nums[0]) * 12
            elif len(nums) == 2 and "." not in text and int(nums[1]) < 12:
                months = D(int(nums[0]) * 12 + int(nums[1]))
            else:
                raise ValueError
        except ValueError:
            return self._fail(k, "Enter years and months, such as 66y 6m")
        if months != months.to_integral_value() or not lo <= months <= hi:
            return self._fail(k, f"Enter an age from {lo // 12}y 0m to {hi // 12}y 0m, in whole months")
        return int(months)

    def pct(self, k, lo=-50, hi=100, blank_ok=False):
        d = self.opt(k, D(lo), D(hi)) if blank_ok else self.dec(k, D(lo), D(hi))
        return None if d is None else d.quantize(D("0.01"), ROUND_HALF_UP) / 100  # percentages are stored to 2 decimals (12.345 -> 12.35 %)


MAX_AGE = 999  # ages and spans: the engine sets no ceiling; with births from 1900 and 40-year plans no real value comes near


def _mix(p: _Parse, pre: str, slug: str) -> Mix | None:
    k = f"{pre}_{slug}_"
    s, b = p.pct(k + "stocks", 0, 100), p.pct(k + "bonds", 0, 100)
    te = p.pct(k + "te", 0, 100) if slug == "tx" else D(0)
    if s is None or b is None or te is None:
        return None
    if s + b + te > 1:
        return p._fail(k + "stocks", "Stocks, bonds, and tax-exempt bonds add up to more than 100%")
    return Mix(s, b, te)


def _allocation(p: _Parse, v: dict[str, str], names: set[str]) -> Allocation | None:
    """SPEC 4.2-4.4 inputs. The engine's rules are checked here first so each breach names its field.
    Method a ignores the class inputs (they are hidden then, so an error in them must not block the plan)."""
    te, undist = p.pct("te_share", 0, 100), p.pct("undist_share", 0, 100)  # always parsed: the engine keeps them under method c too
    if v["ret_method"] == "a":
        return Allocation(tax_exempt_share=te, undistributed_share=undist) if not p.err and (te or undist) else None
    rows = [name for _, name, _ in MIX_ROWS if name == "taxable" or name in names]
    mixes = lambda pre: {name: _mix(p, pre, slug) for slug, name, _ in MIX_ROWS if name in rows}
    need = "Enter the share of the portfolio to hold in stocks"
    returns = [p.pct(f"cr_{k}", -50, 100) for k in ("stocks", "bonds", "te", "mm")]
    mode = v["rebal"]
    target = p.pct("stock_target", 0, 100, blank_ok=True)
    if mode != "o" and target is None:
        p._fail("stock_target", need)
    first = mixes("mx")
    glide = v["change_age"].strip() != ""
    age = p.whole("change_age", 0, 120, blank_ok=True)
    after = target_after = None
    if glide:
        after = mixes("m2")
        target_after = p.pct("stock_target_after", 0, 100, blank_ok=True)
        if mode != "o" and target_after is None:
            p._fail("stock_target_after", need)
    if p.err:
        return None
    try:
        return Allocation("c", mode, ClassReturns(*returns), first, target, age, after, target_after, te, undist)
    except ValueError:  # a rule the checks above missed
        p._fail("ret_method", "The engine rejected this allocation")


def _fill(p: _Parse, v: dict[str, str], law: LawChange | None, pre: str = "fill") -> Fill | None:
    """SPEC 7.6.1 inputs of the limit whose keys start `pre` (7.6.2). Only the chosen kind's fields are read: the others are hidden, so a
    bad one must not block the plan."""
    kind = v[f"{pre}_kind"]
    if kind == "irmaa" and v["medicare"] != "1":
        return p._fail(f"{pre}_kind", "This target needs Model Medicare IRMAA surcharges (Setup, Health insurance, From 65)")
    value = {
        "bracket": lambda: D(v[f"{pre}_bracket"]) / 100,
        "irmaa": lambda: D(v[f"{pre}_irmaa"]),
        "aca": lambda: p.pct(f"{pre}_aca", 1, 1000),
        "agi": lambda: p.dec(f"{pre}_agi"),
    }[kind]()
    if (
        kind == "bracket" and value is not None and law and law.rates and value not in law.rates[:-1]
    ):  # the engine wants a top in every plan year
        p._fail(
            f"{pre}_bracket",
            f"Change in tax law ({law.year}) has no {value * 100:.0f}% bracket with a top. Pick a rate in its new rates, or change them",
        )
    change = p.pct(f"{pre}_change", -50, 50) if kind == "agi" else D(0)
    a, b = p.whole(f"{pre}_from", 0, 120, blank_ok=True), p.whole(f"{pre}_to", 0, 120, blank_ok=True)
    if b is not None and b < (a or 0):
        p._fail(f"{pre}_to", "Ends before it starts")
    if value is None or change is None or p.err:
        return None
    return Fill(kind, value, a or 0, b, change)


def _zero(text: str) -> bool:
    s = re.sub(r"[,$%\s]", "", text)
    try:
        return s == "" or D(s) == 0
    except InvalidOperation:
        return False


def _off(v: dict[str, str]) -> set[str]:
    """The inherited IRA slots switched off (SPEC 7.4). An empty slot (balance 0 or blank) is never off: the box does not change its messages."""

    def empty(k):
        try:
            return not D(re.sub(r"[,$\s]", "", v[f"inh{k}_balance"]) or 0)
        except InvalidOperation:
            return False

    return {f"Inherited {k}" for k in (1, 2) if v[f"inh{k}_on"] != "1" and not empty(k)}


def _withdrawals(p: _Parse, v: dict[str, str], n: int, names: set[str]) -> dict[str, tuple[Withdrawal, ...]]:
    """SPEC 7.2 inputs. A slot with no amount, start or end age is left out; the first of two is filled before the second,
    because the conversion falls between them (3.1) and the engine numbers them in order. Person 2's rows are hidden in a one-person plan."""
    out = {}
    for slug, name, _, count in WD_ROWS:
        row, gap = [], False
        for i in range(1, count + 1):
            k = f"wd_{slug}_{i}_"
            if all(v[k + f].strip() == "" for f in ("amount", "start", "end")):
                gap = True
                continue
            if name in SLOT_NAME.values() and name not in names:
                break  # the slot's owner is not in the plan: its rows are not read
            if name not in names:
                p._fail(k + "amount", "This inherited IRA has no balance")
            elif gap:
                p._fail(k + "amount", "Fill in the first withdrawal before the second")
            amount, change = p.dec(k + "amount"), p.pct(k + "change", -50, 50)
            a, b = p.whole(k + "start", 0, MAX_AGE, blank_ok=True), p.whole(k + "end", 0, MAX_AGE, blank_ok=True)
            if b is not None and b < (a or 0):
                p._fail(k + "end", "Ends before it starts")
            elif amount is not None and change is not None:
                row.append(Withdrawal(amount, change, a or 0, b))
        if row:
            out[name] = tuple(row)
    return out


def _base_adjust(p: _Parse, v: dict[str, str], names: set[str]) -> tuple[tuple[str, int, Decimal], ...]:
    """SPEC 9.1 baseline-only amounts, one per scheduled withdrawal of a traditional IRA: blank = none, may be negative. An IRA whose
    owner is not in the plan is not read. A slot's withdrawal index counts the filled slots before it, as in `_withdrawals`; a slot with
    an error of its own is skipped (the form is refused anyway)."""
    out = []
    for slug, name, _, count in WD_ROWS:
        if slug not in BASE_ADJ_SLUGS or name not in names:
            continue
        index = 0
        for i in range(1, count + 1):
            k = f"wd_{slug}_{i}_"
            filled = any(v[k + f].strip() for f in ("amount", "start", "end"))
            if v[k + "badj"].strip() and not any(e.startswith(k) for e in p.err):
                amount = p.dec(k + "badj", -BIG)
                if not filled:
                    p._fail(k + "badj", "This IRA has no such withdrawal")
                elif amount is not None:
                    out.append((name, index, amount))
            index += filled
    return tuple(out)


def _qcds(p: _Parse, v: dict[str, str], names: set[str]) -> tuple[Qcd, ...]:
    """SPEC 7.5 streams. A slot with no amount, age or years is left out. A switched-off stream is checked like an on one."""
    out = []
    by_slug = {slug: (name, label) for slug, name, label in QCD_SOURCES}
    for i in range(1, QCD_SLOTS + 1):
        k = f"qcd{i}_"
        if all(v[k + f].strip() == "" for f in ("amount", "start", "years")):
            continue
        name, label = by_slug[v[k + "source"]]
        amount, start, years = p.dec(k + "amount"), p.whole(k + "start", 0, MAX_AGE), p.whole(k + "years", 1, MAX_AGE)
        if name in _off(v):
            p._fail(k + "source", f"{name.replace('Inherited ', 'Inherited IRA ')} is switched off")
        elif name not in names:
            p._fail(k + "source", f"{name} is not in the plan" if name in SLOT_NAME.values() else "This inherited IRA has no balance")
        elif None not in (amount, start, years):
            out.append(Qcd(name, start, amount, years, v[k + "on"] == "1"))
    return tuple(out)


def _events(p: _Parse, v: dict[str, str], n: int) -> tuple[Event, ...]:
    """SPEC 5.4 events. A row with no age, label or amounts is left out; once it has any, the age is needed."""
    out = []
    for i in range(1, rows(v, "ev") + 1):
        k = f"ev{i}_"
        get = lambda f: clean(k + f, v.get(k + f, ROW_BLANK.get(f, "")))  # an added row may arrive with only some fields
        if get("age") == "" and get("label") == "" and all(_zero(get(f)) for f in ("in", "out", "ltcg")):
            continue
        age = p.whole(k + "age", 0, MAX_AGE)
        amounts = [p.opt(k + f) or D(0) for f in ("in", "out", "ltcg")]
        if int(get("person")) > n:
            p._fail(k + "person", "Person 2 is not in the plan")
        if len(v.get(k + "label", "")) > LABEL_MAX:
            p._fail(k + "label", f"Use {LABEL_MAX} characters or fewer")
        if age is not None:
            out.append(Event(age, int(get("person")) - 1, *amounts, v.get(k + "label", ""), get("on") == "1"))
    return tuple(out)


def _spia(p: _Parse, v: dict[str, str], n: int, accounts: list[Account]) -> Spia | None:
    """SPEC 5.3 inputs, read only while the annuity is on. The exclusion ratio is taxable-funded only, so it is hidden (and not read) otherwise."""
    if v["spia"] != "1":
        return None
    who, funding = int(v["spia_annuitant"]), v["spia_funding"]
    if who > n:
        p._fail("spia_annuitant", "Person 2 is not in the plan")
    slots = {name for _, name, _ in ACCOUNT_SLOTS}
    fund = next((a.name for a in accounts if a.name in slots and a.kind == funding and a.owner == who - 1), None)
    if funding != "taxable" and fund is None and who <= n:
        p._fail("spia_funding", f"The annuitant has no {'IRA' if funding == 'ira' else 'Roth'} in the plan")
    price = p.dec("spia_price")
    if price == 0:
        p._fail("spia_price", "Enter a price above 0")
    buy, start = p.whole("spia_purchase_age", 0, MAX_AGE), p.whole("spia_start_age", 0, MAX_AGE)
    end = p.whole("spia_end_age", 0, MAX_AGE, blank_ok=True)
    income, cola = p.dec("spia_income"), p.pct("spia_cola", -50, 100)
    share = p.pct("spia_exclusion", 0, 100) if funding == "taxable" else D(0)
    survivor = p.pct("spia_survivor", 0, 100)
    if None not in (buy, start) and start < buy:
        p._fail("spia_start_age", "Starts before the purchase age")
    if None not in (start, end) and end < start:
        p._fail("spia_end_age", "Ends before it starts")
    if p.err:
        return None
    return Spia(
        price,
        "taxable" if funding == "taxable" else fund,
        buy,
        start,
        income,
        end,
        cola,
        share,
        who - 1,
        survivor,
    )


def _rows(v: dict[str, str], fields: tuple[str, ...], prefix: str):
    """The used rows of a table of numbered slots: (index, key prefix) of each row with any field filled."""
    for i in range(1, rows(v, prefix) + 1):
        k = f"{prefix}{i}_"
        if any(v.get(k + f, "").strip() for f in fields):
            yield i, k


def _steps(p: _Parse, v: dict[str, str]) -> tuple[tuple[int, Decimal], ...]:
    """SPEC 6 expense steps: the first-person age and the permanent change. A row with neither is left out."""
    out = []
    for _, k in _rows(v, ("age", "pct"), "step"):
        age, pct = p.whole(k + "age", 0, MAX_AGE), p.pct(k + "pct", -99, 1000)
        if None not in (age, pct):
            out.append((age, pct))
    return tuple(out)


def _temps(p: _Parse, v: dict[str, str]) -> tuple[Expense, ...]:
    """SPEC 6 temporary expenses: an amount a year over a range of years. A row with nothing in it is left out."""
    out = []
    for _, k in _rows(v, ("amount", "start", "end"), "temp"):
        amount, a, b = p.dec(k + "amount"), p.whole(k + "start", 1900, 2200), p.whole(k + "end", 1900, 2200)
        if None not in (a, b) and b < a:
            p._fail(k + "end", "Ends before it starts")
        elif None not in (amount, a, b):
            out.append(Expense(amount, a, b))
    return tuple(out)


def _adjustments(p: _Parse, v: dict[str, str], pre: str) -> tuple[tuple[int, Decimal], ...]:
    """SPEC 6 and 8 step 1 one-off adjustments: (year, amount), the amount may be negative, one row per year, kept in the order entered."""
    out = []
    for _, k in _rows(v, ("year", "amount"), pre):
        year, amount = p.whole(k + "year", 1900, 2200), p.dec(k + "amount", -BIG)
        if year is not None and year in (y for y, _ in out):
            p._fail(k + "year", "One adjustment a year")
        elif None not in (year, amount):
            out.append((year, amount))
    return tuple(out)


def _foreign_income(p: _Parse, v: dict[str, str]) -> tuple[tuple[int, Decimal], ...]:
    """SPEC 6.1 excluded foreign income: (year, amount) added to Medicare MAGI, one row per year; a row with neither is left out."""
    out = []
    for _, k in _rows(v, ("year", "amount"), "fx"):
        year, amount = p.whole(k + "year", 1900, 2200), p.dec(k + "amount")
        if year is not None and year in (y for y, _ in out):
            p._fail(k + "year", "One amount a year")
        elif None not in (year, amount):
            out.append((year, amount))
    return tuple(out)


def _aca_entered(p: _Parse, v: dict[str, str], n: int) -> tuple[tuple[int, int, Decimal], ...]:
    """SPEC 6.2 entered benchmarks: (year, person, annual amount), one row per year and person; a row with no year or amount is left out."""
    out = []
    for _, k in _rows(v, ("year", "amount"), "acae"):
        year, who, amount = p.whole(k + "year", 1900, 2200), p.whole(k + "person", 1, 2), p.dec(k + "amount")
        if who is not None and who > n:
            p._fail(k + "person", "Person 2 is not in the plan")
        elif year is not None and who is not None and (year, who - 1) in [(y, i) for y, i, _ in out]:
            p._fail(k + "year", "One amount a year for each person")
        elif None not in (year, who, amount):
            out.append((year, who - 1, amount))
    return tuple(out)


def _heirs_returns(p: _Parse, v: dict[str, str], names: set[str]) -> tuple[tuple[str, Decimal], ...]:
    """SPEC 9.3 heirs' returns: one optional rate per account, blank for its final-year rate. Every filled cell is checked; an account
    that is not in the plan keeps no entry (the engine refuses one)."""
    out = []
    for slug, name, _ in MIX_ROWS:
        if v[f"hr_{slug}"].strip() and (rate := p.pct(f"hr_{slug}")) is not None and (name == "taxable" or name in names):
            out.append((name, rate))
    return tuple(out)


def _law_change(p: _Parse, v: dict[str, str], start: int | None, years: int | None) -> LawChange | None:
    """SPEC 8 step 6: the year and the figures it replaces; blank figures keep the reference ones. The rates are all seven or none,
    and so are a status's six bracket tops (the engine needs the whole ladder). Blank year and figures: no change."""

    def group(keys, parse):
        have = [bool(v[k].strip()) for k in keys]
        parsed = [parse(k) if h else None for k, h in zip(keys, have)]  # every supplied value is checked, wherever its group stands
        if any(have) and not all(have):
            p._fail(keys[have.index(False)], f"Enter all {len(keys)}, or none")  # once, on the first blank cell
        return tuple(parsed) if all(have) else ()

    rates = group(LAW_RATES, lambda k: p.pct(k, 0, D("99.99")))
    tops = {st: group(ks, lambda k: p.dec(k, D(1))) for st, ks in LAW_TOPS.items()}
    for st, ks in LAW_TOPS.items():
        for k, lo, hi in zip(ks[1:], tops[st], tops[st][1:]):
            if lo is not None and hi is not None and hi <= lo:
                p._fail(k, "Enter more than the bracket before")
    std = {st: p.opt(f"law_std_{st}") for st in "sm"}
    year = p.whole("law_year", 1900, 2200, blank_ok=True)
    if not any(v[k].strip() for k in LAW_FIGURES):
        return None if year is None else p._fail("law_year", "Enter the figures that change, or clear the year")
    if year is None:
        return p._fail("law_year", "Enter the year the change starts")
    if start and years and not start <= year < start + years:
        return p._fail("law_year", f"Enter a year from {start} to {start + years - 1}")
    if not p.err:
        return LawChange(year, rates, tops["s"], tops["m"], std["s"], std["m"])


def _contribution(p: _Parse, v: dict[str, str], slug: str) -> Contribution | None:
    """SPEC 7.1: one contribution per IRA or Roth; blank amount, start and end age leave it out."""
    k = f"ctb_{slug}_"
    if all(v[k + f].strip() == "" for f in ("amount", "start", "end")):
        return None
    amount, change = p.dec(k + "amount"), p.pct(k + "change", -50, 50)
    a, b = p.whole(k + "start", 0, MAX_AGE, blank_ok=True), p.whole(k + "end", 0, MAX_AGE, blank_ok=True)
    if b is not None and b < (a or 0):
        p._fail(k + "end", "Ends before it starts")
    elif amount is not None and change is not None:
        return Contribution(amount, change, a or 0, b)


def _schedule(p: _Parse, v: dict[str, str], k: int) -> tuple[Decimal, ...]:
    """SPEC 7.4's ten-year schedule: ten shares of the year's start balance, or all blank for the default."""
    keys = [f"inh{k}_s{j}" for j in range(1, 11)]
    if all(v[x].strip() == "" for x in keys):
        return DEFAULT_SCHEDULE
    shares = [p.pct(x, 0, 100) if v[x].strip() else p._fail(x, "Enter all ten shares, or leave all blank") for x in keys]
    return DEFAULT_SCHEDULE if None in shares else tuple(shares)


def _brackets(p: _Parse, v: dict[str, str], pre: str) -> tuple[tuple[Decimal, Decimal], ...]:
    """SPEC 8.2.1 bracket table: the first bound is 0; a row with both fields blank is left out, with one filled it is an error."""
    out = []
    for i in range(1, rows(v, pre) + 1):
        k = f"{pre}{i}_"
        if i > 1 and v.get(k + "lo", "").strip() == "" and v.get(k + "rate", "").strip() == "":
            continue
        rate = p.pct(k + "rate", 0, D("99.99"))
        lo = D(0) if i == 1 else p.dec(k + "lo")
        if lo is not None and out and lo <= out[-1][0]:
            p._fail(k + "lo", "Must be above the previous row")
        if lo is not None and rate is not None:
            out.append((lo, rate))
    return tuple(out)


def _state(p: _Parse, v: dict[str, str], inflation, m: str = "") -> StateRules | None:
    """SPEC 8.2 / 8.2.1: one state; `m` is "m_" for the second. Only the chosen method's fields are read (the others are hidden)."""
    method = v[f"{m}state_method"]
    if method == "none":
        return None
    if method == "flat":
        kw = dict(flat_rate=p.pct(f"{m}state_rate", 0, 20), flat_base=v[f"{m}state_base"])
    else:
        kw = dict(brackets=_brackets(p, v, f"{m}sb"), brackets_mfj=None if v[f"{m}state_same"] == "1" else _brackets(p, v, f"{m}sm"))
    std, exempt = p.dec(f"{m}state_std"), p.dec(f"{m}state_exempt")
    escalation = p.pct(f"{m}state_escalation", -50, 100, blank_ok=True)  # blank: the plan's inflation
    shares = {s: p.pct(f"{m}state_inc_{s}", 0, 100) for s in STREAMS}
    if p.err:
        return None
    include = tuple((s, f) for s, f in shares.items() if f != (D(0) if s == "exempt_interest" else D(1)))
    try:
        return StateRules(
            v[f"{m}state_name"] or "State",
            **kw,
            deduction=v[f"{m}state_deduction"],
            standard_deduction=std,
            exemption=exempt,
            escalation=inflation if escalation is None else escalation,
            include=include,
        )
    except ValueError:
        p._fail(f"{m}state_method", "The engine rejected these state inputs")


def _states(p: _Parse, v: dict[str, str], inflation, start) -> tuple[tuple[StateRules, ...], int | None]:
    """The state or states and the move year. The second state is read only once a move year is entered."""
    first = _state(p, v, inflation)
    move = p.whole("state_move_year", 1900, 2200, blank_ok=True)
    if move is None:
        return ((first,) if first else ()), None
    if first is None and v["state_method"] == "none":
        p._fail("state_move_year", "Choose a state method for the first state before adding a move")
    elif start and move < start:
        p._fail("state_move_year", "The move is before the start year")
    second = None if p.err else _state(p, v, inflation, "m_")
    return ((first, second) if first and second else ()), move


def build(v: dict[str, str]) -> Built:
    """Values -> Scenario and Settings, or the first message for every input that is wrong."""
    p = _Parse(v)
    n = int(v["people"])
    start = p.whole("start_year", 2026, 2100)
    years = p.whole("years", 1, 40)
    round_to = p.dec("round_to", D("0.01"), D(10000))
    ppl = [(p.whole(f"p{i}_birth", 1900, 2100), p.whole(f"p{i}_death", 0, 120, blank_ok=True)) for i in (1, 2)[:n]]
    bmonths = [int(v[f"p{i}_birth_month"] or 1) for i in (1, 2)[:n]]  # blank: January
    rmd_ages = [p.whole(f"p{i}_rmd_age", 72, 120, blank_ok=True) for i in (1, 2)[:n]]  # blank: SECURE 2.0 by birth year (SPEC 7.3)
    offsets = [p.dec(f"p{i}_qcd_offset") or D(0) for i in (1, 2)[:n]]
    for i, (b, dead) in enumerate(ppl, 1):
        if start and b and b > start:
            p._fail(f"p{i}_birth", "Born after the start year")
        if start and b and dead is not None and b + dead < start:
            p._fail(f"p{i}_death", "Death age is before the start year")
    people = tuple(
        Person(b or 1960, rmd_start_age=ra, death_age=dead, qcd_offset=off, birth_month=bm)
        for ((b, dead), off, ra, bm) in zip(ppl, offsets, rmd_ages, bmonths)
    )
    single_year = p.whole("single_year", 1900, 2200, blank_ok=True) if n == 2 else None  # blank: the year after the first death
    if single_year is not None and all(b for b, _ in ppl):
        deaths = [b + dead for b, dead in ppl if b and dead is not None]
        if not deaths:
            p._fail("single_year", "Needs a death age")
        elif single_year <= min(deaths):
            p._fail("single_year", f"Must be after the first death ({min(deaths)})")
    inflation = p.pct("inflation", -10, 50)

    accounts = []
    for slug, name, kind in ACCOUNT_SLOTS:  # a slot is in the plan when its owner is (RPM: any account, either person)
        owner = int(v[f"{slug}_owner"])
        if owner <= n:
            spouse = (
                ppl[2 - owner][0] if kind == "ira" and n == 2 and v[f"{slug}_spouse"] == "1" else None
            )  # the partner's birth year (SPEC 7.3)
            accounts.append(
                Account(
                    name,
                    kind,
                    p.dec(slug) or D(0),
                    p.pct(f"{slug}_return") or D(0),
                    owner - 1,
                    contribution=_contribution(p, v, slug),
                    spouse_birth_year=spouse,
                )
            )
    law = _law_change(p, v, start, years)  # before the fill: a law change can take away the bracket a fill targets
    mode, fill_on = v["conv_mode"], v["fill"] == "1"
    years_in_plan = range(start or 2027, (start or 2027) + (years or 1))
    wds = [(y, a) for y in years_in_plan if v.get(f"cwd_{y}", "").strip() and (a := p.dec(f"cwd_{y}")) is not None]  # withdrawals: any mode
    conv_on = mode != "none" or fill_on or wds
    by_name = {a.name: a for a in accounts}
    src = by_name.get(SLOT_NAME[v["conv_source"]])
    if conv_on and v["conv_target"] == "conv" and src:  # a separate account for converted dollars (RPM's Roth Conversion)
        accounts.append(Account("Conversion Roth", "roth", p.dec("conv_balance") or D(0), p.pct("conv_return") or D(0), src.owner))
    for k in (1, 2):
        bal = p.dec(f"inh{k}_balance")
        if bal:
            owner = int(v[f"inh{k}_owner"])
            year = p.whole(f"inh{k}_year", 1900, 2100)
            if owner > n:
                p._fail(f"inh{k}_owner", "Person 2 is not in the plan")
            elif year and ppl[owner - 1][0] and year < ppl[owner - 1][0]:
                p._fail(f"inh{k}_year", "Inherited before the owner was born")
            on = v[f"inh{k}_on"] == "1"
            accounts.append(
                Account(
                    f"Inherited {k}",
                    "ira",
                    bal,
                    p.pct(f"inh{k}_rate") or D(0),
                    min(owner, n) - 1,
                    inherited=Inherited(
                        year or 2024,
                        v[f"inh{k}_rule"],
                        p.whole(f"inh{k}_first", 0, MAX_AGE, blank_ok=True),
                        _schedule(p, v, k),
                    ),
                    include=on,
                )
            )

    names = {a.name for a in accounts}
    wd = _withdrawals(p, v, n, names)
    accounts = [replace(a, withdrawals=wd[a.name]) if a.name in wd else a for a in accounts]
    base_adj = _base_adjust(p, v, names)
    qcds, events, spia = _qcds(p, v, names), _events(p, v, n), _spia(p, v, n, accounts)
    alloc = _allocation(p, v, names)

    def benefits(tag):
        out = []
        for i in (1, 2)[:n]:
            k = f"ss{tag}{i}_"
            pia = _annual(p.dec(k + "pia"), v, k + "pia")
            age = p.age_months(k + "age", 744, 840)  # blank: 67
            cola = p.pct(k + "cola", -10, 50, blank_ok=True)  # blank: the plan's inflation
            fra = p.age_months(k + "fra")  # months; blank: from the birth year
            extra = p.dec(k + "extra")
            current = _annual(p.opt(k + "current"), v, k + "current")  # blank: not started; set: the benefit already paid
            first, last = p.whole(k + "extra_from", 0, MAX_AGE, blank_ok=True), p.whole(k + "extra_to", 0, MAX_AGE, blank_ok=True)
            if None not in (first, last) and last < first:
                p._fail(k + "extra_to", "Ends before it starts")
            if extra and not (pia or current is not None):
                p._fail(k + "extra", "Needs a benefit entered")
            if pia or current is not None:
                b = ppl[i - 1][0]
                if b and b < 1943:
                    p._fail(f"ss{tag}{i}_pia", "Social Security needs a birth year of 1943 or later")
                if current is None and age and start and b and b + (age + bmonths[i - 1] - 1) // 12 < start:  # a started benefit has none
                    p._fail(f"ss{tag}{i}_age", f"Already past {age // 12}y {age % 12}m in {start}; use a later age")
                out.append(
                    SSBenefit(
                        i - 1,
                        pia,
                        *divmod(age or 804, 12),
                        fra,
                        (inflation if cola is None else cola) or D(0),
                        current=current,
                        extra=extra or D(0),
                        extra_start=first or 0,
                        extra_end=last,
                    )
                )
        return tuple(out)

    def cut(tag):
        c, y = p.pct(f"ss{tag}_cut", 0, 100, blank_ok=True), p.whole(f"ss{tag}_cut_year", 2026, 2200, blank_ok=True)
        if c and y is None:
            p._fail(f"ss{tag}_cut_year", "Enter the year the cut starts")
        return (c, y) if c and y else None

    ss, ss_cut, ss_alt, ss_alt_cut = benefits("p"), cut("p"), benefits("a"), cut("a")
    if v["ss_spousal"] == "1" and n < 2:
        p._fail("ss_spousal", "Needs two people")

    incomes = []
    for slot in SLOTS:
        amount = p.dec(f"{slot}_amount")
        if not amount:
            continue
        owner = int(v.get(f"{slot}_owner", slot[-1]))  # earned income has no owner input: earned1 is person 1's
        if owner > n:
            if f"{slot}_owner" in v:
                p._fail(f"{slot}_owner", "Person 2 is not in the plan")
            else:
                p._fail(f"{slot}_amount", "Earned income, person 2 is not in the plan: set it to 0 or choose Two people")
            continue
        s0, s1 = p.whole(f"{slot}_start", 0, 120, blank_ok=True), p.whole(f"{slot}_end", 0, 120, blank_ok=True)
        if s1 is not None and s1 < (s0 or 0):
            p._fail(f"{slot}_end", "Ends before it starts")
        incomes.append(IncomeStream(slot[:-1], amount, p.pct(f"{slot}_change", -50, 50) or D(0), s0 or 0, s1, owner - 1))

    conv = None
    if conv_on:
        tgt = by_name.get(SLOT_NAME[v["conv_target"]]) if v["conv_target"] != "conv" else src  # the conversion Roth takes src's owner
        sched, entered = None, []
        if src is None:
            p._fail("conv_source", f"{SLOT_NAME[v['conv_source']]} is not in the plan")
        elif tgt is None:
            p._fail("conv_target", f"{SLOT_NAME[v['conv_target']]} is not in the plan")
        elif tgt.owner != src.owner:
            p._fail("conv_target", f"{SLOT_NAME[v['conv_target']]} belongs to the other person: a conversion stays with the IRA's owner")
        elif v["conv_target"] != "conv" and tgt.contribution:
            p._fail(f"ctb_{v['conv_target']}_amount", f"{tgt.name} is the conversion target, which takes no contributions")
        ok = "conv_source" not in p.err and "conv_target" not in p.err
        if not ok:
            pass
        elif mode == "schedule":
            a, ch = p.dec("conv_amount"), p.pct("conv_change")
            f0, t0 = p.whole("conv_from", 0, 120), p.whole("conv_to", 0, 120, blank_ok=True)
            if t0 is not None and f0 is not None and t0 < f0:
                p._fail("conv_to", "Ends before it starts")
            if not p.err:
                sched = Schedule(a, ch, f0, t0)
        elif mode == "entered":
            for y in years_in_plan:
                a = p.dec(f"conv_{y}") if v.get(f"conv_{y}", "").strip() else None
                if a:
                    entered.append((y, a))
        fills, live = [], ok  # 7.6.2: a slot counts when the one before it does; a hidden one is not read
        for first, pre in zip((True, False, False), FILL_PRE):
            live = live and (fill_on if first else v[f"{pre}_kind"] != "none")
            if live and (f := _fill(p, v, law, pre)):
                fills.append(f)
        if not p.err:
            conv = Conversions(
                src.name, SLOT_NAME[v["conv_target"]], entered=tuple(entered), schedule=sched, withdrawals=tuple(wds), fills=tuple(fills)
            )

    states, move_year = _states(p, v, inflation, start)
    itemized, itemized_change = p.dec("itemized"), p.pct("itemized_change", -50, 100)
    itemized_end = p.whole("itemized_end", 1900, 2200, blank_ok=True)
    if start and itemized_end is not None and itemized_end < start:
        p._fail("itemized_end", "Ends before the start year")
    fed_index = p.pct("fed_index", -10, 50, blank_ok=True)  # blank: the plan's inflation
    steps, temps = _steps(p, v), _temps(p, v)
    expense_adj, agi_adj = _adjustments(p, v, "xadj"), _adjustments(p, v, "aadj")
    ss_tax_ends = p.whole("ss_tax_ends", 1900, 2200, blank_ok=True)  # blank: never
    heirs_age = p.whole("heirs_age", 0, 120)
    if v["heirs_pattern"] != "rmd":  # the age is hidden then, so a bad one must not block the plan
        p.err.pop("heirs_age", None)
    st = Settings(
        discount_rate=p.pct("discount_rate", blank_ok=True) or D(0),
        heirs_rate=p.pct("heirs_rate", 0, 100) or D(0),
        heirs_divisor=p.dec("heirs_divisor", D("0.1"), D(100)) or D("14.8"),
        heirs_pattern=v["heirs_pattern"],
        heirs_discount=p.pct("heirs_discount", -50, 100, blank_ok=True),
        heirs_age=50 if heirs_age is None else heirs_age,
        heirs_returns=_heirs_returns(p, v, names),
    )
    plain = dict(
        taxable_balance=p.dec("taxable_balance"),
        taxable_basis=p.opt("taxable_basis"),
        taxable_return=p.pct("taxable_return"),
        qualified_share=p.pct("qualified_share", 0, 100),
        living_expenses=p.dec("living_expenses"),
        taxable_minimum=p.dec("taxable_minimum"),
    )
    medicare = aca = None
    if v["aca"] == "1":  # SPEC 6.2: stands alone, with IRMAA surcharges modelled or not
        bench = tuple(p.dec(f"aca_bench{i}") for i in (1, 2)[:n])
        growth = p.pct("aca_growth", -50, 100)
        entered = _aca_entered(p, v, n)
        if not p.err:
            aca = AcaConfig(bench, growth, entered, in_expenses=v["aca_expenses"] == "1")
    if v["medicare"] == "1":  # SPEC 6: prior MAGI drives the first two years' IRMAA
        magi = (p.dec("magi_2"), p.dec("magi_1"))
        premium = p.dec("part_d_premium", D(0), D(10_000))
        foreign = _foreign_income(p, v)
        if not p.err:
            medicare = MedicareConfig(
                prior_magi=magi,
                part_d=v["part_d"] == "1",
                part_d_premium=premium,
                base_premiums=v["base_premiums"] == "1",
                irmaa_in_expenses=v["irmaa_in_expenses"] == "1",
                excluded_foreign_income=foreign,
            )
    order = None  # SPEC 7.7: the default order, unless the box is ticked; a blank slot is left out
    if v["wo_custom"] == "1":
        picked = [(k, v[k]) for k in WO_KEYS if v[k]]
        for i, (k, name) in enumerate(picked):
            if name not in names:
                p._fail(k, f"{name} is not in the plan")
            elif name in [n for _, n in picked[:i]]:
                p._fail(k, f"{name} is listed twice")
        order = tuple(n for _, n in picked)
        if v["auto"] != "1" and any(k in p.err for k in WO_KEYS):  # hidden with automatic withdrawals off: it must not block the plan
            order = tuple(n for k, n in picked if k not in p.err)  # keep the valid picks, in order
            for k in WO_KEYS:
                p.err.pop(k, None)
    if p.err:
        return Built(errors=p.err)
    try:
        s = Scenario(
            start_year=start,
            years=years,
            people=people,
            accounts=tuple(accounts),
            **plain,
            inflation=inflation,
            auto_withdrawals=v["auto"] == "1",
            withdrawal_order=order,
            base_withdrawal_adjust=base_adj,
            round_to=round_to,
            federal_index=inflation if fed_index is None else fed_index,
            law_change=law,
            steps=steps,
            temporary_expenses=temps,
            expense_adjustments=expense_adj,
            agi_adjustments=agi_adj,
            itemized=itemized,
            itemized_change=itemized_change,
            itemized_end_year=itemized_end,
            parity=v["parity"] == "1",
            exclude_taxes=v["exclude_taxes"] == "1",
            ss=ss,
            ss_spousal=v["ss_spousal"] == "1",
            ss_cut=ss_cut,
            ss_tax_ends=ss_tax_ends,
            single_year=single_year,
            ss_alt=ss_alt,
            ss_alt_cut=ss_alt_cut,
            ss_case=v["ss_case"],
            incomes=tuple(incomes),
            conversions=conv,
            states=states,
            state_move_year=move_year,
            medicare=medicare,
            aca=aca,
            allocation=alloc,
            qcds=qcds,
            events=events,
            spia=spia,
        )
        return Built(s, st, cmp=compare(s, settings=st))
    except FileNotFoundError:
        return Built(errors={"start_year": f"No reference data for {start}"})
    except (ValueError, ArithmeticError, KeyError, IndexError):
        return Built(problem="The engine rejected this combination of inputs. Check ages, claiming ages, and the conversion owner.")


def txt(d: Decimal) -> str:
    return format(d.normalize(), "f")


def _annual(monthly: Decimal | None, v: dict[str, str], k: str) -> Decimal | None:
    """The form takes the Social Security PIA and current benefit per month; the scenario keeps them per year. `v[k + "_y"]`
    holds the exact yearly amount a monthly figure was shown from (values_of), so opening a stored amount that is not whole
    cents a month never changes it. It counts only while the monthly input still shows that amount to the cent and is a valid
    yearly amount; once the monthly input is edited, the yearly amount is monthly x 12."""
    if monthly is None:
        return None
    try:
        y = D(re.sub(r"[,$\s]", "", v.get(k + "_y", "")))
    except InvalidOperation:
        return monthly * 12
    if y.is_finite() and D(0) <= y <= BIG and _monthly(y) == monthly:
        return y
    return monthly * 12


def _exact(yearly: Decimal) -> str:
    """The yearly amount to carry beside its monthly input, or blank when the monthly figure already says it."""
    return "" if _monthly(yearly) * 12 == yearly else txt(yearly)


def _monthly(yearly: Decimal) -> Decimal:
    """The yearly amount as the form shows it: per month, to the cent. A yearly amount that is not a whole number of cents
    a month (one entered before the form took months) rounds half up, up to 6 cents a year."""
    return (yearly / 12).quantize(Decimal("0.01"), ROUND_HALF_UP)


def remainders(v: dict[str, str]) -> dict[str, str]:
    """Money market per mix row: what is left after stocks, bonds and (taxable only) tax-exempt bonds; "–" while they do not parse."""
    out = {}
    for pre in ("mx", "m2"):
        for slug, _, _ in MIX_ROWS:
            try:
                parts = [D(re.sub(r"[,$%\s]", "", v[f"{pre}_{slug}_{k}"])) for k in ("stocks", "bonds", "te") if k != "te" or slug == "tx"]
                left = 100 - sum(parts)
                out[f"{pre}_{slug}"] = txt(left) if 0 <= left <= 100 else "–"
            except (InvalidOperation, KeyError):
                out[f"{pre}_{slug}"] = "–"
    return out


def _alloc_values(al: Allocation) -> dict[str, str]:
    """The inputs that build `al`. A glide-path target or second mix without a change age has no input to live in."""
    if al.change_age is None and (al.mixes_after is not None or al.target_after is not None):
        raise ValueError("second allocation without a change age")
    pct = lambda d: "" if d is None else txt((d * 100).quantize(Decimal("0.01"), ROUND_HALF_UP))
    v = dict(ret_method=al.method, rebal=al.mode, te_share=pct(al.tax_exempt_share), undist_share=pct(al.undistributed_share))
    if al.method == "c":
        c = al.returns
        v.update(
            cr_stocks=pct(c.stocks), cr_bonds=pct(c.bonds), cr_te=pct(c.tax_exempt), cr_mm=pct(c.money_market), stock_target=pct(al.target)
        )
        for pre, mixes in (("mx", al.mixes), ("m2", al.mixes_after or {})):
            for slug, name, _ in MIX_ROWS:
                if m := mixes.get(name):
                    v.update({f"{pre}_{slug}_stocks": pct(m.stocks), f"{pre}_{slug}_bonds": pct(m.bonds)})
                    if slug == "tx":
                        v[f"{pre}_tx_te"] = pct(m.tax_exempt)
        if al.change_age is not None:
            v.update(change_age=str(al.change_age), stock_target_after=pct(al.target_after))
    return v


def _aca_values(a) -> dict[str, str]:
    if not a:
        return {}
    if len(a.entered) > MAX_ROWS:
        raise ValueError("more entered benchmarks than rows")
    return dict(
        aca="1",
        aca_bench1=txt(a.benchmark[0]),
        **({"aca_bench2": txt(a.benchmark[1])} if len(a.benchmark) == 2 else {}),
        aca_growth=txt(a.growth * 100),
        aca_expenses="1" if a.in_expenses else "0",
        **{
            f"acae{i}_{f}": x
            for i, (year, who, amount) in enumerate(a.entered, 1)
            for f, x in (("year", str(year)), ("person", str(who + 1)), ("amount", txt(amount)))
        },
    )


def _medicare_values(m) -> dict[str, str]:
    if m is None:
        return {}
    if len(m.excluded_foreign_income) > MAX_ROWS:
        raise ValueError("more foreign income rows than rows")
    return dict(
        magi_2=txt(m.prior_magi[0]),
        magi_1=txt(m.prior_magi[1]),
        part_d="1" if m.part_d else "0",
        base_premiums="1" if m.base_premiums else "0",
        part_d_premium=txt(m.part_d_premium),
        irmaa_in_expenses="1" if m.irmaa_in_expenses else "0",
        **{
            f"fx{i}_{f}": x
            for i, (year, amount) in enumerate(m.excluded_foreign_income, 1)
            for f, x in (("year", str(year)), ("amount", txt(amount)))
        },
    )


def _feature_values(s: Scenario) -> dict[str, str]:
    """The inputs of scheduled withdrawals, QCDs, cash events and the SPIA. ValueError (or KeyError) when the form has no slot for one."""
    v = {}
    pct = lambda d: txt((d * 100).quantize(Decimal("0.01"), ROUND_HALF_UP))
    slug_of = {name: slug for slug, name, _ in MIX_ROWS}
    for a in s.accounts:
        for i, w in enumerate(a.withdrawals, 1):
            k = f"wd_{slug_of[a.name]}_{i}_"
            if k + "amount" not in DEFAULTS:
                raise ValueError("more withdrawals than slots")
            v.update({k + "amount": txt(w.amount), k + "change": pct(w.change), k + "start": str(w.start_age) if w.start_age else ""})
            v[k + "end"] = "" if w.end_age is None else str(w.end_age)
    for name, i, x in s.base_withdrawal_adjust:
        if (k := f"wd_{slug_of[name]}_{i + 1}_badj") not in DEFAULTS:
            raise ValueError("no slot for a base withdrawal adjustment")
        v[k] = txt(x)
    if len(s.qcds) > QCD_SLOTS or len(s.events) > MAX_ROWS:
        raise ValueError("more streams or events than rows")
    for i, q in enumerate(s.qcds, 1):
        v.update(
            {
                f"qcd{i}_on": "1" if q.include else "0",
                f"qcd{i}_source": slug_of[q.source],
                f"qcd{i}_start": str(q.start_age),
                f"qcd{i}_amount": txt(q.amount),
                f"qcd{i}_years": str(q.years),
            }
        )
    for i, pe in enumerate(s.people, 1):
        v[f"p{i}_qcd_offset"] = txt(pe.qcd_offset)
    for i, e in enumerate(s.events, 1):
        v.update(
            {
                f"ev{i}_on": "1" if e.include else "0",
                f"ev{i}_age": str(e.age),
                f"ev{i}_person": str(e.person + 1),
                f"ev{i}_in": txt(e.cash_in),
                f"ev{i}_out": txt(e.cash_out),
                f"ev{i}_ltcg": txt(e.ltcg),
                f"ev{i}_label": e.label,
            }
        )
    if sp := s.spia:
        v.update(
            spia="1",
            spia_annuitant=str(sp.annuitant + 1),
            spia_price=txt(sp.price),
            spia_funding=sp.kind(s.accounts),
            spia_purchase_age=str(sp.purchase_age),
            spia_start_age=str(sp.start_age),
            spia_income=txt(sp.income),
            spia_end_age="" if sp.end_age is None else str(sp.end_age),
            spia_cola=pct(sp.cola),
            spia_exclusion=pct(sp.exclusion_ratio),
            spia_survivor=pct(sp.survivor),
        )
    return v


def _rules_values(r: StateRules, inflation) -> dict[str, str]:
    """The inputs of one state's rules."""
    pct = lambda d: txt((d * 100).quantize(Decimal("0.01"), ROUND_HALF_UP))
    v = dict(
        state_name=r.name,
        state_deduction=r.deduction,
        state_std=txt(r.standard_deduction),
        state_exempt=txt(r.exemption),
        state_escalation="" if r.escalation == inflation else pct(r.escalation),
        **{f"state_inc_{k}": pct(f) for k, f in r.include},
    )
    if r.flat_rate is not None:
        return v | dict(state_method="flat", state_rate=pct(r.flat_rate), state_base=r.flat_base)
    v.update(state_method="brackets", state_same="1" if r.brackets_mfj is None else "0")
    for pre, table in (("sb", r.brackets), ("sm", r.brackets_mfj or ())):
        if len(table) > MAX_ROWS:
            raise ValueError("more brackets than rows")
        v.update(
            {f"{pre}{i}_lo": txt(lo) for i, (lo, _) in enumerate(table, 1)}
            | {f"{pre}{i}_rate": pct(x) for i, (_, x) in enumerate(table, 1)}
        )
    return v


def _state_values(s: Scenario) -> dict[str, str]:
    """The inputs of the state tax: the first state, and the second with its move year."""
    if not s.states:
        return {"state_method": "none"}
    v = _rules_values(s.states[0], s.inflation)
    if len(s.states) == 2:
        v |= {f"m_{k}": x for k, x in _rules_values(s.states[1], s.inflation).items()} | {"state_move_year": str(s.state_move_year)}
    return v


def _law_values(law: LawChange | None, pct) -> dict[str, str]:
    if law is None:
        return {}
    return {
        "law_year": str(law.year),
        **{k: pct(r) for k, r in zip(LAW_RATES, law.rates)},
        **{k: txt(t) for st, ts in (("s", law.tops_single), ("m", law.tops_mfj)) for k, t in zip(LAW_TOPS[st], ts)},
        **{f"law_std_{st}": txt(x) for st, x in (("s", law.deduction_single), ("m", law.deduction_mfj)) if x is not None},
    }


def _plan_values(s: Scenario) -> dict[str, str]:
    """The inputs of expense steps, temporary expenses, one-off adjustments, the itemized deduction, the federal indexing rate, the year the
    tax on Social Security ends and each Social Security benefit's extras."""
    if max(len(s.steps), len(s.temporary_expenses), len(s.expense_adjustments), len(s.agi_adjustments)) > MAX_ROWS:
        raise ValueError("more steps, expenses or adjustments than rows")
    pct = lambda d: txt((d * 100).quantize(Decimal("0.01"), ROUND_HALF_UP))
    v = dict(
        itemized=txt(s.itemized),
        itemized_change=pct(s.itemized_change),
        itemized_end="" if s.itemized_end_year is None else str(s.itemized_end_year),
        fed_index="" if s.federal_index == s.inflation else pct(s.federal_index),
        ss_tax_ends="" if s.ss_tax_ends is None else str(s.ss_tax_ends),
        **_law_values(s.law_change, pct),
        single_year="" if s.single_year is None else str(s.single_year),
    )
    for pre, adj in (("xadj", s.expense_adjustments), ("aadj", s.agi_adjustments)):
        for i, (year, amount) in enumerate(adj, 1):
            v.update({f"{pre}{i}_year": str(year), f"{pre}{i}_amount": txt(amount)})
    for i, (age, change) in enumerate(s.steps, 1):
        v.update({f"step{i}_age": str(age), f"step{i}_pct": pct(change)})
    for i, e in enumerate(s.temporary_expenses, 1):
        v.update({f"temp{i}_amount": txt(e.amount), f"temp{i}_start": str(e.start_year), f"temp{i}_end": str(e.end_year)})
    for tag, bens in (("p", s.ss), ("a", s.ss_alt)):
        for b in bens:
            k = f"ss{tag}{b.owner + 1}_"
            v.update(
                {
                    k + "cola": "" if b.cola == s.inflation else pct(b.cola),
                    k + "fra": "" if b.fra_months is None else f"{b.fra_months // 12}y {b.fra_months % 12}m",
                    k + "extra": txt(b.extra),
                    k + "extra_from": str(b.extra_start) if b.extra_start else "",
                    k + "extra_to": "" if b.extra_end is None else str(b.extra_end),
                    k + "current": "" if b.current is None else txt(_monthly(b.current)),
                    k + "current_y": "" if b.current is None else _exact(b.current),
                }
            )
    return v


def _same_but_rounding(a, b) -> bool:
    """`a` (built from the form) equals `b` (stored), but for percentages `b` keeps to more than 2 decimals: a scenario
    saved or imported before that limit opens in the editor, and saving it stores the rounded value."""
    if a == b:
        return True
    if type(a) is not type(b):
        return False
    if isinstance(a, Decimal):
        return a == (b * 100).quantize(Decimal("0.01"), ROUND_HALF_UP) / 100
    if isinstance(a, tuple):
        return len(a) == len(b) and all(map(_same_but_rounding, a, b))
    if hasattr(a, "__dataclass_fields__"):
        return all(_same_but_rounding(getattr(a, f), getattr(b, f)) for f in a.__dataclass_fields__)
    return False


class _Unshown(ValueError):
    """values_of's refusal that already names what the editor cannot show."""


def values_of(s: Scenario, st: Settings) -> dict[str, str]:
    """The values that build to `s` and `st`, or ValueError when the form cannot show them exactly."""
    why = "This scenario uses inputs the editor does not show, such as a Social Security baseline that differs from the plan in more than claiming ages, or a state's AGI adjustments."
    try:
        v = {k: x for k, x in DEFAULTS.items() if not CONV_YEAR.fullmatch(k)}
        acct = {a.name: a for a in s.accounts}
        pct = lambda d: txt((d * 100).quantize(Decimal("0.01"), ROUND_HALF_UP))
        v.update(
            start_year=str(s.start_year),
            years=str(s.years),
            round_to=txt(s.round_to),
            people=str(len(s.people)),
            taxable_balance=txt(s.taxable_balance),
            taxable_basis="" if s.taxable_basis is None else txt(s.taxable_basis),
            taxable_return=pct(s.taxable_return),
            qualified_share=pct(s.qualified_share),
            taxable_minimum=txt(s.taxable_minimum),
            living_expenses=txt(s.living_expenses),
            inflation=pct(s.inflation),
            auto="1" if s.auto_withdrawals else "0",
            wo_custom="0" if s.withdrawal_order is None else "1",
            **dict(zip(WO_KEYS, s.withdrawal_order or ())),
            parity="1" if s.parity else "0",
            exclude_taxes="1" if s.exclude_taxes else "0",
            medicare="1" if s.medicare else "0",
            **_medicare_values(s.medicare),
            **_aca_values(s.aca),
            **_state_values(s),
            **_plan_values(s),
            ss_case=s.ss_case,
            ss_spousal="1" if s.ss_spousal else "0",
            discount_rate=pct(st.discount_rate),
            heirs_rate=pct(st.heirs_rate),
            heirs_divisor=txt(st.heirs_divisor),
            heirs_pattern=st.heirs_pattern,
            heirs_discount="" if st.heirs_discount is None else pct(st.heirs_discount),
            heirs_age=str(st.heirs_age),
            **{f"hr_{slug}": pct(dict(st.heirs_returns)[name]) for slug, name, _ in MIX_ROWS if name in dict(st.heirs_returns)},
        )
        if len(s.people) == 1:
            v.update(PERSON2)
        for i, pe in enumerate(s.people, 1):
            v[f"p{i}_birth"], v[f"p{i}_death"] = str(pe.birth_year), "" if pe.death_age is None else str(pe.death_age)
            v[f"p{i}_rmd_age"] = "" if pe.rmd_start_age is None else str(pe.rmd_start_age)
            v[f"p{i}_birth_month"] = "" if pe.birth_month == 1 else str(pe.birth_month)
        for slug, name, _ in ACCOUNT_SLOTS:
            if a := acct.get(name):
                v.update({slug: txt(a.balance), f"{slug}_return": pct(a.rate), f"{slug}_owner": str(a.owner + 1)})
                if a.spouse_birth_year is not None:
                    v[f"{slug}_spouse"] = "1"  # build checks it is the partner's birth year; any other scenario opens read-only
                if c := a.contribution:
                    v.update(
                        {
                            f"ctb_{slug}_amount": txt(c.amount),
                            f"ctb_{slug}_change": pct(c.change),
                            f"ctb_{slug}_start": str(c.start_age) if c.start_age else "",
                            f"ctb_{slug}_end": "" if c.end_age is None else str(c.end_age),
                        }
                    )
        for a in (a for a in s.accounts if a.inherited):
            if a.name not in ("Inherited 1", "Inherited 2"):
                raise _Unshown(
                    f'The editor cannot show the inherited account named {a.name!r}: it knows only "Inherited 1" and "Inherited 2".'
                )
            k = int(a.name.removeprefix("Inherited "))  # the slot is in the name (build names slot k "Inherited k"), not the order
            v.update(
                {
                    f"inh{k}_on": "1" if a.include else "0",
                    f"inh{k}_balance": txt(a.balance),
                    f"inh{k}_owner": str(a.owner + 1),
                    f"inh{k}_rate": pct(a.rate),
                    f"inh{k}_year": str(a.inherited.year),
                    f"inh{k}_rule": a.inherited.rule,
                    f"inh{k}_first": "" if a.inherited.first_rmd_age is None else str(a.inherited.first_rmd_age),
                }
            )
            if a.inherited.schedule != DEFAULT_SCHEDULE:
                v.update({f"inh{k}_s{j}": pct(x) for j, x in enumerate(a.inherited.schedule, 1)})
        for tag, bens, ct in (("p", s.ss, s.ss_cut), ("a", s.ss_alt, s.ss_alt_cut)):
            for i in (1, 2):
                v[f"ss{tag}{i}_pia"] = "0"
            for b in bens:
                v[f"ss{tag}{b.owner + 1}_pia"], v[f"ss{tag}{b.owner + 1}_age"] = txt(_monthly(b.pia)), f"{b.claim_age}y {b.claim_months}m"
                v[f"ss{tag}{b.owner + 1}_pia_y"] = _exact(b.pia)
            v[f"ss{tag}_cut"], v[f"ss{tag}_cut_year"] = (pct(ct[0]), str(ct[1])) if ct else ("", "")
        for slot in SLOTS:
            v[f"{slot}_amount"] = "0"
        seen = {}
        for inc in s.incomes:
            seen[inc.kind] = seen.get(inc.kind, 0) + 1
            slot = f"{inc.kind}{seen[inc.kind] if inc.kind != 'earned' else inc.owner + 1}"
            v.update(
                {
                    f"{slot}_amount": txt(inc.amount),
                    f"{slot}_change": pct(inc.change),
                    f"{slot}_start": str(inc.start_age),
                    f"{slot}_end": "" if inc.end_age is None else str(inc.end_age),
                }
            )
            if inc.kind != "earned":
                v[f"{slot}_owner"] = str(inc.owner + 1)
        v.update(_feature_values(s))
        if s.allocation:
            v.update(_alloc_values(s.allocation))
        v["conv_mode"] = "none"
        if c := s.conversions:
            slug_of = {name: slug for slug, name in SLOT_NAME.items()}
            v.update(conv_source=slug_of[c.source], conv_target=slug_of[c.target])
            if cr := acct.get("Conversion Roth"):
                v.update(conv_balance=txt(cr.balance), conv_return=pct(cr.rate))
            if c.schedule:
                sc = c.schedule
                v.update(
                    conv_mode="schedule",
                    conv_amount=txt(sc.amount),
                    conv_change=pct(sc.change),
                    conv_from=str(sc.start_age),
                    conv_to="" if sc.end_age is None else str(sc.end_age),
                )
            else:
                v["conv_mode"] = "entered" if c.entered or not c.fills else "none"
                v.update({f"conv_{y}": txt(a) for y, a in c.entered})
            for pre, f in zip(FILL_PRE, c.fills):
                v.update({f"{pre}_kind": f.kind, f"{pre}_from": str(f.start_age), f"{pre}_to": "" if f.end_age is None else str(f.end_age)})
                v[f"{pre}_change"] = pct(f.change)
                v[f"{pre}_{f.kind}"] = txt(f.value if f.kind in ("irmaa", "agi") else f.value * 100)
                v["fill"] = "1"
            v.update({f"cwd_{y}": txt(a) for y, a in c.withdrawals})
        b = build(v)
        canon = replace(
            s,
            base_withdrawal_adjust=tuple(sorted(s.base_withdrawal_adjust, key=lambda t: t[:2])),  # the engine ignores order
        )
        if diff := [f for f in canon.__dataclass_fields__ if not _same_but_rounding(getattr(b.scenario, f), getattr(canon, f))]:
            raise _Unshown(f"The editor cannot show this scenario's {', '.join(f.replace('_', ' ') for f in diff)} exactly.")
        order = {name: i for i, (_, name, _) in enumerate(MIX_ROWS)}  # the engine reads the heirs' returns as a dict: their order is free
        if b.settings != replace(st, heirs_returns=tuple(sorted(st.heirs_returns, key=lambda t: order.get(t[0], len(order))))):
            raise _Unshown("The editor cannot show this scenario's settings exactly.")
        return v
    except _Unshown:
        raise
    except (ValueError, KeyError, IndexError, AttributeError, TypeError, ArithmeticError):
        raise ValueError(why) from None


BLANK = {  # "a blank scenario": the example's assumptions and ages, with no money and no conversions
    **DEFAULTS,
    **{
        k: "0"
        for k in (
            "taxable_minimum",
            "taxable_balance",
            "p1_ira",
            "p1_roth",
            "p2_ira",
            "p2_roth",
            "living_expenses",
            "ssp1_pia",
            "ssp2_pia",
            "ssa1_pia",
            "ssa2_pia",
            "pension1_amount",
            "conv_amount",
        )
    },
    **{f"conv_{y}": "0" for y in range(2027, 2037)},
    "pension1_start": "",
    "conv_mode": "none",
}
