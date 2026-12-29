"""The Setup form: text values <-> Scenario (SPEC 11.1 editor scope). Pure, no I/O.

`values` is a dict of strings, one per input (what the browser sent). `build` turns it into a Scenario and Settings,
or into per-field messages; `values_of` is its inverse and refuses a scenario the form cannot show exactly.
"""

import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from functools import lru_cache

from engine import (
    AcaConfig,
    Account,
    Allocation,
    ClassReturns,
    IncomeStream,
    Inherited,
    MedicareConfig,
    Mix,
    Person,
    Scenario,
    Settings,
    SSBenefit,
    StateRules,
)
from engine.compare import Comparison, compare
from engine.conversions import Conversions, Fill, Schedule
from engine.tax import year_data

D = Decimal
BIG = D(10) ** 12
SLOTS = ("pension1", "pension2", "other1", "other2", "earned1", "earned2")  # SPEC 5.2: two pensions, two other, one earned each
CONV_YEAR = re.compile(r"conv_\d{4}")
# The mix table's rows: input slug, engine account name, label. Only the taxable row has a tax-exempt cell (SPEC 4.2).
MIX_ROWS = (
    ("tx", "taxable", "Taxable"),
    ("p1_ira", "P1 IRA", "Person 1 IRA"),
    ("p1_roth", "P1 Roth", "Person 1 Roth"),
    ("p2_ira", "P2 IRA", "Person 2 IRA"),
    ("p2_roth", "P2 Roth", "Person 2 Roth"),
    ("inh1", "Inherited 1", "Inherited IRA 1 (if in use)"),
    ("inh2", "Inherited 2", "Inherited IRA 2 (if in use)"),
)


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
        "conv_owner": "1",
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
    for pre in ("mx", "m2"):
        for slug, _, _ in MIX_ROWS:
            v.update({f"{pre}_{slug}_stocks": "60", f"{pre}_{slug}_bonds": "30" if slug == "tx" else "40"})
        v[f"{pre}_tx_te"] = "0"
    return v


