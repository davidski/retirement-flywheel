"""Medicare Part B/D premiums, IRMAA (SPEC 6.1) and ACA eligibility flags (SPEC 6.2)."""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache

from .tax import DATA_DIR, load_year, rnd

D = Decimal
TENTH, ONE, TEN = D("0.1"), D(1), D(10)
MONTHS = 12
ACA_LOW, ACA_HIGH = D(1), D(4)  # 100% and 400% of the poverty guideline (SPEC 6.2)


@dataclass(frozen=True)
class AcaConfig:
    """Premium tax credit inputs (SPEC 6.2), `Scenario.aca`. The Scenario checks the person counts."""

    benchmark: tuple[Decimal, ...]  # per person: annual second-lowest-cost silver premium in plan year 1; 0 = not on the marketplace
    growth: Decimal = D(0)  # yearly escalation of each person's benchmark
    entered: tuple[
        tuple[int, int, Decimal], ...
    ] = ()  # (year, person, annual benchmark): replaces that year's figure, later years grow from it
    in_expenses: bool = False  # the net premium is a living expense; off: reported only

    def __post_init__(self):
        keys = [(y, i) for y, i, _ in self.entered]
        if not (
            len(self.benchmark) in (1, 2)
            and all(b >= 0 for b in self.benchmark)
            and self.growth > -1
            and len(set(keys)) == len(keys)
            and all(0 <= i < len(self.benchmark) and a >= 0 for _, i, a in self.entered)
        ):
            raise ValueError(f"invalid aca config: {self}")


@dataclass(frozen=True)
class MedicareConfig:
    """Medicare inputs (SPEC 6, 6.1). A Scenario with `medicare=None` models none of it."""

    prior_magi: tuple[Decimal, Decimal] = (D(0), D(0))  # Medicare MAGI 2 and 1 years before plan year 1; 0 = no surcharge
    part_d: bool = False  # includes the Part D surcharge increment
    part_d_premium: Decimal = D(0)  # monthly plan premium per person in plan year 1 dollars (base line only)
    base_premiums: bool = False  # separate base Part B/D premium line; off = assumed inside living expenses
    irmaa_in_expenses: bool = True  # off: the surcharge is reported only
    excluded_foreign_income: tuple[tuple[int, Decimal], ...] = ()  # (year, amount) added to Medicare MAGI (and the ACA's, 6.2)

    def __post_init__(self):
        years = [y for y, _ in self.excluded_foreign_income]
        if not (
            len(self.prior_magi) == 2
            and self.part_d_premium >= 0
            and len(set(years)) == len(years)
            and all(a >= 0 for _, a in self.excluded_foreign_income)
        ):
            raise ValueError(f"invalid medicare config: {self}")


@dataclass(frozen=True)
class Table:
    single: tuple[Decimal, ...]
    mfj: tuple[Decimal, ...]
    inc_b: tuple[Decimal, ...]  # monthly Part B increment of each tier over the one below
    inc_d: tuple[Decimal, ...]
    base_b: Decimal  # standard monthly Part B premium


def _last_year() -> int:
    return max(int(p.stem) for p in DATA_DIR.glob("*.toml"))


def _diffs(totals):
    return tuple(t - p for t, p in zip(totals, (D(0), *totals)))


@lru_cache
def medicare_table(year: int, inflation: Decimal) -> Table:
    """IRMAA tiers for `year`: its data file, else the last file indexed at the living-expense inflation
    rate (SPEC 6.1), each year from the prior rounded figure: thresholds to $0.10, monthly increments
    to $1 (SPEC 3.2); the standard Part B premium to $0.10. The top tier is indexed too: its $500,000
    ($750,000 joint) is fixed through 2027 and indexed from 2028 (42 U.S.C. 1395r(i)(5)(C)), and the data
    files cover the fixed years."""
    last = _last_year()
    m = load_year(min(year, last))["medicare"]
    t = Table(tuple(m["single"]), tuple(m["mfj"]), _diffs(m["part_b"]), _diffs(m["part_d"]), m["part_b_base"])
    up = 1 + inflation
    for _ in range(year - last):
        t = Table(
            tuple(rnd(x * up, TENTH) for x in t.single),
            tuple(rnd(x * up, TENTH) for x in t.mfj),
            tuple(rnd(x * up, ONE) for x in t.inc_b),
            tuple(rnd(x * up, ONE) for x in t.inc_d),
            rnd(t.base_b * up, TENTH),
        )
    return t


