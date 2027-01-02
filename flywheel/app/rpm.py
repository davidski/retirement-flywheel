"""RPM v26/v27 workbook import (SPEC 11.2): Setup inputs -> a scenario, plus what could not be mapped.

`scenario(cell, ...)` is pure (a cell getter in, a scenario out); `read(path)` opens the workbook with
openpyxl and keeps nothing from it but the scenario. Cell map: RPM v27,
the inverse of the milestone 6 case writer; v26 is read with the same map and flagged.
Ages in RPM are all "Your" age (person 1), so every schedule here is keyed to person 0.
"""

import re
from dataclasses import replace
from decimal import ROUND_HALF_UP
from decimal import Decimal as D
from typing import NamedTuple

import openpyxl

from flywheel.app import form
from flywheel.engine import (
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
    Spia,
    SSBenefit,
    StateRules,
    Withdrawal,
)
from flywheel.engine.compare import Settings
from flywheel.engine.conversions import Contribution, Conversions, Qcd, Schedule
from flywheel.engine.serialize import from_data, to_data
from flywheel.engine.tax import year_data

NAMES = {
    "ira1": "IRA 1",
    "roth1": "Roth 1",
    "ira2": "IRA 2",
    "roth2": "Roth 2",
    "conv": "Conversion Roth",
    "inh1": "Inherited 1",
    "inh2": "Inherited 2",
}
ORDER = tuple(NAMES.values())  # the editor's account order
HOSTS = ("taxable", "ira1", "ira2", "roth1", "roth2", "conv")  # rows 81-86 / 91-96 / 104-109, in order
ENTERED = range(344, 384)  # entered conversions (C) and conversion-account withdrawals (D), plan years 1-40


CATEGORIES = ("not imported", "changed", "check")  # the order the import report lists them in


class Flag(NamedTuple):
    category: str  # "not imported": input dropped; "changed": interpreted or overridden; "check": verify by hand
    ref: str  # the workbook cell, or the account the note is about
    message: str

    def __str__(self):
        return f"{self.ref}: {self.message}"


def grouped(flags) -> list[tuple[str, list[Flag]]]:
    """The flags by category in report order; categories with no flags are left out."""
    return [(c, g) for c in CATEGORIES if (g := [f for f in flags if f.category == c])]