DEFAULTS = _defaults()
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
)
FILL_KINDS = ("bracket", "irmaa", "aca", "agi")
FILL_RATES = ("10", "12", "22", "24", "32", "35")  # an ordinary rate with a top (SPEC 7.6.1: the top rate is refused)
CONV_KEYS = ("conv_mode", "conv_owner", "conv_amount", "conv_change", "conv_from", "conv_to")  # the Roth conversions tab owns these
CHOICES = {
    "people": ("1", "2"),
    "ret_method": ("a", "c"),
    "rebal": ("o", "t-r", "r-t"),
    "ss_case": ("primary", "alternate", "none"),
    "conv_mode": ("entered", "schedule", "none"),
    "conv_owner": ("1", "2"),
    "fill_kind": FILL_KINDS,
    "fill_bracket": FILL_RATES,
    "fill_irmaa": ("0", "1", "2", "3", "4"),
    "heirs_pattern": ("even", "rmd"),
    "inh1_owner": ("1", "2"),
    "inh2_owner": ("1", "2"),
    "inh1_rule": ("ten_year", "stretch"),
    "inh2_rule": ("ten_year", "stretch"),
    **{f"{s}_owner": ("1", "2") for s in SLOTS[:4]},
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


def is_conv_key(key: str) -> bool:
    """An input of the Roth conversions tab: its messages show there, not in Setup."""
    return bool(CONV_YEAR.fullmatch(key)) or key in CONV_KEYS or key.startswith("fill")


def clean(key: str, text: str) -> str:
    """A submitted value, kept only if it could be one: checkboxes and choices are snapped to their options."""
    text = text.strip()[:40]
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
    if kind in ("irmaa", "aca") and v["medicare"] != "1":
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


def build(v: dict[str, str]) -> Built:
    """Values -> Scenario and Settings, or the first message for every input that is wrong."""
    p = _Parse(v)
    n = int(v["people"])
    start = p.whole("start_year", 2026, 2100)
    years = p.whole("years", 1, 40)
    round_to = p.dec("round_to", D("0.01"), D(10000))
    ppl = [(p.whole(f"p{i}_birth", 1900, 2100), p.whole(f"p{i}_death", 0, 120, blank_ok=True)) for i in (1, 2)[:n]]
    for i, (b, dead) in enumerate(ppl, 1):
        if start and b and b > start:
            p._fail(f"p{i}_birth", "Born after the start year")
        if start and b and dead is not None and b + dead < start:
            p._fail(f"p{i}_death", "Death age is before the start year")
    people = tuple(Person(b or 1960, death_age=dead) for b, dead in ppl)
    inflation = p.pct("inflation", -10, 50)

    accounts = []
    for i in (1, 2)[:n]:
        for kind, label in (("ira", "IRA"), ("roth", "Roth")):
            accounts.append(Account(f"P{i} {label}", kind, p.dec(f"p{i}_{kind}") or D(0), p.pct(f"p{i}_{kind}_return") or D(0), i - 1))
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

    alloc = _allocation(p, v, {a.name for a in accounts})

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
    mode, fill_on = v["conv_mode"], v["fill"] == "1"
    if mode != "none" or fill_on:
        o = int(v["conv_owner"])
        sched, entered = None, []
        if o > n:
            p._fail("conv_owner", "Person 2 is not in the plan")
        elif mode == "schedule":
            a, ch = p.dec("conv_amount"), p.pct("conv_change")
            f0, t0 = p.whole("conv_from", 0, 120), p.whole("conv_to", 0, 120, blank_ok=True)
            if t0 is not None and f0 is not None and t0 < f0:
                p._fail("conv_to", "Ends before it starts")
            if not p.err:
                sched = Schedule(a, ch, f0, t0)
        elif mode == "entered":
            for y in range(start or 2027, (start or 2027) + (years or 1)):
                a = p.dec(f"conv_{y}") if v.get(f"conv_{y}", "").strip() else None
                if a:
                    entered.append((y, a))
        fill = _fill(p, v) if fill_on and o <= n else None
        if not p.err:
            conv = Conversions(f"P{o} IRA", f"P{o} Roth", entered=tuple(entered), schedule=sched, fill=fill)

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
    if v["aca"] == "1":  # SPEC 6.2: the credit uses the Medicare model's MAGI, so it lives inside it
        if v["medicare"] != "1":
            p._fail("aca", "Needs the Medicare model: turn it on under From 65")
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
                aca=aca,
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
            allocation=alloc,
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


def _medicare_values(m) -> dict[str, str]:
    if m is None:
        return {}
    a = m.aca
    aca = (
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
    return aca | dict(
        magi_2=txt(m.prior_magi[0]),
        magi_1=txt(m.prior_magi[1]),
        part_d="1" if m.part_d else "0",
        base_premiums="1" if m.base_premiums else "0",
        part_d_premium=txt(m.part_d_premium),
        irmaa_in_expenses="1" if m.irmaa_in_expenses else "0",
    )


def values_of(s: Scenario, st: Settings) -> dict[str, str]:
    """The values that build to `s` and `st`, or ValueError when the form cannot show them exactly."""
    why = "This scenario uses inputs the editor cannot show yet (events, SPIA, QCDs or state brackets)."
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
            for kind, label in (("ira", "IRA"), ("roth", "Roth")):
                a = acct[f"P{i} {label}"]
                v[f"p{i}_{kind}"], v[f"p{i}_{kind}_return"] = txt(a.balance), pct(a.rate)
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
        if s.allocation:
            v.update(_alloc_values(s.allocation))
        v["conv_mode"] = "none"
        if c := s.conversions:
            v["conv_owner"] = str(acct[c.source].owner + 1)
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
            if c.withdrawals:
                raise ValueError(why)
        b = build(v)
        if b.scenario != s or b.settings != st:
            raise ValueError(why)
        return v
    except (ValueError, KeyError, IndexError, AttributeError, TypeError, ArithmeticError):
        raise ValueError(why) from None
