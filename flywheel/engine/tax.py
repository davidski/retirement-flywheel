"""Reference data, rounding (SPEC 3.2), indexing (8.1) and federal tax (8) for a single filer."""

import copy
import functools
import tomllib
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

D = Decimal
HUNDRED, FIFTY = D(100), D(50)
DATA_DIR = Path(__file__).parent.parent / "data"
DATA_YEARS = sorted(int(p.stem) for p in DATA_DIR.glob("*.toml"))


def rnd(x: Decimal, unit: Decimal) -> Decimal:
    """Nearest multiple of `unit`, halves away from zero (SPEC 3.2)."""
    return (x / unit).quantize(D(1), ROUND_HALF_UP) * unit


@functools.cache
def _parse_year(year: int) -> dict:
    return tomllib.loads((DATA_DIR / f"{year}.toml").read_text(encoding="utf-8"), parse_float=D)


def load_year(year: int) -> dict:
    """The year's data file, parsed once per process; a fresh copy each call, since year_data indexes it in place."""
    return copy.deepcopy(_parse_year(year))


@dataclass(frozen=True)
class LawChange:
    """A scheduled federal tax-law change (SPEC 8 step 6). From `year` on, the figures given replace the reference
    figures, stated in `year`'s dollars and indexed from there (8.1). `()` and None keep the reference figure."""

    year: int
    rates: tuple[Decimal, ...] = ()  # the seven ordinary rates, both filing statuses
    tops_single: tuple[Decimal, ...] = ()  # tops of ordinary brackets 1-6 (the seventh has none)
    tops_mfj: tuple[Decimal, ...] = ()
    deduction_single: Decimal | None = None  # standard deduction, before the 65+ additions
    deduction_mfj: Decimal | None = None

    def valid(self) -> bool:
        tops = lambda t: len(t) in (0, 6) and all(0 < a < b for a, b in zip(t, t[1:])) and all(x > 0 for x in t)
        return (
            len(self.rates) in (0, 7)
            and all(0 <= r < 1 for r in self.rates)
            and tops(self.tops_single)
            and tops(self.tops_mfj)
            and all(x is None or x >= 0 for x in (self.deduction_single, self.deduction_mfj))
        )


def _apply_law(f: dict, law: LawChange, n: int, up: Decimal, unit: Decimal) -> None:
    """Replace the federal figures with the law's, indexed `n` years from it by the same rounding as 8.1."""
    for st, tops in (("single", law.tops_single), ("mfj", law.tops_mfj)):
        rates = law.rates or [r for _, r in f["brackets"][st]]
        los = [D(0), *tops] if tops else [lo for lo, _ in f["brackets"][st]]
        for _ in range(n if tops else 0):  # kept tops are already indexed
            los = [rnd(lo * up, unit) for lo in los]
        f["brackets"][st] = [[lo, r] for lo, r in zip(los, rates)]
    for st, x in (("single", law.deduction_single), ("mfj", law.deduction_mfj)):
        if x is not None:
            for _ in range(n):
                x = rnd(x * up, FIFTY)
            f["standard_deduction"][st] = x


@functools.lru_cache(maxsize=1024)
def year_data(year: int, index_rate: Decimal = D(0), round_to: Decimal = HUNDRED, law: LawChange | None = None) -> dict:
    """Reference data for `year`: its file if one exists, else the last file indexed (SPEC 8.1).

    Indexed: standard deduction, 65+ additions, ordinary bracket tops, LTCG thresholds.
    Not indexed: Social Security and NIIT thresholds, the OBBBA amount, RMD tables.
    Each year builds on the prior year's rounded figures, except the 65+ addition,
    which compounds the last data year's amount (SPEC 3.2).
    A law change replaces its figures from its year on (8 step 6), in data years too.
    Cached: callers share the returned dict and must not change it.
    """
    last = DATA_YEARS[-1]
    d = load_year(min(year, last))
    if year > last:
        _index(d, year, last, index_rate, round_to)
    if law and year >= law.year:
        _apply_law(d["federal"], law, year - law.year, 1 + index_rate, min(round_to, HUNDRED))
    return d


def _index(d: dict, year: int, last: int, index_rate: Decimal, round_to: Decimal) -> None:
    """Index `d` (the last data year's figures, in place) to `year`."""
    f, unit, up = d["federal"], min(round_to, HUNDRED), 1 + index_rate
    add65 = dict(f["additional_65"])
    for n in range(1, year - last + 1):
        f["standard_deduction"]["single"] = rnd(f["standard_deduction"]["single"] * up, FIFTY)
        f["standard_deduction"]["mfj"] = 2 * f["standard_deduction"]["single"]  # IRC 63(c)(2)(A): 200% of single
        for k, v in add65.items():
            f["additional_65"][k] = rnd(v * up**n, FIFTY)
        for status in ("single", "mfj"):
            f["brackets"][status] = [[rnd(lo * up, unit), rate] for lo, rate in f["brackets"][status]]
            f["qdcg"][status] = {k: rnd(v * up, unit) for k, v in f["qdcg"][status].items()}
        sc = f["salt_cap"]  # by law, not by the indexing rate: 101% a year through 2029, then the floor
        if last + n <= sc["growth_through"]:
            sc["cap"], sc["threshold"] = sc["cap"] * (1 + sc["growth"]), sc["threshold"] * (1 + sc["growth"])
        else:
            sc["cap"] = sc["floor"]
    d["year"] = year