def tier_of(thresholds, magi: Decimal) -> int:
    """Tiers passed: strictly above each threshold (equal stays below); the top tier at or above its own,
    as CMS prints it (SPEC 6.1)."""
    return sum(magi > x for x in thresholds[:-1]) + (magi >= thresholds[-1])


def medicare_magi(agi, tax_exempt, foreign, round_to) -> Decimal:
    """AGI + tax-exempt interest + excluded foreign income (SPEC 6.1); non-taxable Social Security is left out."""
    return rnd(agi + tax_exempt + foreign, round_to)


@lru_cache
def poverty_guideline(year: int, size: int, index_rate: Decimal) -> Decimal:
    """HHS guideline for household size 1 or 2; after the last data year, indexed at the federal rate to $10."""
    last = _last_year()
    g = load_year(min(year, last))["aca"]["poverty_guideline"][str(size)]
    for _ in range(year - last):
        g = rnd(g * (1 + index_rate), TEN)
    return D(g)


def aca_magi(agi, tax_exempt, foreign, nontaxable_ss, round_to) -> Decimal:
    """ACA MAGI (SPEC 6.2): Medicare MAGI (6.1) + non-taxable Social Security. The one MAGI the flags, the credit and
    the fill target use; `foreign` is the Medicare inputs' excluded foreign income (0 without them)."""
    return medicare_magi(agi, tax_exempt, foreign, round_to) + nontaxable_ss


def aca_flags(year, ages, alive, size, magi, nontaxable_ss, index_rate) -> tuple[bool, ...]:
    """Per person: aged 64 or under, alive, and ACA MAGI strictly between 100% and 400% of the guideline."""
    g = poverty_guideline(year, size, index_rate)
    aca_magi = magi + nontaxable_ss
    return tuple(a <= 64 and live and ACA_LOW * g < aca_magi < ACA_HIGH * g for a, live in zip(ages, alive))


@lru_cache
def applicable_percentage(year: int, pct_of_poverty: Decimal) -> Decimal | None:
    """SPEC 6.2: the year's IRC 36B(b)(3)(A)(i) table, rising in a straight line from a tier's initial to its final
    percentage (a fraction); None below 100% or above the cliff. After the last data year: the last table."""
    a = load_year(min(year, _last_year()))["aca"]
    lo = a["aca_tier_from"]
    if not 100 <= pct_of_poverty <= a["aca_cliff"]:
        return None
    i = max(j for j, x in enumerate(lo) if pct_of_poverty >= x)
    top = lo[i + 1] if i + 1 < len(lo) else a["aca_cliff"]
    start, end = a["aca_initial"][i], a["aca_final"][i]
    return (start + (end - start) * (pct_of_poverty - lo[i]) / (top - lo[i])) / 100


@dataclass(frozen=True)
class AcaYear:
    benchmark: Decimal  # covered people's annual benchmark premium
    credit: Decimal  # premium tax credit
    premium: Decimal  # net: benchmark - credit
    magi: Decimal  # the ACA MAGI the credit was judged on


def aca_credit(year, size, aca_magi, benchmark, index_rate, round_to) -> AcaYear:
    """SPEC 6.2: credit = benchmark - applicable figure x ACA MAGI (rounded), not below 0; none outside 100%-400%.
    Form 8962: the figure is read at the ratio with its fraction dropped and rounded to 4 decimals; eligibility
    is judged on the exact ratio."""
    ratio = aca_magi * 100 / poverty_guideline(year, size, index_rate)
    pct = applicable_percentage(year, ratio) if benchmark else None
    if pct is not None:
        pct = applicable_percentage(year, D(int(ratio))).quantize(D("0.0001"), ROUND_HALF_UP)
    credit = D(0) if pct is None else max(D(0), benchmark - rnd(pct * aca_magi, round_to))
    return AcaYear(benchmark, credit, benchmark - credit, aca_magi)


@dataclass(frozen=True)
class IrmaaYear:
    irmaa: Decimal  # annual surcharge, all enrolled people
    premiums: Decimal  # annual base Part B/D premiums (0 unless the base line is on)
    tier: int  # tiers passed, 0-5
    lookback_magi: Decimal
    enrolled: int


@dataclass(frozen=True)
class MedicareYear:
    irmaa: Decimal
    premiums: Decimal
    tier: int
    lookback_magi: Decimal
    enrolled: int
    magi: Decimal  # this year's Medicare MAGI, the lookback for two years later
    aca: tuple[bool, ...]  # per person


