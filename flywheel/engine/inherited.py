"""Inherited IRAs (SPEC 7.4): 10-year rule and Single Life stretch, arrival timing, deadline warning.

An inherited IRA is an `Account` of kind "ira" carrying an `Inherited`; balance, rate, owner and the
one scheduled withdrawal live on the account. Parity quirk P4 is in `rmd` (year counting) and
`arrives` (plan year 1).
"""

from dataclasses import dataclass
from decimal import Decimal

from .warn import Warn

D = Decimal
DEFAULT_SCHEDULE = tuple(D(1) / (11 - k) for k in range(1, 11))  # 1/10, 1/9, ..., 1/1 of the year's start balance
MAX_INHERITED = 2  # SPEC 7.4


@dataclass(frozen=True)
class Inherited:
    year: int  # year inherited. Before the plan: Account.balance is the start balance.
    #            In or after the first plan year: it arrives at the end of that year (arrives()).
    rule: str = "ten_year"  # "ten_year" or "stretch"
    first_rmd_age: int | None = None  # stretch; None = owner's age in the year after `year`
    schedule: tuple[Decimal, ...] = DEFAULT_SCHEDULE  # ten_year: entry k applies in year `year` + k

    def __post_init__(self):
        if not (
            isinstance(self.year, int)
            and self.rule in ("ten_year", "stretch")
            and (self.first_rmd_age is None or self.first_rmd_age >= 0)
            and len(self.schedule) == 10
            and all(0 <= p <= 1 for p in self.schedule)
        ):
            raise ValueError(f"invalid inherited IRA: {self}")


def valid(accounts, people) -> bool:
    """Scenario-boundary checks, called once from Scenario.__post_init__."""
    inh = [a for a in accounts if a.inherited]
    return len(inh) <= MAX_INHERITED and all(
        a.kind == "ira"
        and len(a.withdrawals) <= 1  # SPEC 7.2: one schedule per inherited IRA
        and a.contribution is None
        and a.spouse_birth_year is None  # no contributions, no Joint Life (7.4)
        and a.inherited.year >= people[a.owner].birth_year
        for a in inh
    )


def arrives(a, start_year: int, parity: bool) -> bool:
    """True when the balance arrives at the end of its inheritance year during the plan (SPEC 7.4).
    Parity P4: inherited in plan year 1, the account opens with its balance instead."""
    return bool(a.inherited) and a.inherited.year >= start_year + (1 if parity else 0)


def rmd(a, year: int, birth_year: int, bal: Decimal, d: dict, r, parity: bool) -> Decimal:
    """Inherited-IRA RMD on the start balance `bal` (0 in the arrival year, so none then)."""
    i = a.inherited
    if bal <= 0:
        return D(0)
    if i.rule == "ten_year":
        k = year - i.year + (1 if parity else 0)  # P4: the inheritance year counts as year 1
        return min(bal, r(bal * i.schedule[k - 1])) if 1 <= k <= 10 else D(0)
    age = year - birth_year
    first = i.first_rmd_age if i.first_rmd_age is not None else i.year + 1 - birth_year
    if age < first:
        return D(0)
    factor = d["inherited"]["single_life"][str(min(first, 120))] - (age - first)
    return bal if factor < 1 else min(bal, r(bal / factor))


def deadline_warnings(accounts, end: dict, year: int, start_year: int) -> list[Warn]:
    """SPEC 9.4 missed RMD: a 10-year IRA still holding a balance after its deadline (end of
    `year inherited` + 10). Reported once, in the deadline year or the first plan year if later."""
    return [
        Warn(
            f"{year}: inherited IRA {n} still holds {end[n]} after its 10-year deadline",
            "inherited_deadline",
            year,
            dict(account=n, balance=end[n], deadline=a.inherited.year + 10),
        )
        for n, a in accounts.items()
        if a.inherited and a.inherited.rule == "ten_year" and end[n] > 0 and year == max(a.inherited.year + 10, start_year)
    ]
