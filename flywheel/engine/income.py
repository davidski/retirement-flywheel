"""Social Security (SPEC 5.1) and pensions, other and earned income (SPEC 5.2).

Everything here depends on inputs only (no balances, no taxes), so whole schedules are built up front.
"""

from dataclasses import dataclass
from decimal import Decimal

D = Decimal


@dataclass(frozen=True)
class SSBenefit:
    """One person's Social Security (SPEC 5.1). `pia` is the annual benefit at FRA in first-plan-year
    dollars. `current` set = benefits already started: the entered current annual benefit, unadjusted
    (`pia` is then needed only for spousal top-ups)."""

    owner: int = 0
    pia: Decimal = D(0)
    claim_age: int = 67  # years, 62-70 (ignored once started)
    claim_months: int = 0  # months past `claim_age`, 0-11; the claiming age is at most 70y 0m
    fra_months: int | None = None  # None = from the birth year (data file)
    cola: Decimal | None = None  # None = the plan's inflation (resolved by Scenario)
    current: Decimal | None = None
    extra: Decimal = D(0)  # additional benefit outside the model, today's dollars
    extra_start: int = 0
    extra_end: int | None = None  # last age paid; None = horizon


@dataclass(frozen=True)
class IncomeStream:
    """Pension, other income or earned income (SPEC 5.2). Ages are the owner's."""

    kind: str  # "pension", "other" or "earned"
    amount: Decimal
    change: Decimal = D(0)  # yearly change, may be negative
    start_age: int = 0
    end_age: int | None = None  # last age paid; None = horizon
    owner: int = 0
    survivor: Decimal | None = None  # share paid after the owner's death; None = 100% (earned: 0)

    @property
    def survivor_pct(self) -> Decimal:
        return self.survivor if self.survivor is not None else D(0) if self.kind == "earned" else D(1)


def valid_income(s, ss=None) -> bool:
    """Checks the income fields of scenario `s`; `ss` replaces `s.ss` (the baseline's benefits, SPEC 9.1)."""
    n = len(s.people)
    ss, inc = s.ss if ss is None else ss, s.incomes
    kinds = [i.kind for i in inc]
    return (
        len({b.owner for b in ss}) == len(ss)
        and all(
            0 <= b.owner < n
            and b.pia >= 0
            and (b.cola is None or b.cola > -1)
            and (b.current is None or b.current >= 0)
            and (
                b.current is not None
                or (0 <= b.claim_months < 12 and 744 <= claim_total(b) <= 840 and first_benefit(s.people[b.owner], b)[0] >= s.start_year)
            )
            and s.people[b.owner].birth_year >= 1943  # delayed credits and FRA table start there
            and (b.fra_months is None or 744 <= b.fra_months <= 804)
            and b.extra >= 0
            and b.extra_start >= 0
            and (b.extra_end is None or b.extra_end >= b.extra_start)
            for b in ss
        )
        and (not s.ss_spousal or n == 2)
        and (s.ss_cut is None or (0 <= s.ss_cut[0] <= 1))
        and all(k in ("pension", "other", "earned") for k in kinds)
        and kinds.count("pension") <= 2
        and kinds.count("other") <= 2
        and len({i.owner for i in inc if i.kind == "earned"}) == kinds.count("earned")  # one earned stream per person
        and all(
            0 <= i.owner < n
            and i.amount >= 0
            and i.change > -1
            and i.start_age >= 0
            and (i.end_age is None or i.end_age >= i.start_age)
            and (i.survivor is None or 0 <= i.survivor <= 1)
            for i in inc
        )
    )


def claim_total(b: SSBenefit) -> int:
    """The claiming age in months."""
    return b.claim_age * 12 + b.claim_months


def first_benefit(person, b: SSBenefit) -> tuple[int, int]:
    """(year, first month 1-12) the owner reaches the claiming age (SPEC 5.1): month birth month + claim months of the
    year the claim years are reached, carried into the next year past 12."""
    y, m = divmod(person.birth_month - 1 + b.claim_months, 12)
    return person.birth_year + b.claim_age + y, m + 1


def moved_claim(years: int, shift: int) -> tuple[int, bool]:
    """The claiming age `years` years + `shift` months as months, held to 62y 0m to 70y 0m, and whether it was held."""
    want = years * 12 + shift
    got = min(max(want, 744), 840)
    return got, got != want


def claim_factor(claim_months: int, fra_months: int, d: dict, spousal: bool = False) -> Decimal:
    """Benefit factor for claiming at `claim_months` against FRA.
    Early: reduction per month (SPEC 5.1, data). Late: delayed credits, none for a spousal benefit."""
    ss = d["household"]["social_security"]
    frac = lambda k: D(ss[k][0]) / D(ss[k][1])
    gap = fra_months - claim_months
    if gap > 0:
        first, after = ("spousal_early_first_36", "spousal_early_after_36") if spousal else ("early_first_36", "early_after_36")
        return 1 - frac(first) * min(gap, 36) - frac(after) * max(0, gap - 36)
    return D(1) if spousal else 1 + frac("delayed_per_month") * min(-gap, 840 - fra_months)  # credits stop at 70


def fra_months(person, b: SSBenefit, d: dict) -> int:
    if b.fra_months is not None:
        return b.fra_months
    return max(m for by, m in d["household"]["social_security"]["fra_months_by_birth_year"] if by <= person.birth_year)