def scenario(cell, version: str = "27", federal_index=None, schedule=None) -> tuple[Scenario, Settings, list[Flag]]:
    """Build the scenario from Setup cells. `cell("E39")` returns the cell's value (None when blank)."""
    flags = []

    def num(ref) -> D:
        v = cell(ref)
        if v in (None, ""):
            return D(0)
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise ValueError(f"Setup!{ref}: expected a number, got {v!r}")
        return D(str(v))

    def age(ref) -> int | None:
        v = num(ref)
        return int(v) if v else None

    def yes(ref) -> bool:
        return str(cell(ref) or "").strip().lower() == "y"

    def flag(on, category, ref, what):
        if on:
            flags.append(Flag(category, ref, what))

    if version != "27":
        flag(True, "check", "Readme!E1", f"RPM v{version} read with the v27 cell map; check every input against the workbook")
    start, years, age0 = age("E39"), age("E40"), age("E41")
    if not (start and years and age0):
        raise ValueError("Setup!E39:E41: first year, years to forecast and your age are required")
    b0 = start - age0
    yr = lambda a: None if a is None else b0 + a
    two = age("E42") is not None
    flag(
        two != (str(cell("E262") or "").strip().lower() == "m"),
        "changed",
        "Setup!E262",
        "filing status disagrees with the spouse age; followed the spouse age",
    )
    flag(age("F41") and age("F42"), "changed", "Setup!F41:F42", "both end ages set (RPM error F43); kept both")

    # RMD start ages: keep RPM's only where it differs from the birth-year table
    table = year_data(start)["rmd"]["start_age_by_birth_year"]
    births = [b0] + ([start - age("E42")] if two else [])
    owner = {
        "ira1": 1 if two and str(cell("F46")).strip().lower() == "s" else 0,
        "ira2": 1 if two and str(cell("F47")).strip().lower() == "s" else 0,
    }
    rmd = [None] * len(births)
    for name, r in (("ira1", 46), ("ira2", 47)):
        a, o = age(f"E{r}"), owner[name]
        if a and a != max(x for by, x in table if by <= births[o]):
            if rmd[o] not in (None, a):
                flag(True, "changed", f"Setup!E{r}", f"two RMD start ages for one person; kept {rmd[o]}")
            rmd[o] = rmd[o] or a
    people = tuple(Person(b, rmd_start_age=rmd[i], death_age=age(f"F{41 + i}")) for i, b in enumerate(births))

    # allocation and returns
    method, mode = str(cell("E76") or "a").strip().lower(), str(cell("E77") or "o").strip().lower()
    growth, exempt = num("E273"), num("E274")
    net = growth - exempt
    # RPM rounds both shares to 2 decimals before using them (Setup F277, G276)
    qualified = (num("E277") / net).quantize(D("0.01"), ROUND_HALF_UP) if net else D(0)
    undistributed = (1 - num("E276") / net).quantize(D("0.01"), ROUND_HALF_UP) if net else D(0)
    # E276/E277 can exceed net growth in the workbook; shares must stay 0 to 1
    clamp = lambda v: min(max(v, D(0)), D(1))
    flag(clamp(qualified) != qualified, "changed", "Setup!E277", f"qualified share {qualified} outside 0 to 1; used {clamp(qualified)}")
    flag(
        clamp(undistributed) != undistributed,
        "changed",
        "Setup!E276",
        f"undistributed share {undistributed} outside 0 to 1; used {clamp(undistributed)}",
    )
    qualified, undistributed = clamp(qualified), clamp(undistributed)
    has_change = age("E102") is not None
    if method == "c":

        def mixes(first):
            return {
                n: Mix(num(f"E{first + k}"), num(f"F{first + k}"), num(f"G{first + k}") if n == "taxable" else D(0))
                for k, n in enumerate(HOSTS)
            }

        allocation = Allocation(
            method="c",
            mode=mode,
            returns=ClassReturns(num("G81"), num("G82"), num("G83"), num("G84")),
            mixes=mixes(91),
            target=num("E99") if mode != "o" else None,
            change_age=age("E102"),
            mixes_after=mixes(104) if has_change else None,
            target_after=num("E112") if has_change and mode != "o" else None,
            undistributed_share=undistributed,
        )
    else:
        flag(method != "a", "changed", "Setup!E76", f"unknown return method {method!r}; used account rates (a)")
        flag(has_change, "changed", "Setup!E102", "an allocation change age applies only to method c; ignored")
        te = (exempt / growth).quantize(D("0.0001"), ROUND_HALF_UP) if growth else D(0)  # stored percentages keep 2 decimals
        allocation = Allocation(method="a", tax_exempt_share=te, undistributed_share=undistributed) if te or undistributed else None

    # accounts
    def flows(rows):
        out = []
        for r in rows:
            if amt := num(f"E{r}"):
                out.append(Withdrawal(amt, num(f"F{r}"), age(f"G{r}") or 0, age(f"H{r}")))
        return tuple(out)

    def contribution(r):
        amt = num(f"E{r}")
        return Contribution(amt, num(f"F{r}"), age(f"G{r}") or 0, age(f"H{r}")) if amt else None

    convert = yes("E28")
    rates = {n: num(f"E{81 + k}") for k, n in enumerate(HOSTS)}
    specs = (  # name, kind, balance cell, withdrawal rows, contribution row
        ("ira1", "ira", "E65", (205, 206), 199),
        ("ira2", "ira", "E66", (208,), 200),
        ("roth1", "roth", "E67", (211, 212), 201),
        ("roth2", "roth", "E68", (213,), None),
    )
    accounts = []
    for name, kind, bal, wrows, crow in specs:
        w, c = flows(wrows), crow and contribution(crow)
        if num(bal) or w or c or two or name in ("ira1", "roth1"):  # the editor's layout: slot 1 always, all four for a couple
            o = owner.get(name, 1 if name == "roth2" and two else 0)
            flag(o and (w or c), "changed", name, "RPM schedules use your age; the spouse-owned account's schedule is kept as is")
            accounts.append(Account(name, kind, num(bal), rates[name], owner=o, withdrawals=w, contribution=c or None))
    flag(num("E69"), "not imported", "Setup!E69", "RPM ignores a Roth Conversion opening balance (V30)")
    if convert:
        accounts.append(Account("conv", "roth", D(0), rates["conv"], owner=owner["ira1"]))
    sched = schedule or Inherited.__dataclass_fields__["schedule"].default
    for n, col, row in ((1, "E", 48), (2, "F", 49)):
        w = flows((215 + n,))  # rows 216-217: scheduled withdrawals, your age like the owners' schedules
        if not (yes(f"{col}241") and num(f"{col}243")):
            flag(
                w,
                "not imported",
                f"Setup!E{215 + n}:H{215 + n}",
                f"inherited IRA {n} is not in the plan; its scheduled withdrawal is left out",
            )
            continue
        rule = "ten_year" if str(cell(f"{col}245")).strip().lower() == "t" else "stretch"
        year, first = yr(age(f"{col}244")) or start, age(f"E{row}")
        if year == start and rule == "stretch":  # RPM holds it in the start balance; its first RMD age is entered (7.4)
            year -= 1  # not for ten_year: RPM's entry 1 in plan year 1 is the V48 error, so that arrives at year end
        o = int(two and str(cell(f"F{row}") or "").strip().lower() == "s")  # the heir; E48/E49 is the heir's first RMD age
        inh = Inherited(year, rule, None if first == year + 1 - people[o].birth_year else first, sched)  # None: the engine's default
        flag(o and w, "changed", f"inh{n}", "RPM schedules use your age; the spouse-owned account's schedule is kept as is")
        accounts.append(Account(f"inh{n}", "ira", num(f"{col}243"), rates[f"ira{n}"], owner=o, withdrawals=w, inherited=inh))
    flag(
        num("E70"),
        "not imported",
        "Setup!E70",
        "inherited IRA start balance is not read; enter inherited IRAs in the events section (E241:F245)",
    )
    if allocation and allocation.method == "c":  # RPM: inherited IRA n follows IRA n's mix
        keep = {a.name for a in accounts} | {"taxable"}
        pick = lambda m: {**{n: x for n, x in m.items() if n in keep}, **{f"inh{i}": m[f"ira{i}"] for i in (1, 2) if f"inh{i}" in keep}}
        allocation = replace(allocation, mixes=pick(allocation.mixes), mixes_after=allocation.mixes_after and pick(allocation.mixes_after))

    # Social Security: the primary set (rows 127-135) and the alternative set (rows 138-145, the same layout 11 rows down)
    fra_table = year_data(start)["household"]["social_security"]["fra_months_by_birth_year"]

    def benefits(shift):
        out, firsts = [], {}  # firsts: person -> RPM's months in the first benefit year
        for i, r in enumerate((127 + shift, 128 + shift)[: len(people)]):
            if pia := num(f"E{r}"):
                fra = age(f"F{r}")
                default = max(m for by, m in fra_table if by <= people[i].birth_year)
                first = age(f"J{r}") or 12
                started = yes(f"E{130 + shift}") and age(f"G{r}") == start - people[i].birth_year  # RPM: entered amount used as is (ss R4)
                out.append(
                    SSBenefit(
                        i,
                        pia=pia,
                        claim_age=age(f"G{r}") or 67,
                        fra_months=None if fra is None or fra * 12 == default else fra * 12,
                        cola=num(f"E{129 + shift}"),
                        extra=num(f"E{r + 5}"),
                        extra_start=age(f"G{r + 5}") or 0,
                        extra_end=age(f"H{r + 5}"),
                        current=pia if started else None,
                    )
                )
                firsts[i] = first
        return tuple(out), firsts

    (ss, m1), (ss_alt, m2) = benefits(0), benefits(11)
    # First-year months map as older scenario files do (SPEC 9): the birth month is 13 - the primary months (the alternate's when
    # only it holds the person's benefit); claiming ages stay.
    people = tuple(replace(p, birth_month=13 - (m2 | m1).get(i, 12)) for i, p in enumerate(people))
    flag(
        any(b.current is None and b.owner in m1 and m1[b.owner] != m2[b.owner] for b in ss_alt),
        "changed",
        "Setup!J138:J139",
        "the alternative set's first-year months differ from the primary set's; its first-year payment now follows the birth month",
    )
    for shift, tag, bens in ((0, "", ss), (11, "alternative ", ss_alt)):
        flag(
            yes(f"E{130 + shift}") and (bens or not shift) and not any(b.current is not None for b in bens),
            "check",
            f"Setup!E{130 + shift}",
            f"{tag}benefits started, but no start age equals the person's age (RPM shows an error)",
        )
    alt_cut = (num("E145"), age("F145")) if num("E145") and age("F145") else None
    use_alt = yes("E29")
    spousal = "E142" if use_alt and ss_alt else "E131"  # the plan's set; the baseline shares the setting
    flag(
        two and ss_alt and yes("E142") != yes("E131"),
        "changed",
        "Setup!E142",
        f"automatic spousal benefits are one setting for both sets; followed {spousal}",
    )
    flag(
        any(b.extra and b.cola != num("E129") for b in ss_alt),
        "changed",
        "Setup!E143:E144",
        "RPM escalates the alternative additional benefits at the SS COLA (E129), not E140; the engine uses E140",
    )

    # income streams
    incomes = tuple(
        IncomeStream(kind, num(f"E{r}"), num(f"F{r}"), age(f"G{r}") or 0, age(f"H{r}"), 0)
        for kind, r in (("pension", 119), ("pension", 120), ("other", 121), ("other", 122))
        if num(f"E{r}")
    )

    # state tax: column E is the current state, G the one moved to at age H283 (F and H hold the bracket limits)
    def state(name, c, lim):
        if str(cell("E281") or "percent").strip().lower().startswith("b"):  # one method for both states
            rows = [r for r in (299, 300, 301) if num(f"{c}{r}")]
            lows = [D(0)] + [num(f"{lim}{r}") for r in rows[:-1]]
            kind = dict(brackets=tuple(zip(lows, (num(f"{c}{r}") for r in rows)))) if rows else dict(flat_rate=D(0))
        else:
            kind = dict(flat_rate=num(f"{c}283"), flat_base="agi" if str(cell(f"{c}292") or "a").strip().lower() == "a" else "taxable")
        include = (
            ("ss", D(1) if yes(f"{c}286") else D(0)),
            ("pension1", num(f"{c}287")),
            ("exempt_interest", num(f"{c}289")),
            ("ira", num(f"{c}290")),
        )
        return StateRules(
            name,
            **kind,
            deduction="itemized" if str(cell(f"{c}295") or "s").strip().lower() == "i" else "standard",
            standard_deduction=num(f"{c}296"),
            exemption=num(f"{c}297"),
            escalation=num(f"{c}291"),
            include=tuple((k, v) for k, v in include if v != (D(0) if k == "exempt_interest" else D(1))),
        )

    states = (state("State", "E", "F"),)
    move_year = None
    if age("H283"):  # the first plan year, if the move age has passed
        states += (state("State 2", "G", "H"),)
        move_year = max(start, yr(age("H283")))

    # Roth conversions
    conversions = None
    if convert:
        cents = lambda ref: num(ref).quantize(
            D("0.01"), ROUND_HALF_UP
        )  # RPM's entered amounts are often formula results with fractions of a cent, kept to the cent
        withdrawals = tuple((start + k, cents(f"D{r}")) for k, r in enumerate(ENTERED) if cents(f"D{r}"))
        if str(cell("E329") or "e").strip().lower() == "c":
            sc = Schedule(num("E332"), num("E333"), age("E334") or 0, age("E335"))
            conversions = Conversions("ira1", "conv", schedule=sc, withdrawals=withdrawals)
        else:
            entered = tuple((start + k, cents(f"C{r}")) for k, r in enumerate(ENTERED) if cents(f"C{r}"))
            conversions = Conversions("ira1", "conv", entered=entered, withdrawals=withdrawals)
        flag(num("F332"), "not imported", "Setup!F332:F335", "calculated conversion-account withdrawals are not imported")

    # Medicare: RPM always works out IRMAA; E185 says whether it is a living expense
    medicare = MedicareConfig(prior_magi=(num("E182"), num("F182")), part_d=num("E181") > 0, irmaa_in_expenses=yes("E185"))

    # the annuity, then the features with no import yet
    spia = funding = None  # Setup rows 150-152: RPM has one, on only when its price and purchase age are both nonzero
    if num("E150") and age("G150") is not None:
        funding = {"t": "taxable", "i": "ira1", "r": "roth1"}.get(str(cell("E151") or "t").strip().lower())
        if funding is None:
            flag(True, "changed", "Setup!E151", f"unknown SPIA funding {str(cell('E151'))!r}; used the taxable account")
            funding = "taxable"
        if funding == "ira1" and owner["ira1"]:  # RPM's SPIA ages are person 1's; the engine's are its annuitant's, who must own the IRA
            flags.append(Flag("not imported", "Setup!E151", "the SPIA is funded from IRA 1, which is person 2's; left out"))
            funding = None
    if funding:
        buy = age("G150")
        entered = age("G151") or buy
        first = max(entered, buy)  # blank: starts when bought; RPM's income row can start earlier, the engine's cannot
        end, die = age("G152"), age("F41")
        bad = (  # the engine refuses these (or buys nothing), where RPM runs them: leave the SPIA out rather than stop the import
            ("E150", num("E150") < 0, "the price is negative"),
            ("G150", buy < 0, "the purchase age is negative"),
            ("I150", num("I150") < 0, "the income is negative"),
            ("I151", num("I151") <= -1, "the COLA is -100% or lower"),
            ("I152", not 0 <= num("I152") <= 1, "the exclusion ratio is outside 0 to 1"),
            ("G152", end is not None and end < first, f"the SPIA ends at {end}, before it starts at {first}"),
            ("F41", die is not None and die < buy, f"you die at {die}, before the purchase age {buy} (RPM buys and pays anyway)"),
        )
        if any(why for _, why, _ in bad):
            flags.extend(Flag("not imported", f"Setup!{c}", f"{m}; the SPIA is left out") for c, why, m in bad if why)
        else:
            flag(
                entered < buy,
                "changed",
                "Setup!G151",
                f"SPIA payments start at {entered}, before the purchase age {buy}; started at {buy}",
            )
            flag(
                True,
                "changed",
                "Setup!I150",
                "RPM pays the SPIA to the end of the plan even after your death; kept by paying all of it to the survivor",
            )
            flag(
                num("I152") and funding != "taxable",
                "changed",
                "Setup!I152",
                "an exclusion ratio applies only to a taxable-funded SPIA; ignored",
            )
            ratio = num("I152") if funding == "taxable" else D(0)
            spia = Spia(num("E150"), funding, buy, first, num("I150"), end, num("I151"), ratio, annuitant=0, survivor=D(1))
    qcds = []  # Setup rows 249-254: two streams (E, F); D249 switches both on or off, here each stream's Include box
    for col in "EF":
        src, amount, first, yrs = (str(cell(f"{col}250") or "").strip().lower(), num(f"{col}253"), age(f"{col}251"), age(f"{col}254"))
        if not (amount and first is not None and yrs):
            continue
        name = {"i1": "ira1", "i2": "ira2", "h1": "inh1", "h2": "inh2"}.get(src)
        who = next((a.owner for a in accounts if a.name == name), None)
        if who is None:
            flags.append(
                Flag("not imported", f"Setup!{col}250:{col}254", f"QCD source {src!r} is not an IRA in the plan; the stream is left out")
            )
            continue
        if who:  # RPM's first age is your age; the engine's is the IRA owner's
            first = max(0, b0 + first - births[who])
        qcds.append(Qcd(name, first, amount, yrs, yes("D249")))
    flag(
        yes("D249") and qcds,
        "check",
        "Setup!D249",
        "RPM pays QCDs with no age test, annual limit, or offset and leaves the IRA balance alone; the engine applies them (V24)",
    )
    events = []  # Setup rows 241-244: cash inheritances (E, F), asset sales (G, H), expenditures (I, J); RPM adds them untaxed
    for col in "EFGHIJ":
        amount, at = abs(num(f"{col}242")), age(f"{col}244")
        if not (yes(f"{col}241") and amount and at is not None):
            continue
        heir = col in "EF" and two and str(cell("F48" if col == "E" else "F49") or "").strip().lower() == "s"
        label = "" if col in "EF" else str(cell(f"{col}243") or "").strip()[:120]
        out = col in "IJ"
        events.append(Event(at, int(heir), cash_in=D(0) if out else amount, cash_out=amount if out else D(0), label=label))
    flag(yes("E33"), "not imported", "Setup!E33", "future federal rate changes are not imported")
    # base-case adjustments (rows 221-224): added to a plan withdrawal (rows 205-206, 208) in the baseline, on its growth and ages
    base_adjust = []
    for r, name, plan_row, rows in ((221, "ira1", 205, (205, 206)), (222, "ira1", 206, (205, 206)), (224, "ira2", 208, (208,))):
        if not (amt := num(f"E{r}")):
            continue
        ref = f"Setup!E{r}:H{r}"
        if not num(f"E{plan_row}"):
            flag(True, "not imported", ref, f"there is no plan withdrawal in row {plan_row} to adjust; left out")
            continue
        base_adjust.append((name, sum(1 for x in rows if x < plan_row and num(f"E{x}")), amt))
        # RPM's adjustment row drives the whole baseline withdrawal: a blank F/G/H there means 0 growth, start age 0, no end
        mine = (num(f"F{r}"), age(f"G{r}") or 0, age(f"H{r}"))
        own = (num(f"F{plan_row}"), age(f"G{plan_row}") or 0, age(f"H{plan_row}"))
        flag(
            mine != own,
            "changed",
            ref,
            f"the adjustment follows the plan withdrawal's growth and ages (row {plan_row}), not these",
        )
    flag(
        base_adjust and yes("I30"),
        "check",
        "Setup!E221:E224",
        "automatic withdrawals already size the baseline, so the base-case adjustments may not be needed",
    )

    temp = num("E177")
    s = Scenario(
        start_year=start,
        years=years,
        people=people,
        accounts=tuple(accounts),
        taxable_balance=num("E64"),
        taxable_return=rates["taxable"],
        qualified_share=qualified,
        living_expenses=num("E173"),
        inflation=num("F173"),
        steps=((age("G173"), num("H173")),) if age("G173") and num("H173") else (),
        spia=spia,
        events=tuple(events),
        qcds=tuple(qcds),
        temporary_expenses=(Expense(temp, yr(age("F177")) or start, yr(age("G177")) or start + years - 1),) if temp else (),
        auto_withdrawals=yes("I30"),
        base_withdrawal_adjust=tuple(base_adjust),
        taxable_minimum=num("I29"),
        round_to=num("I28") or D(100),
        federal_index=D(str(federal_index)) if federal_index is not None else D(0),
        exclude_taxes=yes("E32"),
        parity=True,  # reproduce RPM's quirks; turn off to use the engine's own rules
        single_year=age("E264"),  # a year, despite the helper's name
        ss=ss,
        ss_alt=ss_alt,
        ss_alt_cut=alt_cut,
        ss_case="alternate" if use_alt else "primary",
        ss_spousal=two and yes(spousal),  # RPM replaces the own benefit; the engine adds the excess (V4)
        ss_cut=(num("E134"), age("F134")) if num("E134") and age("F134") else None,
        ss_tax_ends=age("E135"),
        incomes=incomes,
        states=states,
        state_move_year=move_year,
        conversions=conversions,
        medicare=medicare,
        itemized=num("E267"),
        itemized_change=num("E268"),
        itemized_end_year=yr(age("E269")) if num("E267") else None,
        allocation=allocation,
    )
    s = from_data(Scenario, _named(to_data(s)))
    s = replace(s, accounts=tuple(sorted(s.accounts, key=lambda a: ORDER.index(a.name))))
    settings = Settings(discount_rate=num("I31") or Settings().discount_rate)
    try:  # store percentages as the editor does, to 2 decimals (a 3.125% rate becomes 3.13%), so the import stays editable
        b = form.build(form.values_of(s, settings))
        s, settings = b.scenario, b.settings
    except ValueError:
        pass  # inputs the editor cannot show: the scenario opens read-only and keeps the workbook's values
    return s, settings, flags


