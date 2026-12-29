"""The Setup form: text values <-> Scenario (SPEC 11.1 editor scope). Pure, no I/O.

`values` is a dict of strings, one per input (what the browser sent). `build` turns it into a Scenario and Settings,
or into per-field messages; `values_of` is its inverse and refuses a scenario the form cannot show exactly.
"""

import re
from dataclasses import dataclass, field, replace
from decimal import Decimal, InvalidOperation
from functools import lru_cache

from engine import (
    AcaConfig,
    Account,
    Allocation,
    ClassReturns,
    Event,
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
from engine.compare import Comparison, compare
from engine.conversions import Conversions, Fill, Qcd, Schedule
from engine.tax import year_data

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
# IRA and Roth slots, like RPM's IRA 1/2 and Roth 1/2: any slot may belong to either person. The input slugs keep their
# historical p1_/p2_ names: p2_ira is IRA 2, whoever owns it.
ACCOUNT_SLOTS = (("p1_ira", "IRA 1", "ira"), ("p1_roth", "Roth 1", "roth"), ("p2_ira", "IRA 2", "ira"), ("p2_roth", "Roth 2", "roth"))
SLOT_NAME = {slug: name for slug, name, _ in ACCOUNT_SLOTS} | {"conv": "Conversion Roth"}
QCD_SOURCES = tuple(row for row in MIX_ROWS if row[0] in ("p1_ira", "p2_ira", "inh1", "inh2"))  # traditional and inherited IRAs (SPEC 7.5)
QCD_SLOTS, EVENT_SLOTS, LABEL_MAX = 4, 6, 120


def _defaults() -> dict[str, str]:
    v = {
        "start_year": "2027",
        "years": "30",
        "round_to": "100",
        "people": "2",
        "auto": "1",
        "taxable_minimum": "50000",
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
        "p1_death": "95",
        "p2_birth": "1964",
        "p2_death": "95",
        "taxable_balance": "400000",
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
        "ss_case": "primary",
        "ss_spousal": "0",
        "ssp1_pia": "36000",
        "ssp1_age": "67",
        "ssp2_pia": "24000",
        "ssp2_age": "67",
        "ssp_cut": "",
        "ssp_cut_year": "",
        "ssa1_pia": "36000",
        "ssa1_age": "67",
        "ssa2_pia": "24000",
        "ssa2_age": "67",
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
        "discount_rate": "3",
        "heirs_rate": "20",
        "heirs_divisor": "14.8",
        "heirs_pattern": "even",
        "heirs_discount": "",
        "heirs_age": "50",
    }
    for slug, _, _ in ACCOUNT_SLOTS:
        v[f"{slug}_owner"] = slug[1]
    for k in (1, 2):
        v.update({f"inh{k}_balance": "0", f"inh{k}_owner": "1", f"inh{k}_rate": "5", f"inh{k}_year": "2024", f"inh{k}_rule": "ten_year"})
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
    for i in range(1, QCD_SLOTS + 1):
        v.update({f"qcd{i}_source": "p1_ira", f"qcd{i}_start": "", f"qcd{i}_amount": "", f"qcd{i}_years": ""})
    v.update(p1_qcd_offset="0", p2_qcd_offset="0")
    for i in range(1, EVENT_SLOTS + 1):
        v.update({f"ev{i}_age": "", f"ev{i}_person": "1", f"ev{i}_in": "0", f"ev{i}_out": "0", f"ev{i}_ltcg": "0", f"ev{i}_label": ""})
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
    "ssp1_age": "70",
    "ssp2_age": "70",
    "ssa1_age": "70",
    "ssa2_age": "70",
    "conv_amount": "100000",
    **{f"conv_{y}": "100000" for y in range(2027, 2037)},
}
CHECKBOXES = (
    "auto",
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
)
FILL_KINDS = ("bracket", "irmaa", "aca", "agi")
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
    "conv_mode": ("entered", "schedule", "none"),
    "conv_source": ("p1_ira", "p2_ira"),
    "conv_target": ("p1_roth", "p2_roth", "conv"),
    **{f"{slug}_owner": ("1", "2") for slug, _, _ in ACCOUNT_SLOTS},
    "fill_kind": FILL_KINDS,
    "fill_bracket": FILL_RATES,
    "fill_irmaa": ("0", "1", "2", "3", "4"),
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