def _path(years, start, raw, cola, cut, r, months=12):
    """{year: paid} for one component from `start`. `raw` is the unrounded first-year annual amount.
    The cut multiplies the running benefit once (SPEC 5.1): in the later of its start year and the cut
    year."""
    out, v = {}, None
    for y in years:
        if y < start:
            continue
        v = raw if y == start else v * (1 + cola)
        if cut and y == max(start, cut[1]):
            v = v * (1 - cut[0])
        v = r(v)
        out[y] = r(v * months / 12) if y == start and months != 12 else v
    return out


def ss_schedule(s, years, d_at, r) -> dict[int, tuple[Decimal, ...]]:
    """Social Security paid per year to each person (SPEC 5.1): own benefit at claiming, optional spousal
    top-up, additional benefit, survivor rule. `d_at(year)` gives reference data."""
    y1, n = s.start_year, len(s.people)
    d = d_at(y1)
    cut = (s.ss_cut[0], s.ss_cut[1]) if s.ss_cut else None
    death = [None if p.death_age is None else p.birth_year + p.death_age for p in s.people]
    by_owner = {b.owner: b for b in s.ss}
    own, notional, extra, start_y, fra = {}, {}, {}, {}, {}
    for i, b in by_owner.items():
        p = s.people[i]
        age1 = y1 - p.birth_year
        fra[i] = fra_months(p, b, d)
        if b.current is not None:
            (start, first), raw = (y1, 1), b.current
        else:
            start, first = first_benefit(p, b)
            raw = b.pia * (1 + b.cola) ** (start - y1) * claim_factor(claim_total(b), fra[i], d)
        start_y[i] = start, first
        months = 13 - first
        own[i] = _path(years, start, raw, b.cola, cut, r, months)
        # The deceased's benefit as it would have run: owner dead before claiming earns no credits after death.
        notional[i] = own[i]
        if death[i] is not None and start > death[i]:
            raw = (
                b.pia * (1 + b.cola) ** (death[i] - y1) * max(D(1), claim_factor(min(b.claim_age, death[i] - p.birth_year) * 12, fra[i], d))
            )
            notional[i] = _path(years, death[i], raw, b.cola, cut, r)
        if b.extra > 0:
            es = y1 + max(0, b.extra_start - age1)
            end = None if b.extra_end is None else p.birth_year + b.extra_end
            extra[i] = _path(
                [y for y in years if end is None or y <= end],
                es,
                b.extra * (1 + b.cola) ** max(0, b.extra_start - age1),
                b.cola,
                cut,
                r,
            )
    spousal = {}
    if s.ss_spousal and len(by_owner) == 2:
        for i, j in ((0, 1), (1, 0)):
            excess = by_owner[j].pia / 2 - by_owner[i].pia
            if excess > 0:
                start, first = max(start_y[i], start_y[j])  # the later claim sets the first month
                months = 13 - first
                # reduced by the months before FRA when the spousal benefit begins (20 CFR 404.410(b)), not at the own
                # claim; both benefits already started: the entered amounts run unadjusted
                both_started = by_owner[i].current is not None and by_owner[j].current is not None
                age = (start - s.people[i].birth_year) * 12 + first - s.people[i].birth_month  # i's age in months when it begins
                factor = D(1) if both_started else claim_factor(age, fra[i], d, spousal=True)
                raw = excess * (1 + by_owner[i].cola) ** (start - y1) * factor
                spousal[i] = _path(years, start, raw, by_owner[i].cola, cut, r, months)
    out = {}
    for y in years:
        row = [D(0)] * n
        for i in range(n):  # a survivor with no benefit of their own still gets the deceased's (own = 0)
            if death[i] is not None and y > death[i]:
                continue
            mine = own.get(i, {}).get(y, D(0))
            j = 1 - i if n == 2 else None
            if j in by_owner and death[j] is not None and y > death[j]:
                mine = max(mine, notional[j].get(y, D(0)))  # survivor: larger of own and deceased's, no reduction
            elif i in spousal:
                mine += spousal[i].get(y, D(0))
            row[i] = mine + extra.get(i, {}).get(y, D(0))
        out[y] = tuple(row)
    return out


def taxable_ss(benefits: Decimal, other: Decimal, mfj: bool, d: dict, r) -> Decimal:
    """IRS Pub. 915 Worksheet 1 (SPEC 8 step 2). `other` = all other income in provisional income:
    ordinary income, qualified dividends/LTCG and tax-exempt interest. Half of benefits and the
    result are rounded (SPEC 3.2)."""
    if benefits <= 0:
        return D(0)
    t = d["household"]["social_security_tax"]
    st = "mfj" if mfj else "single"
    base, add = D(t["base"][st]), D(t["additional"][st])  # TOML integers
    half = r(benefits / 2)
    over = half + other - base
    if over <= 0:
        return D(0)
    tier50 = min(half, min(over, add) / 2)
    tier85 = D("0.85") * max(D(0), over - add)
    return r(min(tier50 + tier85, D("0.85") * benefits))


def stream_schedule(st: IncomeStream, person, death_year, years, r) -> dict[int, Decimal]:
    """Amount paid per year (SPEC 5.2): entered amount in the first year at or after the start age, then
    last year's rounded amount x (1 + change), through the end age. After the owner's death the household
    gets `survivor` of it. A stream that reaches 0 stays 0."""
    out, v = {}, None
    for y in years:
        age = y - person.birth_year
        if age < st.start_age or (st.end_age is not None and age > st.end_age):
            continue
        v = r(st.amount) if v is None else r(v * (1 + st.change))
        out[y] = v if death_year is None or y <= death_year else r(v * st.survivor_pct)
    return out