def _named(x):
    """RPM's account names -> the editor's, everywhere a name is referenced."""
    if isinstance(x, str):
        return NAMES.get(x, x)
    if isinstance(x, list):
        return [_named(y) for y in x]
    if isinstance(x, dict):
        return {NAMES.get(k, k): _named(y) for k, y in x.items()}
    return x


def read(path) -> tuple[Scenario, Settings, list[Flag]]:
    """Read an RPM v26/v27 workbook (.xlsm/.xlsx)."""
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True, keep_links=False)
    try:
        if "Setup" not in wb.sheetnames:
            raise ValueError("no Setup sheet; not an RPM workbook")
        m = re.search(r"Version\s+(\d+)", str(wb["Readme"]["E1"].value or "")) if "Readme" in wb.sheetnames else None
        if not m or m[1] not in ("26", "27"):
            raise ValueError("not an RPM v26 or v27 workbook (Readme!E1)")
        setup = wb["Setup"]
        grid = {c.coordinate: c.value for row in setup.iter_rows(max_row=ENTERED[-1], max_col=10) for c in row if hasattr(c, "coordinate")}
        tt = wb["Tax Tables"] if "Tax Tables" in wb.sheetnames else None
        index = tt["D10"].value if tt else None
        sched = (
            tuple(D(str(setup[f"O{r}"].value)) for r in range(241, 251))
            if all(isinstance(setup[f"O{r}"].value, (int, float)) for r in range(241, 251))
            else None
        )
    finally:
        wb.close()
    s, settings, flags = scenario(grid.get, m[1], index, sched)
    if index is None:
        flags.append(Flag("check", "Tax Tables!D10", "federal indexing rate not found; set to 0"))
    return s, settings, flags