PERSON2 = {  # person 2 as a one-person scenario reopens: blank, not the example couple's values
    "p2_birth": "",
    "p2_death": "",
    "p2_ira": "0",
    "p2_roth": "0",
    "ssp2_pia": "0",
    "ssa2_pia": "0",
    "earned2_amount": "0",
    "ss_spousal": "0",
}


def accepts(key: str) -> bool:
    return key in DEFAULTS or bool(CONV_YEAR.fullmatch(key))


def conv_accounts(v: dict[str, str]) -> tuple[str, str]:
    """The conversion's source and target account names as the Roth conversions tab sets them."""
    return SLOT_NAME[v["conv_source"]], SLOT_NAME[v["conv_target"]]


def is_conv_key(key: str) -> bool:
    """An input of the Roth conversions tab: its messages show there, not in Setup."""
    return bool(CONV_YEAR.fullmatch(key)) or key in CONV_KEYS or key.startswith("fill")


def clean(key: str, text: str) -> str:
    """A submitted value, kept only if it could be one: checkboxes and choices are snapped to their options."""
    text = text.strip()[: LABEL_MAX if key.endswith("_label") else 40]
    if key in CHECKBOXES:
        return "1" if text == "1" else "0"
    if key in CHOICES and text not in CHOICES[key]:
        return DEFAULTS[key]
    return text


@lru_cache(maxsize=1024)
def _year_data(year, index, round_to):  # parsing the TOML dominates a projection; the engine never changes what it gets
    return year_data(year, index, round_to)


def data_for(s: Scenario):
    return lambda year: _year_data(year, s.federal_index, s.round_to)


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
            return self._fail(k, "Enter a number, such as 25000")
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

    def pct(self, k, lo=-50, hi=100, blank_ok=False):
        d = self.opt(k, D(lo), D(hi)) if blank_ok else self.dec(k, D(lo), D(hi))
        return None if d is None else d / 100


MAX_AGE = 999  # ages and spans: the engine sets no ceiling; with births from 1900 and 40-year plans no real value comes near


def _mix(p: _Parse, pre: str, slug: str) -> Mix | None:
    k = f"{pre}_{slug}_"
    s, b = p.pct(k + "stocks", 0, 100), p.pct(k + "bonds", 0, 100)
    te = p.pct(k + "te", 0, 100) if slug == "tx" else D(0)
    if s is None or b is None or te is None:
        return None
    if s + b + te > 1:
        return p._fail(k + "stocks", "Stocks, bonds and tax-exempt bonds add up to more than 100%")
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


def _fill(p: _Parse, v: dict[str, str]) -> Fill | None:
    """SPEC 7.6.1 inputs. Only the chosen kind's fields are read: the others are hidden, so a bad one must not block the plan."""
    kind = v["fill_kind"]
    if kind == "irmaa" and v["medicare"] != "1":
        return p._fail("fill_kind", "This target needs the Medicare model (Setup, Health insurance, From 65)")
    value = {
        "bracket": lambda: D(v["fill_bracket"]) / 100,
        "irmaa": lambda: D(v["fill_irmaa"]),
        "aca": lambda: p.pct("fill_aca", 1, 1000),
        "agi": lambda: p.dec("fill_agi"),
    }[kind]()
    change = p.pct("fill_change", -50, 50) if kind == "agi" else D(0)
    a, b = p.whole("fill_from", 0, 120, blank_ok=True), p.whole("fill_to", 0, 120, blank_ok=True)
    if b is not None and b < (a or 0):
        p._fail("fill_to", "Ends before it starts")
    if value is None or change is None or p.err:
        return None
    return Fill(kind, value, a or 0, b, change)


def _zero(text: str) -> bool:
    s = re.sub(r"[,$%\s]", "", text)
    try:
        return s == "" or D(s) == 0
    except InvalidOperation:
        return False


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


def _qcds(p: _Parse, v: dict[str, str], names: set[str]) -> tuple[Qcd, ...]:
    """SPEC 7.5 streams. A slot with no amount, age or years is left out."""
    out = []
    by_slug = {slug: (name, label) for slug, name, label in QCD_SOURCES}
    for i in range(1, QCD_SLOTS + 1):
        k = f"qcd{i}_"
        if all(v[k + f].strip() == "" for f in ("amount", "start", "years")):
            continue
        name, label = by_slug[v[k + "source"]]
        amount, start, years = p.dec(k + "amount"), p.whole(k + "start", 0, MAX_AGE), p.whole(k + "years", 1, MAX_AGE)
        if name not in names:
            p._fail(k + "source", f"{name} is not in the plan" if name in SLOT_NAME.values() else "This inherited IRA has no balance")
        elif None not in (amount, start, years):
            out.append(Qcd(name, start, amount, years))
    return tuple(out)