class Medicare:
    """Year-by-year IRMAA state: Medicare MAGI history and the tier held after a death."""

    def __init__(
        self, cfg: MedicareConfig, inflation: Decimal, index_rate: Decimal, round_to: Decimal, first_year: int, parity: bool = False
    ):
        self.cfg, self.inflation, self.index_rate, self.round_to = cfg, inflation, index_rate, round_to
        self.first_year, self.parity = first_year, parity
        self.magi: dict[int, Decimal] = {}
        self.tier: dict[int, int] = {}

    def begin(self, year, ages, deaths, joint) -> IrmaaYear:
        """Surcharge and base premiums for `year`. `deaths` is each person's death year or None; `joint` is
        the year's filing status."""
        c, r = self.cfg, lambda x: rnd(x, self.round_to)
        t = medicare_table(year, self.inflation)
        enrolled = sum(a >= 65 and (d is None or year <= d) for a, d in zip(ages, deaths))
        n = year - self.first_year
        lookback = c.prior_magi[n] if n < 2 else self.magi[year - 2]
        gone = [d for d in deaths if d is not None]
        first_death = min(gone) if len(ages) == 2 and gone else None
        if first_death is not None and first_death < year <= first_death + 2 and first_death in self.tier:
            tier = self.tier[first_death]  # survivor keeps the death-year tier for two years (SPEC 6.1)
        else:
            tier = tier_of(t.mfj if joint else t.single, lookback)
        self.tier[year] = tier
        monthly = sum(t.inc_b[:tier]) + (sum(t.inc_d[:tier]) if c.part_d else D(0))
        irmaa = D(0) if self.parity and enrolled != 2 else r(monthly * enrolled * MONTHS)  # parity: P2
        premiums = D(0)
        if c.base_premiums:
            part_d = c.part_d_premium * (1 + self.inflation) ** n if c.part_d else D(0)
            premiums = r((t.base_b + part_d) * enrolled * MONTHS)
        return IrmaaYear(irmaa, premiums, tier, lookback, enrolled)

    def year_magi(self, year, agi, tax_exempt) -> Decimal:
        return medicare_magi(agi, tax_exempt, dict(self.cfg.excluded_foreign_income).get(year, D(0)), self.round_to)

    def end(self, year, ages, alive, size, y: IrmaaYear, agi, tax_exempt=D(0), nontaxable_ss=D(0)) -> MedicareYear:
        """Store the year's Medicare MAGI (SPEC 3.1 step 10) and flag ACA years (SPEC 6.2)."""
        magi = self.year_magi(year, agi, tax_exempt)
        self.magi[year] = magi
        aca = aca_flags(year, ages, alive, size, magi, nontaxable_ss, self.index_rate)
        return MedicareYear(y.irmaa, y.premiums, y.tier, y.lookback_magi, y.enrolled, magi, aca)


class Aca:
    """Year-by-year premium tax credit estimate (SPEC 6.2): the benchmark path. Needs no Medicare inputs."""

    def __init__(self, cfg: AcaConfig, index_rate: Decimal, round_to: Decimal):
        self.cfg, self.index_rate, self.round_to = cfg, index_rate, round_to
        self.bench: dict[int, tuple[Decimal, ...]] = {}  # per person, by year

    def year(self, year, ages, alive, size, magi) -> AcaYear:
        """The year's credit for the people aged 64 or under and alive, on ACA MAGI `magi` (see `aca_magi`). Years run in order;
        asking again for a year (a fill trial) gives the same answer."""
        c, r = self.cfg, lambda x: rnd(x, self.round_to)
        prev, fixed = self.bench.get(year - 1), {(y, i): x for y, i, x in c.entered}
        self.bench[year] = tuple(
            fixed.get((year, i), r(b) if prev is None else r(prev[i] * (1 + c.growth))) for i, b in enumerate(c.benchmark)
        )
        covered = sum((b for b, a, live in zip(self.bench[year], ages, alive) if a <= 64 and live), D(0))
        return aca_credit(year, size, magi, covered, self.index_rate, self.round_to)


def aca_years(rows) -> tuple[int, ...]:
    """Number of ACA-eligible years per person (SPEC 6.2: v1 reports the count only)."""
    rows = [r.medicare for r in rows if r.medicare]
    return tuple(sum(m.aca[i] for m in rows) for i in range(len(rows[0].aca))) if rows else ()
