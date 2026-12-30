"""Household timeline (SPEC 3): deaths, filing status, survivor IRAs, and each year's non-portfolio income."""

from dataclasses import dataclass, field
from decimal import Decimal

from .income import ss_schedule, stream_schedule, taxable_ss, valid_income
from .tax import rnd

D = Decimal


@dataclass
class HouseholdYear:
    year: int
    mfj: bool
    filer_ages: tuple[int, ...]  # living filers: both while married, else the survivor (or the single person)
    alive: tuple[bool, ...]
    ss: tuple[Decimal, ...]  # Social Security paid, per person
    pension: Decimal
    other: Decimal
    earned: Decimal
    ss_taxable: Decimal = D(0)  # set by the tax step (SPEC 8 step 2); the last tax pass of the year wins
    by_stream: dict[str, Decimal] = field(default_factory=dict)  # "pension1".."other2": per-stream amounts (state, 8.2)

    @property
    def ordinary(self) -> Decimal:  # pensions, other and earned income: ordinary federal income
        return self.pension + self.other + self.earned

    @property
    def income(self) -> Decimal:  # cash into the taxable account (SPEC 3.1 step 4)
        return sum(self.ss, D(0)) + self.ordinary


def death_years(s) -> list[int | None]:
    return [None if p.death_age is None else p.birth_year + p.death_age for p in s.people]


def valid_household(s) -> bool:
    deaths = [y for y in death_years(s) if y is not None]
    return (
        1 <= len(s.people) <= 2
        and all(p.death_age is None or (p.death_age >= 0 and p.birth_year + p.death_age >= s.start_year) for p in s.people)
        and (s.single_year is None or (len(s.people) == 2 and deaths and s.single_year > min(deaths)))
        and valid_income(s)
    )


class Household:
    def __init__(self, s, data_for):
        self.s = s
        self.death = death_years(s)
        known = [y for y in self.death if y is not None]
        # SPEC 3: with a death age for everyone, the plan ends with the last death; otherwise the horizon.
        last = max(known) if len(known) == len(s.people) else None
        self.n = s.years if last is None else min(s.years, last - s.start_year + 1)
        self.years = [s.start_year + k for k in range(self.n)]
        # SPEC 3: single from the year after the first death, unless overridden.
        self.single_from = s.single_year if s.single_year is not None else (min(known) + 1 if known else None)
        r = lambda x: rnd(x, s.round_to)
        self.data_for = data_for
        self.r = r
        self.ss = ss_schedule(s, self.years, data_for, r)
        self.streams = {k: {y: D(0) for y in self.years} for k in ("pension", "other", "earned")}
        self.named = {}  # "pension1", "pension2", "other1", "other2": by order of entry (SPEC 8.2 inclusion fractions)
        for st in s.incomes:
            sched = stream_schedule(st, s.people[st.owner], self.death[st.owner], self.years, r)
            if st.kind != "earned":
                self.named[f"{st.kind}{1 + sum(k.startswith(st.kind) for k in self.named)}"] = sched
            for y, amt in sched.items():
                self.streams[st.kind][y] += amt

    def alive(self, i: int, year: int) -> bool:
        return self.death[i] is None or year <= self.death[i]

    def mfj(self, year: int) -> bool:
        return len(self.s.people) == 2 and (self.single_from is None or year < self.single_from)

    def rmd_person(self, owner: int, year: int) -> int:
        """Whose age and start age drive an IRA's RMD: the owner, or the survivor after the owner's death (SPEC 3)."""
        if self.alive(owner, year) or len(self.s.people) < 2:
            return owner
        return 1 - owner

    def year(self, year: int) -> HouseholdYear:
        s = self.s
        alive = tuple(self.alive(i, year) for i in range(len(s.people)))
        filers = tuple(year - p.birth_year for p, a in zip(s.people, alive) if a)
        ss = self.ss[year]
        return HouseholdYear(
            year,
            self.mfj(year),
            filers,
            alive,
            ss + (D(0),) * (len(s.people) - len(ss)),
            self.streams["pension"][year],
            self.streams["other"][year],
            self.streams["earned"][year],
            by_stream={k: v.get(year, D(0)) for k, v in self.named.items()},
        )

    def taxable_ss(self, hy: HouseholdYear, other: Decimal) -> Decimal:
        """Taxable Social Security for the year (SPEC 8 step 2); 0 from the "tax on benefits ends" year."""
        end = self.s.ss_tax_ends
        if end is not None and hy.year >= end:
            return D(0)
        return taxable_ss(sum(hy.ss, D(0)), other, hy.mfj, self.data_for(hy.year), self.r)