def _events(p: _Parse, v: dict[str, str], n: int) -> tuple[Event, ...]:
    """SPEC 5.4 events. A row with no age, label or amounts is left out; once it has any, the age is needed."""
    out = []
    for i in range(1, EVENT_SLOTS + 1):
        k = f"ev{i}_"
        if v[k + "age"].strip() == "" and v[k + "label"].strip() == "" and all(_zero(v[k + f]) for f in ("in", "out", "ltcg")):
            continue
        age = p.whole(k + "age", 0, MAX_AGE)
        amounts = [p.opt(k + f) or D(0) for f in ("in", "out", "ltcg")]
        if int(v[k + "person"]) > n:
            p._fail(k + "person", "Person 2 is not in the plan")
        if len(v[k + "label"]) > LABEL_MAX:
            p._fail(k + "label", f"Use {LABEL_MAX} characters or fewer")
        if age is not None:
            out.append(Event(age, int(v[k + "person"]) - 1, *amounts, v[k + "label"]))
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


def build(v: dict[str, str]) -> Built:
    """Values -> Scenario and Settings, or the first message for every input that is wrong."""
    p = _Parse(v)
    n = int(v["people"])
    start = p.whole("start_year", 2026, 2100)
    years = p.whole("years", 1, 40)
    round_to = p.dec("round_to", D("0.01"), D(10000))
    ppl = [(p.whole(f"p{i}_birth", 1900, 2100), p.whole(f"p{i}_death", 0, 120, blank_ok=True)) for i in (1, 2)[:n]]
    offsets = [p.dec(f"p{i}_qcd_offset") or D(0) for i in (1, 2)[:n]]
    for i, (b, dead) in enumerate(ppl, 1):
        if start and b and b > start:
            p._fail(f"p{i}_birth", "Born after the start year")
        if start and b and dead is not None and b + dead < start:
            p._fail(f"p{i}_death", "Death age is before the start year")
    people = tuple(Person(b or 1960, death_age=dead, qcd_offset=off) for (b, dead), off in zip(ppl, offsets))
    inflation = p.pct("inflation", -10, 50)

    accounts = []
    for slug, name, kind in ACCOUNT_SLOTS:  # a slot is in the plan when its owner is (RPM: any account, either person)
        owner = int(v[f"{slug}_owner"])
        if owner <= n:
            accounts.append(Account(name, kind, p.dec(slug) or D(0), p.pct(f"{slug}_return") or D(0), owner - 1))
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
            accounts.append(
                Account(
                    f"Inherited {k}",
                    "ira",
                    bal,
                    p.pct(f"inh{k}_rate") or D(0),
                    min(owner, n) - 1,
                    inherited=Inherited(year or 2024, v[f"inh{k}_rule"]),
                )
            )

    names = {a.name for a in accounts}
    wd = _withdrawals(p, v, n, names)
    accounts = [replace(a, withdrawals=wd[a.name]) if a.name in wd else a for a in accounts]
    qcds, events, spia = _qcds(p, v, names), _events(p, v, n), _spia(p, v, n, accounts)
    alloc = _allocation(p, v, names)

    def benefits(tag):
        out = []
        for i in (1, 2)[:n]:
            pia = p.dec(f"ss{tag}{i}_pia")
            age = p.whole(f"ss{tag}{i}_age", 62, 70)
            if pia:
                b = ppl[i - 1][0]
                if b and b < 1943:
                    p._fail(f"ss{tag}{i}_pia", "Social Security needs a birth year of 1943 or later")
                if age and start and b and age < start - b:
                    p._fail(f"ss{tag}{i}_age", f"Already past {age} in {start}; use a later age")
                out.append(SSBenefit(i - 1, pia, age or 67, cola=inflation or D(0)))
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
            p._fail(f"{slot}_owner" if f"{slot}_owner" in v else f"{slot}_amount", "Person 2 is not in the plan")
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
        fill = _fill(p, v) if fill_on and ok else None
        if not p.err:
            conv = Conversions(
                src.name, SLOT_NAME[v["conv_target"]], entered=tuple(entered), schedule=sched, withdrawals=tuple(wds), fill=fill
            )

    state = p.pct("state_rate", 0, 20)
    heirs_age = p.whole("heirs_age", 0, 120)
    if v["heirs_pattern"] != "rmd":  # the age is hidden then, so a bad one must not block the plan
        p.err.pop("heirs_age", None)
    st = Settings(
        discount_rate=p.pct("discount_rate") or D(0),
        heirs_rate=p.pct("heirs_rate", 0, 100) or D(0),
        heirs_divisor=p.dec("heirs_divisor", D("0.1"), D(100)) or D("14.8"),
        heirs_pattern=v["heirs_pattern"],
        heirs_discount=p.pct("heirs_discount", -50, 100, blank_ok=True),
        heirs_age=50 if heirs_age is None else heirs_age,
    )
    plain = dict(
        taxable_balance=p.dec("taxable_balance"),
        taxable_return=p.pct("taxable_return"),
        qualified_share=p.pct("qualified_share", 0, 100),
        living_expenses=p.dec("living_expenses"),
        taxable_minimum=p.dec("taxable_minimum"),
    )
    medicare = aca = None
    if v["aca"] == "1":  # SPEC 6.2: stands alone, with the Medicare model on or off
        bench = tuple(p.dec(f"aca_bench{i}") for i in (1, 2)[:n])
        growth = p.pct("aca_growth", -50, 100)
        if not p.err:
            aca = AcaConfig(bench, growth, in_expenses=v["aca_expenses"] == "1")
    if v["medicare"] == "1":  # SPEC 6: prior MAGI drives the first two years' IRMAA
        magi = (p.dec("magi_2"), p.dec("magi_1"))
        premium = p.dec("part_d_premium", D(0), D(10_000))
        if not p.err:
            medicare = MedicareConfig(
                prior_magi=magi,
                part_d=v["part_d"] == "1",
                part_d_premium=premium,
                base_premiums=v["base_premiums"] == "1",
                irmaa_in_expenses=v["irmaa_in_expenses"] == "1",
            )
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
            round_to=round_to,
            federal_index=inflation,  # brackets index with inflation after the last data year; no separate input
            parity=v["parity"] == "1",
            exclude_taxes=v["exclude_taxes"] == "1",
            ss=ss,
            ss_spousal=v["ss_spousal"] == "1",
            ss_cut=ss_cut,
            ss_alt=ss_alt,
            ss_alt_cut=ss_alt_cut,
            ss_case=v["ss_case"],
            incomes=tuple(incomes),
            conversions=conv,
            states=(StateRules("State", flat_rate=state, flat_base="agi"),) if state else (),
            medicare=medicare,
            aca=aca,
            allocation=alloc,
            qcds=qcds,
            events=events,
            spia=spia,
        )
        return Built(s, st, cmp=compare(s, settings=st, data_for=data_for(s)))
    except FileNotFoundError:
        return Built(errors={"start_year": f"No reference data for {start}"})
    except (ValueError, ArithmeticError, KeyError, IndexError):
        return Built(problem="The engine rejected this combination of inputs. Check ages, claiming ages and the conversion owner.")


