"""One-time events (SPEC 5.4) and the single-premium immediate annuity (SPEC 5.3)."""

from dataclasses import dataclass
from decimal import Decimal

from .literals import FundingKind
from .warn import Warn

D = Decimal


@dataclass(frozen=True)
class Event:
    """Cash in (inheritance, sale proceeds), cash out (large purchase) and an LTCG amount (taxed, not cash)
    in the year `person` reaches `age`, while alive. Cash is nominal: no inflation, no tax, no basis."""

    age: int
    person: int = 0
    cash_in: Decimal = D(0)
    cash_out: Decimal = D(0)
    ltcg: Decimal = D(0)
    label: str = ""
    include: bool = True  # False: the event keeps its inputs but does not happen (SPEC 5.4)

    def __post_init__(self):
        if not (self.age >= 0 and self.person >= 0 and self.cash_in >= 0 and self.cash_out >= 0 and self.ltcg >= 0):
            raise ValueError(f"invalid event: {self}")


@dataclass(frozen=True)
class EventYear:
    cash_in: Decimal = D(0)
    cash_out: Decimal = D(0)
    ltcg: Decimal = D(0)

    @property
    def net(self) -> Decimal:
        return self.cash_in - self.cash_out


def events_for(events, ages, alive, r) -> EventYear:
    hit = [e for e in events if alive[e.person] and ages[e.person] == e.age]
    return EventYear(r(sum((e.cash_in for e in hit), D(0))), r(sum((e.cash_out for e in hit), D(0))), r(sum((e.ltcg for e in hit), D(0))))


@dataclass(frozen=True)
class Spia:
    """SPEC 5.3. Single life on `annuitant` (a person index), whose ages these are; `funding` is "taxable" or
    the annuitant's IRA or Roth. After the annuitant's death the household gets `survivor` of each payment."""

    price: Decimal
    funding: str
    purchase_age: int
    start_age: int
    income: Decimal
    end_age: int | None = None  # last age paid; None = horizon
    cola: Decimal = D(0)
    exclusion_ratio: Decimal = D(0)  # taxable-funded only
    annuitant: int = 0
    survivor: Decimal = D(0)  # share paid after the annuitant's death; 0 = single life, e.g. 0.5 for a joint annuity

    def __post_init__(self):
        if not (
            self.price > 0
            and 0 <= self.purchase_age <= self.start_age
            and self.income >= 0
            and (self.end_age is None or self.end_age >= self.start_age)
            and self.cola > -1
            and 0 <= self.exclusion_ratio <= 1
            and (self.funding == "taxable" or self.exclusion_ratio == 0)
            and self.annuitant >= 0
            and 0 <= self.survivor <= 1
        ):
            raise ValueError(f"invalid SPIA: {self}")

    def kind(self, accounts) -> FundingKind | None:
        """ "taxable", "ira" or "roth"; None if the funding account is not the annuitant's IRA or Roth."""
        if self.funding == "taxable":
            return "taxable"
        return next((a.kind for a in accounts if a.name == self.funding and a.owner == self.annuitant and not a.inherited), None)


@dataclass(frozen=True)
class SpiaYear:
    purchase: Decimal = D(0)
    payment: Decimal = D(0)  # all payments go to the taxable account
    taxable: Decimal = D(0)  # in federal ordinary income
    nii: Decimal = D(0)  # in net investment income (taxable-funded only)
    warning: str | None = None


class SpiaState:
    def __init__(self, spia: Spia, kind: FundingKind, r, parity: bool = False):
        self.s, self.kind, self.r, self.parity = spia, kind, r, parity
        self.price = r(spia.price)
        self.first = True
        self.owned = self.skipped = False
        self.paid = None  # last payment
        self.exclusion = None  # fixed dollars excluded from each taxable-funded payment
        self.recovered = D(0)

    def year(self, year, age, funding_start: Decimal, alive: bool = True) -> SpiaYear:
        s, r = self.s, self.r
        if self.first and s.purchase_age < age:  # purchased before the plan: income only
            self.owned = True
        self.first = False
        purchase, warning = D(0), None
        if not self.owned and not self.skipped and alive and age == s.purchase_age:
            if self.price <= funding_start:
                purchase, self.owned = self.price, True
            else:
                self.skipped = True
                warning = Warn(
                    f"{year}: SPIA purchase skipped, price {self.price} exceeds the start balance {funding_start}",
                    "spia_skipped",
                    year,
                    dict(price=self.price, balance=funding_start, funding=s.funding),
                )
        pay = D(0)
        if self.owned and age >= s.start_age and (s.end_age is None or age <= s.end_age):
            full = r(s.income) if self.paid is None else r(self.paid * (1 + s.cola))
            self.paid = full  # the full payment keeps growing; after the death the survivor share is paid
            pay = full if alive else r(full * s.survivor)
        taxable = nii = D(0)
        if self.kind == "ira":
            taxable = pay
        elif self.kind == "taxable" and pay:
            if self.parity:  # P20: ratio x each year's payment, no cap at the price
                ex = min(pay, r(s.exclusion_ratio * pay))
            else:
                if self.exclusion is None:
                    self.exclusion = r(s.exclusion_ratio * pay)
                ex = min(pay, self.exclusion, max(D(0), self.price - self.recovered))
            self.recovered += ex
            taxable = nii = pay - ex
        return SpiaYear(purchase, pay, taxable, nii, warning)