@dataclass(frozen=True)
class StateTax:
    """State tax detail (SPEC 8.2); all zero when the scenario has no state."""

    agi: Decimal = D(0)
    deduction: Decimal = D(0)
    exemption: Decimal = D(0)
    taxable_income: Decimal = D(0)
    tax: Decimal = D(0)


@dataclass(frozen=True)
class Tax:
    agi: Decimal
    deduction: Decimal
    taxable_income: Decimal
    ordinary_taxable: Decimal
    ordinary_tax: Decimal
    qd_taxed_0: Decimal  # qualified dividends/LTCG in the 0% band
    qd_tax: Decimal
    niit: Decimal
    total: Decimal  # federal, plus state tax when the scenario has a state (SPEC 8.2)
    state: StateTax = StateTax()  # state detail; its tax is inside `total`
    penalty: Decimal = D(0)  # 10% early-withdrawal penalty (SPEC 8.4); inside `total`, not in the bracket tax lines


def federal_tax(
    d: dict,
    age: int,
    ordinary: Decimal,
    qd: Decimal,
    nii: Decimal,
    round_to: Decimal,
    *,
    mfj: bool = False,
    ages: tuple[int, ...] | None = None,
    itemized: Decimal = D(0),
    foreign: Decimal = D(0),
    state_tax: Decimal = D(0),
) -> Tax:
    """Single or joint filer (`mfj`; `ages` = ages of the living filers, default `(age,)`). `ordinary` is ordinary income before the deduction (interest, IRA
    distributions, ...); `qd` is qualified dividends/LTCG; `nii` is net investment income
    for NIIT (interest + qd). `itemized` replaces the standard deduction when larger (SPEC 8 step 3);
    `foreign` is excluded foreign income, in the senior-deduction, SALT-cap and NIIT MAGI. `state_tax` is the year's
    state income tax, allocated to NII when itemizing (step 5)."""
    r = lambda x: rnd(x, round_to)
    fed = d["federal"]
    agi = ordinary + qd

    st = "mfj" if mfj else "single"
    n65 = sum(1 for a in (ages if ages is not None else (age,)) if a >= 65)  # each person's own age
    deduction = fed["standard_deduction"][st]
    if n65:
        deduction += fed["additional_65"]["married_each" if mfj else "unmarried"] * n65
    itemizing = itemized > deduction
    deduction = max(deduction, itemized)  # the 65+ additions are part of the standard deduction
    if n65:
        sd = fed["senior_deduction"]
        if sd["first_year"] <= d["year"] <= sd["last_year"]:
            senior = sd["per_person"]
            over = max(D(0), agi + foreign - sd["phase_out_threshold"][st])  # MAGI = AGI + excluded foreign income
            senior = max(D(0), senior - sd["phase_out_rate"] * over)  # each person's amount is reduced
            deduction += senior * n65
    deduction = r(deduction)
    taxable_income = max(D(0), agi - deduction)

    qd_split = max(D(0), min(qd, taxable_income))
    ordinary_taxable = taxable_income - qd_split

    brackets = fed["brackets"][st]
    ordinary_tax = D(0)
    for i, (lo, rate) in enumerate(brackets):
        hi = brackets[i + 1][0] if i + 1 < len(brackets) else None
        top = ordinary_taxable if hi is None else min(ordinary_taxable, hi)
        ordinary_tax += r(max(D(0), top - lo) * rate)

    zero_top, fifteen_top = fed["qdcg"][st]["zero_top"], fed["qdcg"][st]["fifteen_top"]
    base, top = ordinary_taxable, ordinary_taxable + qd_split
    in0 = max(D(0), min(top, zero_top) - base)
    in15 = max(D(0), min(top, fifteen_top) - max(base, zero_top))
    in20 = qd_split - in0 - in15
    qd_tax = r(in15 * D("0.15")) + in20 * D("0.20")  # the 20% tier is not rounded (SPEC 3.2)

    if itemizing and state_tax > 0 and agi > 0:  # step 5: state tax allocated to NII, within the SALT cap
        sc = fed["salt_cap"]
        cap = max(sc["floor"], sc["cap"] - sc["phase_down"] * max(D(0), agi + foreign - sc["threshold"]))
        nii = max(D(0), nii - min(state_tax, cap) * min(D(1), nii / agi))
    niit = r(fed["niit"]["rate"] * max(D(0), min(nii, agi + foreign - fed["niit"][st])))
    total = ordinary_tax + qd_tax + niit
    return Tax(agi, deduction, taxable_income, ordinary_taxable, ordinary_tax, in0, qd_tax, niit, total)