def txt(d: Decimal) -> str:
    return format(d.normalize(), "f")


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
    pct = lambda d: "" if d is None else txt(d * 100)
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
    return (
        dict(
            aca="1",
            aca_bench1=txt(a.benchmark[0]),
            **({"aca_bench2": txt(a.benchmark[1])} if len(a.benchmark) == 2 else {}),
            aca_growth=txt(a.growth * 100),
            aca_expenses="1" if a.in_expenses else "0",
        )
        if a
        else {}
    )


def _medicare_values(m) -> dict[str, str]:
    if m is None:
        return {}
    return dict(
        magi_2=txt(m.prior_magi[0]),
        magi_1=txt(m.prior_magi[1]),
        part_d="1" if m.part_d else "0",
        base_premiums="1" if m.base_premiums else "0",
        part_d_premium=txt(m.part_d_premium),
        irmaa_in_expenses="1" if m.irmaa_in_expenses else "0",
    )


def _feature_values(s: Scenario) -> dict[str, str]:
    """The inputs of scheduled withdrawals, QCDs, cash events and the SPIA. ValueError (or KeyError) when the form has no slot for one."""
    v = {}
    pct = lambda d: txt(d * 100)
    slug_of = {name: slug for slug, name, _ in MIX_ROWS}
    for a in s.accounts:
        for i, w in enumerate(a.withdrawals, 1):
            k = f"wd_{slug_of[a.name]}_{i}_"
            if k + "amount" not in DEFAULTS:
                raise ValueError("more withdrawals than slots")
            v.update({k + "amount": txt(w.amount), k + "change": pct(w.change), k + "start": str(w.start_age) if w.start_age else ""})
            v[k + "end"] = "" if w.end_age is None else str(w.end_age)
    if len(s.qcds) > QCD_SLOTS or len(s.events) > EVENT_SLOTS:
        raise ValueError("more streams or events than rows")
    for i, q in enumerate(s.qcds, 1):
        v.update(
            {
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


def values_of(s: Scenario, st: Settings) -> dict[str, str]:
    """The values that build to `s` and `st`, or ValueError when the form cannot show them exactly."""
    why = (
        "This scenario uses inputs the editor cannot show yet (state brackets, contributions, step changes, temporary expenses, "
        "one-off expense or AGI adjustments, an itemized deduction, or more QCD streams or cash events than it has rows)."
    )
    try:
        v = {k: x for k, x in DEFAULTS.items() if not CONV_YEAR.fullmatch(k)}
        acct = {a.name: a for a in s.accounts}
        pct = lambda d: txt(d * 100)
        v.update(
            start_year=str(s.start_year),
            years=str(s.years),
            round_to=txt(s.round_to),
            people=str(len(s.people)),
            taxable_balance=txt(s.taxable_balance),
            taxable_return=pct(s.taxable_return),
            qualified_share=pct(s.qualified_share),
            taxable_minimum=txt(s.taxable_minimum),
            living_expenses=txt(s.living_expenses),
            inflation=pct(s.inflation),
            state_rate=pct(s.states[0].flat_rate) if s.states else "0",
            auto="1" if s.auto_withdrawals else "0",
            parity="1" if s.parity else "0",
            exclude_taxes="1" if s.exclude_taxes else "0",
            medicare="1" if s.medicare else "0",
            **_medicare_values(s.medicare),
            **_aca_values(s.aca),
            ss_case=s.ss_case,
            ss_spousal="1" if s.ss_spousal else "0",
            discount_rate=pct(st.discount_rate),
            heirs_rate=pct(st.heirs_rate),
            heirs_divisor=txt(st.heirs_divisor),
            heirs_pattern=st.heirs_pattern,
            heirs_discount="" if st.heirs_discount is None else pct(st.heirs_discount),
            heirs_age=str(st.heirs_age),
        )
        if len(s.people) == 1:
            v.update(PERSON2)
        for i, pe in enumerate(s.people, 1):
            v[f"p{i}_birth"], v[f"p{i}_death"] = str(pe.birth_year), "" if pe.death_age is None else str(pe.death_age)
        for slug, name, _ in ACCOUNT_SLOTS:
            if a := acct.get(name):
                v.update({slug: txt(a.balance), f"{slug}_return": pct(a.rate), f"{slug}_owner": str(a.owner + 1)})
        for a in (a for a in s.accounts if a.inherited):
            k = int(a.name.removeprefix("Inherited "))  # the slot is in the name (build names slot k "Inherited k"), not the order
            v.update(
                {
                    f"inh{k}_balance": txt(a.balance),
                    f"inh{k}_owner": str(a.owner + 1),
                    f"inh{k}_rate": pct(a.rate),
                    f"inh{k}_year": str(a.inherited.year),
                    f"inh{k}_rule": a.inherited.rule,
                }
            )
        for tag, bens, ct in (("p", s.ss, s.ss_cut), ("a", s.ss_alt, s.ss_alt_cut)):
            for i in (1, 2):
                v[f"ss{tag}{i}_pia"] = "0"
            for b in bens:
                v[f"ss{tag}{b.owner + 1}_pia"], v[f"ss{tag}{b.owner + 1}_age"] = txt(b.pia), str(b.claim_age)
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
                v["conv_mode"] = "entered" if c.entered or not c.fill else "none"
                v.update({f"conv_{y}": txt(a) for y, a in c.entered})
            if f := c.fill:
                v.update(
                    fill="1",
                    fill_kind=f.kind,
                    fill_from=str(f.start_age),
                    fill_to="" if f.end_age is None else str(f.end_age),
                    fill_change=pct(f.change),
                )
                v[{"bracket": "fill_bracket", "irmaa": "fill_irmaa", "aca": "fill_aca", "agi": "fill_agi"}[f.kind]] = txt(
                    f.value if f.kind in ("irmaa", "agi") else f.value * 100
                )
            v.update({f"cwd_{y}": txt(a) for y, a in c.withdrawals})
        b = build(v)
        if b.scenario != s or b.settings != st:
            raise ValueError(why)
        return v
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
