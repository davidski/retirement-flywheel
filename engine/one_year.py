"""Milestone 1: one-year federal tax and RMD for a single filer (SPEC sec. 4, 7, 8, 14)."""
import tomllib
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

D = Decimal
CENT = D("0.01")
HUNDRED = D(100)


@dataclass(frozen=True)
class Scenario:
    year: int
    birth_year: int
    ira_balance: Decimal  # prior Dec 31
    taxable_balance: Decimal  # start of year
    taxable_return: Decimal
    qualified_share: Decimal  # share of earnings that is qualified dividends
    parity: bool = False  # reproduce RPM quirks Q4, Q5

    def __post_init__(self):
        if not (
            0 <= self.qualified_share <= 1
            and self.ira_balance >= 0
            and self.taxable_balance >= 0
            and self.taxable_return > -1
            and self.birth_year <= self.year
        ):
            raise ValueError(f"invalid scenario: {self}")


@dataclass(frozen=True)
class Result:
    age: int
    rmd: Decimal
    taxable_end_before: Decimal
    earnings: Decimal
    interest: Decimal
    qualified_dividends: Decimal
    ordinary_income: Decimal
    agi: Decimal
    deduction: Decimal
    taxable_income: Decimal
    ordinary_taxable: Decimal
    ordinary_tax: Decimal
    qd_taxed_0: Decimal
    qd_tax: Decimal
    niit: Decimal
    federal_tax: Decimal


def load_year(year: int) -> dict:
    path = Path(__file__).parent.parent / "data" / f"{year}.toml"
    return tomllib.loads(path.read_text(), parse_float=D)


def _round(x: Decimal, unit: Decimal) -> Decimal:
    return (x / unit).quantize(D(1), ROUND_HALF_UP) * unit


def run_year(s: Scenario, data: dict | None = None) -> Result:
    data = data or load_year(s.year)
    fed, rmd_t = data["federal"], data["rmd"]
    age = s.year - s.birth_year

    rmd = D(0)
    if age >= rmd_t["start_age"]:
        rmd = s.ira_balance / rmd_t["uniform"][str(min(age, 120))]
    end_before = s.taxable_balance + rmd
    earnings = s.taxable_return * (s.taxable_balance + end_before) / 2
    # A negative return is an unrealized loss: it reduces the balance but creates no income.
    income = max(D(0), earnings)
    qd = s.qualified_share * income
    interest = income - qd
    ordinary_income = rmd + interest
    agi = ordinary_income + qd

    deduction = fed["standard_deduction"]["single"]
    if age >= 65:
        deduction += fed["additional_65"]["unmarried"] + fed["senior_deduction"]["per_person"]
    taxable_income = max(D(0), agi - deduction)

    # Q5: qualified dividends rounded to $100 for the ordinary/QD split.
    qd_split = _round(qd, HUNDRED) if s.parity else qd
    qd_split = max(D(0), min(qd_split, taxable_income))
    ordinary_taxable = taxable_income - qd_split

    # Q4: each bracket's tax rounded to $100.
    def band_tax(amount: Decimal, rate: Decimal) -> Decimal:
        t = amount * rate
        return _round(t, HUNDRED) if s.parity else t

    brackets = fed["brackets"]["single"]
    ordinary_tax = D(0)
    for i, (lo, rate) in enumerate(brackets):
        hi = brackets[i + 1][0] if i + 1 < len(brackets) else None
        top = ordinary_taxable if hi is None else min(ordinary_taxable, hi)
        ordinary_tax += band_tax(max(D(0), top - lo), rate)

    zero_top, fifteen_top = fed["qdcg"]["single"]["zero_top"], fed["qdcg"]["single"]["fifteen_top"]
    base, top = ordinary_taxable, ordinary_taxable + qd_split
    in0 = max(D(0), min(top, zero_top) - base)
    in15 = max(D(0), min(top, fifteen_top) - max(base, zero_top))
    in20 = qd_split - in0 - in15
    qd_tax = band_tax(in15, D("0.15")) + band_tax(in20, D("0.20"))

    niit_t = fed["niit"]
    nii = interest + qd
    niit = niit_t["rate"] * max(D(0), min(nii, agi - niit_t["single"]))

    return Result(
        age, rmd, end_before, earnings, interest, qd, ordinary_income, agi, deduction,
        taxable_income, ordinary_taxable, ordinary_tax, in0, qd_tax, niit,
        (ordinary_tax + qd_tax + niit).quantize(CENT, ROUND_HALF_UP),
    )
