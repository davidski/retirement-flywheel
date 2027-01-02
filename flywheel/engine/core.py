"""Multi-year projection (SPEC 3, 3.1, 4.1, 6, 7): one or two people, taxable + IRAs + Roths."""

import functools
import types
import typing
from collections.abc import Callable
from dataclasses import dataclass, fields, is_dataclass, replace
from decimal import Decimal

from . import inherited as inh
from .allocation import Allocation
from .conversions import (
    Contribution,
    Conversions,
    Qcd,
    contribution,
    convert,
    draw_layers,
    entered_withdrawal,
    fill_active,
    fill_check,
    fill_set_by,
    fill_step,
    fill_year,
    qcd_amounts,
    qcd_taxable,
    rmd_divisor,
    scenario_ok,
)
from .events import Event, EventYear, Spia, SpiaState, SpiaYear, events_for
from .household import Household, HouseholdYear, valid_household
from .income import IncomeStream, SSBenefit, valid_income
from .literals import AccountKind, RebalKind, SSCase
from .medicare import Aca, AcaConfig, AcaYear, IrmaaYear, Medicare, MedicareConfig, MedicareYear, aca_flags, aca_magi, medicare_magi
from .state import StateRules, state_schedule, state_tax, valid_states
from .tax import LawChange, Tax, federal_tax, rnd, year_data
from .warn import Warn

D = Decimal
MAX_ITER, TOL = 50, D(1)  # automatic-withdrawal solve (SPEC 8.3)


_hints = functools.cache(typing.get_type_hints)  # per class; annotations never change at run time


def _bad_type(v, t, path: str) -> str | None:
    """Message for the first value that does not match its annotation (Decimal means Decimal, never float or
    int; int never bool; a Literal one of its values), or None. Walks nested dataclasses, tuples and dicts."""
    mismatch = f"invalid type at {path}: Decimal amounts and rates, int ages and years"
    o, args = typing.get_origin(t), typing.get_args(t)
    if o in (typing.Union, types.UnionType):
        return None if any(_bad_type(v, a, path) is None for a in args) else mismatch
    if o is tuple:
        if not isinstance(v, tuple):
            return mismatch
        items = zip(v, args * len(v) if args[-1:] == (Ellipsis,) and len(args) == 2 else args)
        if args[-1:] != (Ellipsis,) and len(v) != len(args):
            return mismatch
        return next((b for i, (x, a) in enumerate(items) if a is not Ellipsis and (b := _bad_type(x, a, f"{path}[{i}]"))), None)
    if o is typing.Literal:
        return None if v in args else f"invalid value at {path}: {v!r} is not one of {', '.join(map(repr, args))}"
    if o is dict:
        if not isinstance(v, dict):
            return mismatch
        return next((b for k, x in v.items() if (b := _bad_type(k, args[0], path) or _bad_type(x, args[1], f"{path}[{k!r}]"))), None)
    if t is type(None):
        return None if v is None else mismatch
    if t is int:
        return None if isinstance(v, int) and not isinstance(v, bool) else mismatch
    if is_dataclass(t):
        if not isinstance(v, t):
            return mismatch
        hints = _hints(type(v))
        return next((b for f in fields(v) if (b := _bad_type(getattr(v, f.name), hints[f.name], f"{path}.{f.name}"))), None)
    return None if isinstance(v, t) else mismatch


@dataclass(frozen=True)
class Person:
    birth_year: int
    rmd_start_age: int | None = None  # None = SECURE 2.0 age for the birth year (data file)
    death_age: int | None = None  # last full year of income (SPEC 3)
    qcd_offset: Decimal = D(0)  # before the plan: deductible IRA contributions from age 70 1/2, less QCD reductions (7.5)
    birth_month: int = 1  # 1-12; places a Social Security claim in the year (SPEC 5.1); blank is January


@dataclass(frozen=True)
class Withdrawal:
    """Scheduled withdrawal (SPEC 7.2). Starts the first plan year at or after start_age."""

    amount: Decimal
    change: Decimal = D(0)  # yearly growth of the scheduled amount
    start_age: int = 0
    end_age: int | None = None  # last age paid; None = horizon

    def __post_init__(self):
        if not (self.amount >= 0 and self.change > -1 and self.start_age >= 0 and (self.end_age is None or self.end_age >= self.start_age)):
            raise ValueError(f"invalid withdrawal: {self}")


@dataclass(frozen=True)
class Account:
    """A tax-deferred ("ira") or tax-free ("roth") account. The taxable account is joint, on Scenario."""

    name: str
    kind: AccountKind
    balance: Decimal
    rate: Decimal  # nominal return (method a)
    owner: int = 0  # index into Scenario.people
    withdrawals: tuple[Withdrawal, ...] = ()
    contribution: Contribution | None = None  # SPEC 7.1
    spouse_birth_year: int | None = None  # IRA whose sole beneficiary is this spouse: Joint Life RMD (SPEC 7.3)
    inherited: inh.Inherited | None = None  # inherited IRA (SPEC 7.4); kind must be "ira"
    include: bool = True  # False: the account keeps its inputs but takes no part in the plan or the baseline (SPEC 7.4)


@dataclass(frozen=True)
class Expense:
    """Temporary expense (SPEC 6): no inflation, no step change."""

    amount: Decimal
    start_year: int
    end_year: int

    def __post_init__(self):
        if not (self.amount >= 0 and self.start_year <= self.end_year):
            raise ValueError(f"invalid expense: {self}")


@dataclass(frozen=True)
class Scenario:
    start_year: int
    years: int
    people: tuple[Person, ...]
    accounts: tuple[Account, ...]
    taxable_balance: Decimal
    taxable_return: Decimal
    qualified_share: Decimal  # share of taxable earnings that is qualified dividends/LTCG
    living_expenses: Decimal = D(0)  # year 1, not inflated
    inflation: Decimal = D(0)
    steps: tuple[tuple[int, Decimal], ...] = ()  # (person-1 age, one-time permanent change)
    temporary_expenses: tuple[Expense, ...] = ()
    expense_adjustments: tuple[tuple[int, Decimal], ...] = ()  # (year, one-off amount, may be < 0): that year's expenses only (SPEC 6)
    agi_adjustments: tuple[tuple[int, Decimal], ...] = ()  # (year, amount, may be < 0): added to ordinary income, not cash (SPEC 8 step 1)
    auto_withdrawals: bool = False
    taxable_minimum: Decimal = D(0)
    withdrawal_order: tuple[str, ...] | None = None  # account names; None = IRAs then Roths
    round_to: Decimal = D(100)  # SPEC 3.2; 0.01 = exact cents
    federal_index: Decimal | None = None  # indexing rate after the last data year (SPEC 8.1); None = inflation
    exclude_taxes: bool = False  # SPEC 8 item 7: no income tax in any year, both scenarios
    parity: bool = False  # RPM quirks (SPEC 13a): P1, P3, P6, P8, P13, P16a, P17, P18, P19, P20
    single_year: int | None = None  # year a survivor files single; None = the year after the first death (SPEC 3)
    ss: tuple[SSBenefit, ...] = ()  # Social Security, one per person (SPEC 5.1)
    ss_spousal: bool = False
    ss_cut: tuple[Decimal, int] | None = None  # (across-the-board cut, from year)
    ss_tax_ends: int | None = None  # first year federal tax on benefits is 0
    incomes: tuple[IncomeStream, ...] = ()  # pensions, other and earned income (SPEC 5.2)
    states: tuple[StateRules, ...] = ()  # SPEC 8.2: none, one, or two (moving in state_move_year)
    state_move_year: int | None = None
    conversions: Conversions | None = None  # SPEC 7.6
    qcds: tuple[Qcd, ...] = ()  # SPEC 7.5
    medicare: MedicareConfig | None = None  # None = no IRMAA or base premiums (SPEC 6)
    aca: AcaConfig | None = None  # premium tax credit estimate (SPEC 6.2); needs no Medicare inputs
    spia: Spia | None = None  # SPEC 5.3
    events: tuple[Event, ...] = ()  # SPEC 5.4
    itemized: Decimal = D(0)  # federal itemized deduction, year 1 (SPEC 8 step 3); 0 = none
    itemized_change: Decimal = D(0)  # yearly change; later years round to $50 (3.2)
    itemized_end_year: int | None = None  # last year it applies; None = horizon
    allocation: Allocation | None = None  # SPEC 4.2-4.4; None = account rates, no 4.4 split beyond qualified_share
    base_withdrawal_adjust: tuple[tuple[str, int, Decimal], ...] = ()  # baseline only: (IRA, withdrawal index 0/1, amount added)
    ss_alt: tuple[SSBenefit, ...] = ()  # alternate benefit set (SPEC 11.1); `ss` and `ss_cut` are the primary set
    ss_alt_cut: tuple[Decimal, int] | None = None
    ss_case: SSCase = "primary"  # which set the plan uses; the baseline is always primary
    taxable_basis: Decimal | None = None  # taxable opening cost basis (SPEC 4.5); None = the opening balance
    law_change: LawChange | None = None  # scheduled federal tax-law change, in the plan and the baseline (SPEC 8 step 6)

    def __post_init__(self):
        # Unset indexing rates follow the plan's inflation, resolved once so every reader sees a number.
        if isinstance(self.inflation, Decimal):
            inf = lambda x: self.inflation if x is None else x
            object.__setattr__(self, "federal_index", inf(self.federal_index))
            for f in ("ss", "ss_alt"):
                object.__setattr__(self, f, tuple(replace(b, cola=inf(b.cola)) for b in getattr(self, f)))
            object.__setattr__(self, "states", tuple(replace(t, escalation=inf(t.escalation)) for t in self.states))
        if bad := _bad_type(self, Scenario, "scenario"):  # SPEC 11: validated at the boundary
            raise ValueError(bad)
        names = [a.name for a in self.accounts]
        # In order: a later rule may rely on an earlier one (e.g. account owners in range before indexing people).
        rules = {
            "people, ss, incomes: one or two people, death ages, single_year, benefits and incomes valid": lambda: valid_household(self),
            "start_year: 2026 or later": lambda: isinstance(self.start_year, int) and self.start_year >= 2026,  # first data/<year>.toml
            "accounts: 'taxable' is a reserved name": lambda: "taxable" not in names,
            "accounts: at most two withdrawals each": lambda: all(len(a.withdrawals) <= 2 for a in self.accounts),  # SPEC 7.2
            "years: 1 to 40": lambda: 1 <= self.years <= 40,  # SPEC 1
            "round_to: above 0": lambda: self.round_to > 0,
            "expense_adjustments, agi_adjustments: one per year": lambda: all(
                len({y for y, _ in adj}) == len(adj) for adj in (self.expense_adjustments, self.agi_adjustments)
            ),
            "states, state_move_year: none, one, or two states with a move year after the start": lambda: valid_states(
                self.states, self.state_move_year, self.start_year
            ),
            "living_expenses: 0 or more": lambda: self.living_expenses >= 0,
            "itemized: 0 or more": lambda: self.itemized >= 0,
            "itemized_change: above -100%": lambda: self.itemized_change > -1,
            "itemized_end_year: the start year or later": lambda: (
                self.itemized_end_year is None or self.itemized_end_year >= self.start_year
            ),
            "taxable_minimum: 0 or more": lambda: self.taxable_minimum >= 0,
            "inflation: above -100%": lambda: self.inflation > -1,
            "federal_index: above -100%": lambda: self.federal_index > -1,
            "law_change: valid, in a year the plan covers": lambda: (
                self.law_change is None
                or (self.law_change.valid() and self.start_year <= self.law_change.year < self.start_year + self.years)
            ),
            "steps: each change above -100%": lambda: all(pct > -1 for _, pct in self.steps),
            "qualified_share: 0 to 1": lambda: 0 <= self.qualified_share <= 1,
            "taxable_balance: 0 or more": lambda: self.taxable_balance >= 0,
            "taxable_basis: 0 or more": lambda: self.taxable_basis is None or self.taxable_basis >= 0,
            "taxable_return: above -100%": lambda: self.taxable_return > -1,
            "accounts: names must be unique": lambda: len(set(names)) == len(names),
            "accounts: kind ira or roth, balance 0 or more, rate above -100%, owner a listed person": lambda: all(
                a.kind in ("ira", "roth") and a.balance >= 0 and a.rate > -1 and 0 <= a.owner < len(self.people) for a in self.accounts
            ),
            "conversions, qcds, spouse_birth_year: need existing traditional IRAs and valid years and amounts": lambda: scenario_ok(self),
            "accounts: spouse_birth_year must match the partner": lambda: all(
                a.spouse_birth_year in (None, self.people[1 - a.owner].birth_year)  # a couple: the partner
                for a in self.accounts
                if len(self.people) == 2 and 0 <= a.owner < 2
            ),
            "people: birth_year no later than start_year": lambda: all(p.birth_year <= self.start_year for p in self.people),
            "people: birth_month 1 to 12": lambda: all(1 <= p.birth_month <= 12 for p in self.people),
            "events: person must be a listed person": lambda: all(e.person < len(self.people) for e in self.events),
            "aca: one benchmark per person": lambda: self.aca is None or len(self.aca.benchmark) == len(self.people),  # SPEC 6.2
            "spia: annuitant a listed person, paid from a valid account": lambda: (
                self.spia is None or (self.spia.annuitant < len(self.people) and self.spia.kind(self.live) is not None)
            ),
            "allocation: must name existing accounts": lambda: self.allocation is None or self.allocation.valid_for(names),
            "people: rmd_start_age 72 or more": lambda: all(p.rmd_start_age is None or p.rmd_start_age >= 72 for p in self.people),
            "people: qcd_offset 0 or more": lambda: all(p.qcd_offset >= 0 for p in self.people),
            "withdrawal_order: existing accounts, each once": lambda: (
                self.withdrawal_order is None
                or (set(self.withdrawal_order) <= set(names) and len(set(self.withdrawal_order)) == len(self.withdrawal_order))
            ),
            "accounts: inherited IRA settings": lambda: inh.valid(self.accounts, self.people),
            "ss_case: primary, alternate or none": lambda: self.ss_case in ("primary", "alternate", "none"),
            "ss_alt: one valid benefit per listed person": lambda: valid_income(self, self.ss_alt),
            "ss_alt_cut: 0 to 1": lambda: self.ss_alt_cut is None or 0 <= self.ss_alt_cut[0] <= 1,
            "base_withdrawal_adjust: one per account and withdrawal": lambda: (
                len({(n, i) for n, i, _ in self.base_withdrawal_adjust}) == len(self.base_withdrawal_adjust)
            ),
            "base_withdrawal_adjust: must name a traditional IRA withdrawal": lambda: all(
                any(
                    a.name == n and a.kind == "ira" and a.include and not a.inherited and 0 <= i < len(a.withdrawals) for a in self.accounts
                )
                for n, i, _ in self.base_withdrawal_adjust
            ),  # SPEC 9.1: traditional IRAs
        }
        if broken := next((r for r, ok in rules.items() if not ok()), None):
            raise ValueError(f"invalid scenario: {broken}")

    @property
    def live_qcds(self) -> tuple[Qcd, ...]:
        """The QCD streams that are paid: those switched on (SPEC 7.5)."""
        return tuple(q for q in self.qcds if q.include)

    @property
    def live_events(self) -> tuple[Event, ...]:
        """The cash events that happen: those switched on (SPEC 5.4)."""
        return tuple(e for e in self.events if e.include)

    @property
    def live(self) -> tuple[Account, ...]:
        """The accounts in the projection: those switched on (SPEC 7.4)."""
        return tuple(a for a in self.accounts if a.include)

    def data(self, year: int) -> dict:
        """The year's reference data under this scenario's indexing and law change (SPEC 8.1, 8 step 6)."""
        return year_data(year, self.federal_index, self.round_to, self.law_change)


@dataclass
class YearRow:
    year: int
    age: int  # person 1
    start: dict[str, Decimal]  # "taxable" plus each account name
    earnings: dict[str, Decimal]
    end: dict[str, Decimal]
    rmd: Decimal
    scheduled: Decimal  # scheduled withdrawals, all accounts
    automatic: Decimal  # automatic withdrawals, all accounts
    interest: Decimal  # ordinary taxable interest and dividends
    qualified_dividends: Decimal
    living_expenses: Decimal
    temporary_expenses: Decimal
    tax: Tax
    iterations: int  # automatic-withdrawal solver passes (0 = not run)
    household: HouseholdYear | None = None  # filing status, Social Security, other income, taxable benefits
    conversion: Decimal = D(0)  # Roth conversion (SPEC 7.6)
    contributions: Decimal = D(0)  # all accounts (SPEC 7.1)
    qcd: Decimal = D(0)  # paid to charity from the IRAs (SPEC 7.5)
    inherited_rmd: Decimal = D(0)  # the part of `rmd` paid by inherited IRAs (SPEC 9.2 reports it apart)
    medicare: MedicareYear | None = None
    events: EventYear | None = None
    spia: SpiaYear | None = None
    tax_exempt: Decimal = D(0)  # taxable account's tax-exempt earnings (4.4)
    undistributed: Decimal = D(0)  # taxable earnings never taxed (4.4)
    qcd_taxable: Decimal = D(0)  # QCD not excluded because of contributions after 70 1/2 (7.5)
    flows: dict[str, Decimal] | None = None  # net flow per account before earnings and tax: end = start + flows + earnings (- tax)
    aca: AcaYear | None = None  # premium tax credit estimate (SPEC 6.2); the net premium also leaves taxable when `in_expenses`
    qcd_rmd: Decimal = D(0)  # the part of `rmd` paid to charity as QCDs: it never reaches the taxable account (SPEC 7.5)
    basis: Decimal = D(0)  # taxable account's cost basis at year end (SPEC 4.5); parity: its balance (P18)
    realized_gain: Decimal = D(0)  # LTCG realized by selling to cover the year's outflows (SPEC 4.5)
    aca_eligible: tuple[bool, ...] = ()  # per person: RPM's ACA flag (SPEC 6.2), whether or not the Medicare model is on
    penalty: Decimal = D(0)  # 10% early-withdrawal penalty (SPEC 8.4); also `tax.penalty`, and inside `tax.total`
    fill_by: tuple[str, str] | None = (
        None  # what set a fill year's conversion (SPEC 7.6.2): ("minimum", ""), ("limit", label) or ("all", source IRA)
    )


@dataclass
class Projection:
    rows: list[YearRow]
    warnings: list[str]


def early_months(ew, age, birth_month) -> int:
    """SPEC 8.4: whole months of the year before the owner's 59 1/2 date, on the 1st of the birth month (0 to 12)."""
    return max(0, min(12, int(ew["age"] * 12) - 1 - 12 * age + birth_month))


def _earnings(rate, start, end_before, r):
    """SPEC 4.1: rate x average of start and end-before-earnings; nothing if that end is <= 0;
    a loss never exceeds that end."""
    if end_before <= 0:
        return D(0)
    return max(-end_before, r(rate * (start + end_before) / 2))


def _account_earnings(rate, start, avail, take, cap, r):
    """IRA/Roth earnings with an automatic draw `take` (4.1). An account drained to its cap ends at
    exactly 0 (7.7); one with nothing left before automatic draws earns nothing."""
    if avail <= 0:
        return D(0)
    if take > 0 and take >= cap:
        return take - avail
    return max(take - avail, r(rate * (start + avail - take) / 2))


def _drain_cap(rate, start, avail, r):
    """Largest automatic withdrawal T that leaves the account at zero after its own earnings (SPEC 7.7):
    avail - T + rate x (start + avail - T) / 2 = 0, the 4.1 average with T as a flow."""
    if avail <= 0:
        return D(0)
    return max(D(0), r((avail + rate * (start + avail) / 2) / (1 + rate / 2)))


def with_ss_case(s: Scenario) -> Scenario:
    """The scenario with its Social Security case applied: `ss` and `ss_cut` become the chosen set (SPEC 11.1)."""
    if s.ss_case == "primary":
        return s
    alt = s.ss_case == "alternate"
    return replace(s, ss=s.ss_alt if alt else (), ss_cut=s.ss_alt_cut if alt else None, ss_case="primary")


@dataclass
class _Run:
    """What one projection keeps: the inputs fixed for the run, then the state handed from each year to the next."""

    s: Scenario
    r: Callable[[Decimal], Decimal]
    data_for: Callable[[int], dict]
    accts: dict[str, Account]  # the live accounts
    conv_acct: str | None
    order: tuple[str, ...]  # automatic-withdrawal order (SPEC 7.7)
    kinds: dict[str, RebalKind]  # the 4.3 rebalancing orders
    track: bool  # 4.5: a blank basis is the opening balance, so growth from the start is taxed when sold; parity ignores basis (P18)
    h: Household
    med: Medicare | None
    credit: Aca | None
    spia: SpiaState | None
    state_years: list
    # carried from one year to the next
    bal: dict[str, Decimal]  # start balances of the accounts
    taxable: Decimal  # start balance of the taxable account
    basis: Decimal  # its cost basis (SPEC 4.5)
    item: Decimal  # the itemized deduction, grown from the rounded figure set in year 1
    clear: Decimal  # SPEC 8.4.1: the conversion account's opening layer, then one layer per conversion year
    layers: tuple
    last_amount: dict[tuple[str, int], Decimal]  # uncapped scheduled amount, by (account, index)
    qcd_offset: list[Decimal]
    living: Decimal | None = None
    prior_tax: Decimal = D(0)
    unlisted_warned: bool = False


@dataclass
class _Year:
    """One plan year's fixed inputs: the year's data and household, and the SPIA and event figures (SPEC 3.1 step 3)."""

    n: int
    year: int
    ages: list[int]
    d: dict
    hy: HouseholdYear
    itemized: Decimal
    foreign: Decimal
    ew: dict  # early-withdrawal figures (SPEC 8.4)
    rate: dict[str, Decimal]  # return rates; an account arriving this year is set to 0 (7.4)
    sp: SpiaYear
    ev: EventYear
    buy: dict[str, Decimal]  # SPIA purchase, by funding account


@dataclass
class _Draws:
    """One trial's RMDs, scheduled withdrawals and conversion, per account (SPEC 3.1 step 3)."""

    rmd: dict[str, Decimal]
    sched: dict[str, Decimal]
    avail: dict[str, Decimal]  # before automatic withdrawals and earnings
    contrib: dict[str, Decimal]
    taxed_rmd: dict[str, Decimal]
    qcd: dict[str, Decimal]
    qown: dict[str, int]  # whose age and limit apply to each account's QCDs and early-withdrawal months
    qcd_tax: dict[str, Decimal]
    conv_total: Decimal
    arrive: dict[str, Decimal]  # an inherited IRA arriving this year (7.4)
    la: dict[tuple[str, int], Decimal]  # the trial's copies of the carried state, committed when the trial is the answer
    qo: list[Decimal]
    tw: list[Warn]


@dataclass
class _Trial:
    """Everything a trial year fixes before the automatic-withdrawal solve: draws, expenses and the taxable account's cash."""

    dr: _Draws
    young: dict[str, int]  # traditional IRAs with months before 59 1/2 (SPEC 8.4)
    mc: int  # the same for the conversion account (8.4.1)
    young_sched: Decimal
    iy: IrmaaYear | None
    irmaa: Decimal
    yl: Decimal  # living expenses
    temp: Decimal
    agi_adj: Decimal
    inflow: Decimal  # cash into and out of the taxable account before W, earnings and tax; 4.5 needs the two apart
    outflow: Decimal
    cash: Decimal
    avg: dict[str, Decimal]  # parity only (P16a)
    earn0: dict[str, Decimal]
    caps: dict[str, Decimal]
    capacity: Decimal


class _Out(typing.NamedTuple):
    """A trial's result for a given automatic withdrawal."""

    paid: Decimal  # automatic withdrawals actually drawn
    take: dict[str, Decimal]
    earn_t: Decimal
    earn: dict[str, Decimal]
    interest: Decimal
    qd: Decimal
    tax: Tax
    te: Decimal
    undist: Decimal
    aca: AcaYear | None
    gain: Decimal = D(0)  # SPEC 4.5, added by `_settle`


def _start(s: Scenario, data_for) -> _Run:
    r = lambda x: rnd(x, s.round_to)
    data_for = functools.cache(data_for or s.data)  # read-only within a run
    accts = {a.name: a for a in s.live}
    conv_acct = s.conversions.target if s.conversions else None
    # SPEC 7.7 default: person 1 IRA, person 2 IRA, inherited IRAs, person 1 Roth, person 2 Roth, conversion account
    rank = lambda n: (1, 0) if accts[n].inherited else (3, 0) if n == conv_acct else (2 * (accts[n].kind == "roth"), accts[n].owner)
    order = tuple(n for n in s.withdrawal_order if n in accts) if s.withdrawal_order is not None else tuple(sorted(accts, key=rank))
    bal = {n: D(0) if inh.arrives(a, s.start_year) else r(a.balance) for n, a in accts.items()}
    taxable = r(s.taxable_balance)
    basis = taxable if s.taxable_basis is None else s.taxable_basis
    kinds = {
        "taxable": "taxable",
        **{n: "inherited" if a.inherited else "conversion" if n == conv_acct else a.kind for n, a in accts.items()},
    }  # the 4.3 rebalancing orders
    h = Household(s, data_for)
    return _Run(
        s=s,
        r=r,
        data_for=data_for,
        accts=accts,
        conv_acct=conv_acct,
        order=order,
        kinds=kinds,
        track=not s.parity,
        h=h,
        med=Medicare(s.medicare, s.inflation, s.federal_index, s.round_to, s.start_year) if s.medicare else None,
        credit=Aca(s.aca, s.federal_index, s.round_to) if s.aca else None,
        spia=SpiaState(s.spia, s.spia.kind(s.live), r, s.parity) if s.spia else None,
        state_years=state_schedule(
            s.states, s.state_move_year, s.start_year, s.years, s.round_to, [2 if h.mfj(s.start_year + n) else 1 for n in range(s.years)]
        ),
        bal=bal,
        taxable=taxable,
        basis=basis,
        item=s.itemized,
        clear=bal.get(conv_acct, D(0)),
        layers=(),
        last_amount={},
        qcd_offset=[p.qcd_offset for p in s.people],
    )


def _spia_events(c: _Run, year: int, ages: list[int], hy: HouseholdYear, warns: list) -> tuple[SpiaYear, EventYear, dict]:
    """3.1 step 3: SPIA purchase (5.3) and events (5.4), judged on start balances."""
    s = c.s
    sp = (
        c.spia.year(
            year,
            ages[s.spia.annuitant],
            c.taxable if s.spia.funding == "taxable" else c.bal[s.spia.funding],
            hy.alive[s.spia.annuitant],
        )
        if c.spia
        else SpiaYear()
    )
    if sp.warning:
        warns.append(sp.warning)
    ev = events_for(s.live_events, ages, hy.alive, c.r)  # while the person is alive (5.4)
    return sp, ev, {s.spia.funding: sp.purchase} if c.spia else {}


def _open_year(c: _Run, n: int, warns: list) -> _Year:
    s = c.s
    year = s.start_year + n
    ages = [year - p.birth_year for p in s.people]
    d = c.data_for(year)
    hy = c.h.year(year)
    if n:
        c.item = rnd(c.item * (1 + s.itemized_change), D(50))  # grows from the rounded figure, set in year 1
    itemized = c.item if s.itemized_end_year is None or year <= s.itemized_end_year else D(0)
    foreign = dict(s.medicare.excluded_foreign_income).get(year, D(0)) if s.medicare else D(0)
    rate = {"taxable": s.taxable_return, **{name: a.rate for name, a in c.accts.items()}}
    if s.allocation:
        rate = s.allocation.rates(ages[0], rate)  # SPEC 4.2: class-mix rates, glide path
    sp, ev, buy = _spia_events(c, year, ages, hy, warns)
    return _Year(n, year, ages, d, hy, itemized, foreign, d["federal"]["early_withdrawal"], rate, sp, ev, buy)


def _rmd(c: _Run, y: _Year, name: str, a: Account) -> Decimal:
    """3.1 step 3: the account's RMD on its start balance (SPEC 3, 7.3, 7.4)."""
    s, r = c.s, c.r
    if a.inherited:  # the beneficiary's own timeline, also after their death (not SPEC 3's survivor rule)
        return inh.rmd(a, y.year, s.people[a.owner].birth_year, c.bal[name], y.d, r)
    if a.kind != "ira":
        return D(0)
    table = y.d["rmd"]["start_age_by_birth_year"]
    rp = c.h.rmd_person(a.owner, y.year)  # the survivor after the owner's death (SPEC 3)
    owner, rage = s.people[rp], y.ages[rp]
    start_age = owner.rmd_start_age or max(sa for by, sa in table if by <= owner.birth_year)
    if rage < start_age:
        return D(0)
    # Joint Life only while owner and spouse beneficiary both live (SPEC 3, 7.3)
    joint = a.spouse_birth_year is not None and rp == a.owner and (len(s.people) < 2 or c.h.alive(1 - a.owner, y.year))
    spouse = y.year - a.spouse_birth_year if joint else None
    return max(D(0), r(c.bal[name] / rmd_divisor(y.d, rage, spouse)))


def _withdrawals(
    c: _Run, y: _Year, name: str, a: Account, left: Decimal, floor: Decimal, la: dict, tw: list
) -> tuple[Decimal, Decimal, Decimal]:
    """3.1 step 3: the account's scheduled withdrawals, each capped at what is left, with the conversion after withdrawal 1
    and before 2 (7.6). Returns (left, paid, conversion)."""
    s, r, year = c.s, c.r, y.year
    age = y.ages[a.owner]
    paid, cv = D(0), None
    for i, w in enumerate(a.withdrawals):
        if i == 1:  # the conversion comes after scheduled withdrawal 1 and before 2 (SPEC 3.1)
            cv = convert(s.conversions, name, year, age, left, la, r, tw, floor)
            left = left - cv
        if age < w.start_age or (w.end_age is not None and age > w.end_age):
            continue
        prev = la.get((name, i))
        want = r(w.amount) if prev is None else max(D(0), r(prev * (1 + w.change)))
        la[name, i] = want  # grows from the uncapped amount (V28)
        take = min(want, max(D(0), left))
        if take < want:
            text = f"{year}: scheduled withdrawal from {name} capped at {take} (wanted {want})"
            tw.append(Warn(text, "wd_cap", year, dict(account=name, take=take, want=want)))
        left, paid = left - take, paid + take
    if cv is None:  # fewer than two schedules: the conversion follows them all
        cv = convert(s.conversions, name, year, age, left, la, r, tw, floor)
        left = left - cv
    take = entered_withdrawal(s.conversions, name, year, left, r, tw)  # conversion account, entered by year
    return left - take, paid + take, cv


def _scheduled(c: _Run, y: _Year, floor: Decimal) -> _Draws:
    """3.1 step 3: RMD on the start balance, then scheduled withdrawals, each capped at what is left. A trial changes only
    its own copies of the carried state; the trial that ends the search commits them (`_close_year`)."""
    s, r, h, accts, year = c.s, c.r, c.h, c.accts, y.year
    la, qo, tw = dict(c.last_amount), list(c.qcd_offset), []
    rmd, sched, avail, contrib, taxed_rmd, conv_in = {}, {}, {}, {}, {}, {}
    # an IRA taken over at a death is the survivor's for QCDs; an inherited IRA stays its beneficiary's (7.5)
    qown = {n: a.owner if a.inherited else h.rmd_person(a.owner, year) for n, a in accts.items()}
    qcd = qcd_amounts(s.live_qcds, qown, y.ages, y.d, year, s.federal_index, c.bal, r, tw)
    conv_total = D(0)
    # Inherited IRAs arriving this year join at year end: no RMD or earnings (rate 0), but withdrawable (7.4).
    arrive = {n: r(a.balance) if inh.arrives(a, s.start_year) and a.inherited.year == year else D(0) for n, a in accts.items()}
    y.rate.update({n: D(0) for n in accts if arrive[n]})
    for name, a in sorted(accts.items(), key=lambda kv: kv[1].kind == "roth"):  # IRAs first: they feed the conversion account
        contrib[name] = contribution(a, y.ages[a.owner], la, r) if h.alive(a.owner, year) else D(0)  # none after death
        rmd[name] = _rmd(c, y, name, a)
        # a QCD counts toward the RMD: the IRA pays the larger, only the rest is taxable income (SPEC 7.5)
        taxed_rmd[name] = rmd[name] - min(rmd[name], qcd.get(name, D(0)))
        left = c.bal[name] + arrive[name] + contrib[name] + conv_in.get(name, D(0)) - max(rmd[name], qcd.get(name, D(0)))
        left -= y.buy.get(name, D(0))  # SPIA purchase: after the RMD, before withdrawal 1 and the conversion (3.1)
        left, paid, cv = _withdrawals(c, y, name, a, left, floor, la, tw)
        if cv:
            conv_total, conv_in[s.conversions.target] = conv_total + cv, cv
        sched[name], avail[name] = paid, left  # avail: before automatic withdrawals and earnings
    qcd_tax = qcd_taxable(qcd, qown, qo, contrib, accts, y.ages, y.d)
    return _Draws(rmd, sched, avail, contrib, taxed_rmd, qcd, qown, qcd_tax, conv_total, arrive, la, qo, tw)


def _early_base(c: _Run, y: _Year, dr: _Draws) -> tuple[dict[str, int], int, Decimal]:
    """SPEC 8.4: the penalty base is scheduled and automatic draws from traditional IRAs, pro rata to the months of the year
    before the owner reaches 59 1/2. RMDs, conversions, QCDs and inherited IRAs are never in `sched` or `take` for this
    purpose. Parity: RPM has none. Returns (months by IRA, the conversion account's months, the scheduled part of the base)."""
    s, ew, ages = c.s, y.ew, y.ages
    young = (
        {}
        if s.parity
        else {
            n: m
            for n, a in c.accts.items()
            if a.kind == "ira" and not a.inherited and (m := early_months(ew, ages[dr.qown[n]], s.people[dr.qown[n]].birth_month))
        }
    )
    # SPEC 8.4.1: the conversion account's early layers join the base, by its owner's months
    cq = dr.qown.get(c.conv_acct)
    mc = 0 if s.parity or c.conv_acct not in c.accts else early_months(ew, ages[cq], s.people[cq].birth_month)
    return young, mc, sum((dr.sched[n] * m / 12 for n, m in young.items()), D(0))


def _expenses(c: _Run, y: _Year) -> tuple[Decimal, Decimal, Decimal]:
    """Living expenses (year 1 as entered, then inflation and step changes), temporary expenses, and the AGI adjustment."""
    s, r, year = c.s, c.r, y.year
    if c.living is None:
        yl = r(s.living_expenses)
    else:
        yl = c.living * (1 + s.inflation)
        for step_age, pct in s.steps:
            if step_age == y.ages[0]:
                yl *= 1 + pct
        yl = r(yl)
    temp = sum((e.amount for e in s.temporary_expenses if e.start_year <= year <= e.end_year), D(0))
    # one-off adjustment (SPEC 6): a taxable outflow like `temp`, but never part of next year's `living` base;
    # reported with the temporary expenses
    temp += sum((r(a) for yr, a in s.expense_adjustments if yr == year), D(0))
    agi_adj = sum((r(a) for yr, a in s.agi_adjustments if yr == year), D(0))
    return yl, temp, agi_adj


def _trial_setup(c: _Run, y: _Year, floor: Decimal) -> _Trial:
    """One trial year up to the automatic-withdrawal solve: step 3 draws, step 5 IRMAA, expenses and the taxable cash."""
    s, r, order, accts = c.s, c.r, c.order, c.accts
    dr = _scheduled(c, y, floor)
    young, mc, young_sched = _early_base(c, y, dr)
    # Step 5: IRMAA from two years earlier (6.1), added to living expenses unless reported only.
    iy = c.med.begin(y.year, y.ages, c.h.death, y.hy.mfj) if c.med else None
    irmaa = iy.irmaa if iy and s.medicare.irmaa_in_expenses else D(0)
    yl, temp, agi_adj = _expenses(c, y)
    # Steps 6-8: earnings, automatic withdrawals and tax. Automatic withdrawals W are flows in the
    # earnings average (4.1) and add taxable income, so everything is evaluated for a given W.
    premiums = iy.premiums if iy else D(0)
    taxable_buy = y.sp.purchase if c.spia and s.spia.funding == "taxable" else D(0)
    # cash into and out of the taxable account before W, earnings and tax; 4.5 needs the two apart
    inflow = sum(dr.taxed_rmd.values()) + sum(dr.sched.values()) + y.hy.income + y.sp.payment + y.ev.cash_in
    outflow = sum(dr.contrib.values()) + yl + irmaa + temp + premiums + y.ev.cash_out + taxable_buy
    cash = c.taxable + inflow - outflow
    avg, earn0 = {}, {}
    if s.parity:  # P16a: the average leaves out automatic withdrawals
        avg = dr.avail
        earn0 = {nm: _earnings(y.rate[nm], c.bal[nm], avg[nm], r) for nm in accts}
        caps = {nm: max(D(0), dr.avail[nm] + earn0[nm]) for nm in order}  # drained to 0, its earnings fixed (7.7)
    else:
        caps = {nm: _drain_cap(y.rate[nm], c.bal[nm], dr.avail[nm], r) for nm in order}
    return _Trial(dr, young, mc, young_sched, iy, irmaa, yl, temp, agi_adj, inflow, outflow, cash, avg, earn0, caps, sum(caps.values()))


def _trial_earnings(c: _Run, y: _Year, t: _Trial, W: Decimal, addback: Decimal):
    """SPEC 4.1 and 4.3-4.4 for an automatic withdrawal W: (draw per account, W left undrawn, taxable earnings, account
    earnings, tax-exempt earnings). `addback`: P13's sizing pass leaves IRA contributions out of the taxable average."""
    s, r, accts, al, rate = c.s, c.r, c.accts, c.s.allocation, y.rate
    avail, arrive = t.dr.avail, t.dr.arrive
    take, left = {}, W
    for name in c.order:
        take[name] = min(left, t.caps[name])
        left -= take[name]
    earn_t = _earnings(rate["taxable"], c.taxable, t.cash + W - left + addback, r)
    earn = (
        t.earn0
        if s.parity
        else {
            name: _account_earnings(rate[name], c.bal[name], avail[name], take.get(name, D(0)), t.caps.get(name, D(0)), r) for name in accts
        }
    )
    te = D(0)
    if al:  # SPEC 4.3 rebalancing replaces the rate-based earnings; 4.4 split
        end_b = {
            "taxable": t.cash + W - left + addback,
            **{nm: t.avg[nm] if s.parity else avail[nm] - take.get(nm, D(0)) for nm in accts},
        }
        keep = {nm for nm in accts if take.get(nm, D(0)) > 0 and take[nm] >= t.caps[nm]}  # drained: 7.7
        start_b = {"taxable": c.taxable, **c.bal}
        for nm in (nm for nm in accts if arrive[nm]):  # an inherited IRA arriving this year (7.4)
            end_b[nm] = D(0)  # outside the portfolio until it arrives at year end: no earnings, in every mode
        e, te = al.earnings(y.ages[0], start_b, end_b, c.kinds, s.parity, r, {"taxable": earn_t, **earn}, keep)
        earn_t, earn = (
            e["taxable"],
            {nm: D(0) if arrive[nm] else e[nm] for nm in accts},
        )  # an arriving account earns 0 (R5)
    return take, left, earn_t, earn, te


def _nontaxable_ss(hy: HouseholdYear) -> Decimal:
    return sum(hy.ss, D(0)) - hy.ss_taxable  # ACA MAGI adds it (6.2)


def _trial_tax(c: _Run, y: _Year, t: _Trial, take: dict, earn_t: Decimal, te: Decimal, gain: Decimal):
    """SPEC 8 steps 1-7 for a trial's earnings and draws: (interest, qualified dividends, tax-exempt earnings, undistributed
    earnings, tax, ACA estimate). `gain`: the SPEC 4.5 gain, taxed as LTCG."""
    s, r, h, hy, d, accts, al, dr, sp, ev = c.s, c.r, c.h, y.hy, y.d, c.accts, c.s.allocation, t.dr, y.sp, y.ev
    year, ages, itemized, foreign = y.year, y.ages, y.itemized, y.foreign
    income = max(D(0), earn_t)  # a loss lowers the balance but is not income
    qd = r(s.qualified_share * income)
    interest = income - qd
    undist = D(0)
    if al:
        te, undist, qd, interest = al.split(income, te, s.qualified_share, r)
    dist = sum((dr.taxed_rmd[nm] + dr.sched[nm] + take.get(nm, D(0)) for nm, a in accts.items() if a.kind == "ira"), D(0))
    dist += dr.conv_total + sum(dr.qcd_tax.values())  # IRA distributions and conversions, net of excluded QCDs (8.2)
    ira = dist - sum((dr.contrib[nm] for nm, a in accts.items() if a.kind == "ira"), D(0))  # IRA contributions are deducted
    ordinary = ira + interest + hy.ordinary + sp.taxable + t.agi_adj
    ltcg = qd + ev.ltcg + gain
    hy.ss_taxable = h.taxable_ss(hy, ordinary + ltcg + te)  # SPEC 8 step 2: provisional income
    st = None
    if c.state_years:  # on federal AGI, before federal tax: NIIT allocates state tax when itemizing (8 step 5)
        streams = {"ira": dist, "ltcg": ltcg, "ss": hy.ss_taxable, "exempt_interest": te, **hy.by_stream}
        st = state_tax(
            c.state_years[y.n], ordinary + hy.ss_taxable + ltcg, streams, s.round_to, count=2 if hy.mfj else 1, itemized=itemized
        )
    tax = federal_tax(
        d,
        hy.filer_ages[0],
        ordinary + hy.ss_taxable,
        ltcg,
        interest + ltcg + sp.nii,
        s.round_to,
        mfj=hy.mfj,
        ages=hy.filer_ages,
        itemized=itemized,
        foreign=foreign,
        state_tax=st.tax if st else D(0),
    )
    if st:  # state tax joins the total, so it is paid and sized like federal (SPEC 8.2)
        tax = replace(tax, state=st, total=tax.total + st.tax)
    early_layers = draw_layers(
        c.clear, c.layers + ((year, dr.conv_total),), year, dr.sched.get(c.conv_acct, D(0)) + take.get(c.conv_acct, D(0))
    )[2]
    pen = r(
        y.ew["rate"] * (t.young_sched + sum((take.get(n, D(0)) * m / 12 for n, m in t.young.items()), D(0)) + early_layers * t.mc / 12)
    )  # SPEC 8.4 and 8.4.1, in the solve (8.3); a trial leaves the layers as they were
    tax = replace(tax, penalty=pen, total=tax.total + pen)
    if s.exclude_taxes:  # SPEC 8 item 7: every income tax is 0; the return lines stay
        tax = replace(tax, ordinary_tax=D(0), qd_tax=D(0), niit=D(0), penalty=D(0), total=D(0), state=replace(tax.state, tax=D(0)))
    aca = (
        c.credit.year(year, ages, hy.alive, 2 if hy.mfj else 1, aca_magi(tax.agi, te, foreign, _nontaxable_ss(hy), s.round_to))
        if c.credit
        else None
    )
    return interest, qd, te, undist, tax, aca


def _trial(c: _Run, y: _Year, t: _Trial, W: Decimal, addback: Decimal, gain: Decimal) -> _Out:
    """The year for a given automatic withdrawal W (SPEC 8.3): earnings, then tax."""
    take, left, earn_t, earn, te = _trial_earnings(c, y, t, W, addback)
    interest, qd, te, undist, tax, aca = _trial_tax(c, y, t, take, earn_t, te, gain)
    return _Out(W - left, take, earn_t, earn, interest, qd, tax, te, undist, aca)


def _paid(c: _Run, aca: AcaYear | None) -> Decimal:
    """The net ACA premium, an expense (6.2)."""
    return aca.premium if aca and c.s.aca.in_expenses else D(0)


def _realized(c: _Run, t: _Trial, out: _Out) -> tuple[Decimal, Decimal]:
    """SPEC 4.5 for one trial: (realized gain, year-end basis), from the trial's own tax and premium.
    Taxed earnings are paid out as cash, and cash pays the outflows first; only the rest is sold."""
    payout = out.interest + out.qd + out.te
    cash_in, need = t.inflow + out.paid + payout, t.outflow + out.tax.total + _paid(c, out.aca)
    value, surplus = c.taxable + out.earn_t - payout, max(D(0), cash_in - need)  # value: start balance + undistributed (or the loss)
    if value <= 0:
        return D(0), c.basis + surplus
    sale = min(max(D(0), need - cash_in), value)
    return c.r(max(D(0), sale * (1 - c.basis / value))), c.basis * (1 - sale / value) + surplus  # basis above value: no gain


def _settle(c: _Run, y: _Year, t: _Trial, W: Decimal, addback: Decimal = D(0)) -> _Out:
    """`_trial` plus the 4.5 gain it implies, solved together (8.3). Iterating up from 0 only ever raises the
    gain (tax and premium rise with it), so it settles on an exact repeat; no basis (parity P18): no gain."""
    gain = D(0)
    for _ in range(MAX_ITER):
        used = gain
        out = _trial(c, y, t, W, addback, used)
        new = _realized(c, t, out)[0] if c.track else D(0)
        if new == gain:
            break
        gain = new
    else:  # out of passes: return the gain this out's tax was computed with, not the newer one
        # ponytail: no warning; each pass shrinks the step by marginal rate x gain ratio, so ~30 passes
        # reach $0.01. Add a Warn kind if this ever fires.
        gain = used
    return out._replace(gain=gain)


def _auto_solve(c: _Run, y: _Year, t: _Trial) -> tuple[int, _Out]:
    """SPEC 8.3: size the automatic withdrawal W to keep the taxable account at its minimum. Returns (passes, result)."""
    s, r = c.s, c.r
    W, iters = D(0), 0
    out = _settle(c, y, t, W)
    if s.auto_withdrawals and s.parity:  # P13: one pass, earnings without W and without IRA contributions
        z = _settle(c, y, t, D(0), sum(t.dr.contrib.values()))
        need = s.taxable_minimum - (t.cash + z.earn_t - c.prior_tax - _paid(c, z.aca))
        W, iters = r(min(max(D(0), need), t.capacity)), 1
        out = _settle(c, y, t, W)
    elif s.auto_withdrawals:
        before = None  # the trial amount two passes back
        for iters in range(1, MAX_ITER + 1):  # noqa: B007 (read after the loop)
            sizing_tax = c.prior_tax if s.parity else out.tax.total  # parity: P1, prior year's tax, 0 in year 1
            need = s.taxable_minimum - (t.cash + out.earn_t - sizing_tax - _paid(c, out.aca))  # shortfall before W's own cash
            new = r(min(max(D(0), need), t.capacity))
            done = abs(new - W) <= TOL  # rounded steps: equal when Round_To > 1 (SPEC 8.3)
            if not done and new == before:  # rounding alternates between two amounts: take the larger, which meets the minimum
                new, done = max(new, W), True
            before, W = W, new
            out = _settle(c, y, t, W)
            if done:
                break
        else:
            text = f"{y.year}: automatic withdrawal did not converge in {MAX_ITER} iterations"
            t.dr.tw.append(Warn(text, "auto_nonconv", y.year, dict(iterations=MAX_ITER)))
    return iters, out


def _fill_feedback(
    c: _Run, y: _Year, t: _Trial, out: _Out, search, active: list, cur: int | None, done: list
) -> tuple[int | None, Decimal] | None:
    """SPEC 7.6.1, 7.6.2: tell the fill search how the trial came out for limit `cur`. Returns the next (limit, conversion floor)
    to try, or None when the trial just run is the year's answer (after its warnings). `active` is [(slot, Fill)]."""
    s, cfg, year, conv_total = c.s, c.s.conversions, y.year, t.dr.conv_total
    magi = medicare_magi(out.tax.agi, out.te, y.foreign, s.round_to)  # the one MAGI the ACA credit uses too (6.2)
    check = lambda f: fill_check(s, f, y.d, year, y.hy.mfj, out.tax, magi, magi + _nontaxable_ss(y.hy))
    try:
        if cur is None:  # the closing trial at the year's answer: nothing to judge
            return search.send(None)
        ok, measure, limit = check(active[cur][1])
        return search.send((ok, conv_total, limit - measure))
    except StopIteration as e:
        over, capped, _ = e.value
        done.append(e.value)
        several = len(cfg.fills) > 1  # the warnings name their limit only when there is a choice
        for i in over:  # the last trial is the one with no fill: every failing limit is judged on it
            slot, f = active[i]
            _, measure, limit = check(f)
            data = dict(kind=f.kind, level=f.value, measure=measure, limit=limit) | (dict(slot=slot) if several else {})
            which = f"target {slot + 1} ({f.label()})" if several else "target"
            t.dr.tw.append(Warn(f"{year}: fill {which} already exceeded with no fill ({measure} over {limit})", "fill_over", year, data))
        if capped and conv_total:  # nothing to warn about once the IRA is empty
            names = " and ".join(f"target {slot + 1} ({f.label()})" for slot, f in active)
            text = f"{year}: fill limited to {conv_total}, all the {cfg.source} can convert; " + (
                f"{names} {'has' if len(active) == 1 else 'have'} room left" if several else "the target has room left"
            )
            data = dict(converted=conv_total, source=cfg.source) | (dict(slots=tuple(slot for slot, _ in active)) if several else {})
            t.dr.tw.append(Warn(text, "fill_capped", year, data))
    return None


def _roth_early_warning(c: _Run, y: _Year, dr: _Draws, take: dict, cdraw: Decimal, cearn: Decimal, warns: list) -> None:
    """SPEC 8.4: Roth draws, and conversion-account draws that reach earnings, by an owner with any of the year before 59 1/2,
    the survivor after a death (qown)."""
    s, year = c.s, y.year
    early = {
        n: (cdraw if cearn else D(0)) if n == c.conv_acct else dr.sched[n] + take.get(n, D(0))
        for n, a in c.accts.items()
        if a.kind == "roth" and c.h.alive(dr.qown[n], year) and early_months(y.ew, y.ages[dr.qown[n]], s.people[dr.qown[n]].birth_month)
    }
    early = {n: v for n, v in early.items() if v > 0}
    if early:
        text = f"{year}: Roth withdrawal from {', '.join(early)} before 59½; tax on Roth earnings is not modeled"
        warns.append(Warn(text, "roth_early", year, dict(accounts=tuple(early), amount=sum(early.values(), D(0)))))


def _end_warnings(c: _Run, y: _Year, end: dict[str, Decimal], warns: list) -> None:
    s, accts, year = c.s, c.accts, y.year
    if s.auto_withdrawals and end["taxable"] < s.taxable_minimum - max(TOL, s.round_to):
        text = f"{year}: taxable ends at {end['taxable']}, below its minimum {s.taxable_minimum}"
        warns.append(Warn(text, "taxable_min", year, dict(end=end["taxable"], minimum=s.taxable_minimum)))
        idle = [nm for nm in accts if nm not in c.order and end[nm] > 0]
        if idle and not c.unlisted_warned:
            c.unlisted_warned = True
            text = f"{year}: {', '.join(idle)} not in the withdrawal order, never drawn automatically"
            warns.append(Warn(text, "idle_accounts", year, dict(accounts=tuple(idle))))
    warns += [Warn(f"{year}: {k} ended negative ({v})", "negative", year, dict(account=k, balance=v)) for k, v in end.items() if v < 0]
    warns += inh.deadline_warnings(accts, end, year, s.start_year)


def _close_year(c: _Run, y: _Year, t: _Trial, out: _Out, iters: int, warns: list, fill_by: tuple[str, str] | None = None) -> YearRow:
    """SPEC 3.1 step 9 and the year's warnings: commit the answer trial's state, then hand the end balances to the next year."""
    s, r, accts, dr, year, hy = c.s, c.r, c.accts, t.dr, y.year, y.hy
    paid_auto, take, earn_t, earn, interest, qd, tax, te, undist, aca, gain = out
    c.last_amount, c.qcd_offset, c.living = dr.la, dr.qo, t.yl
    warns += dr.tw
    # SPEC 8.4.1: commit the year's draw to the layers, once
    cdraw = dr.sched.get(c.conv_acct, D(0)) + take.get(c.conv_acct, D(0))
    c.clear, c.layers, _, cearn = draw_layers(c.clear, c.layers + ((year, dr.conv_total),), year, cdraw)
    _roth_early_warning(c, y, dr, take, cdraw, cearn, warns)

    # Step 9: tax is paid from the taxable account; end balances.
    end = {"taxable": r(t.cash + paid_auto + earn_t - tax.total - _paid(c, aca))}
    end.update({name: r(dr.avail[name] - take.get(name, D(0)) + earn[name]) for name in accts})
    basis = max(
        D(0), _realized(c, t, out)[1] if c.track else end["taxable"]
    )  # from the start basis; kept below, once the row has been read
    _end_warnings(c, y, end, warns)
    my = c.med.end(year, t.iy, tax.agi, te) if c.med else None
    flags = aca_flags(
        year,
        y.ages,
        hy.alive,
        2 if hy.mfj else 1,
        medicare_magi(tax.agi, te, y.foreign, s.round_to),
        _nontaxable_ss(hy),
        s.federal_index,
    )
    row = YearRow(
        year,
        y.ages[0],
        {"taxable": c.taxable, **c.bal},
        {"taxable": earn_t, **earn},
        end,
        sum(dr.rmd.values(), D(0)),
        sum(dr.sched.values(), D(0)),
        paid_auto,
        interest,
        qd,
        t.yl + t.irmaa,
        t.temp,
        tax,
        iters,
        hy,
        dr.conv_total,
        sum(dr.contrib.values(), D(0)),
        sum(dr.qcd.values(), D(0)),
        sum((v for k, v in dr.rmd.items() if accts[k].inherited), D(0)),
        my,
        y.ev if s.live_events else None,
        y.sp if c.spia else None,
        te,
        undist,
        sum(dr.qcd_tax.values(), D(0)),
        {"taxable": t.cash + paid_auto - c.taxable, **{nm: dr.avail[nm] - take.get(nm, D(0)) - c.bal[nm] for nm in accts}},
        aca,
        sum(dr.rmd.values(), D(0)) - sum(dr.taxed_rmd.values(), D(0)),
        basis,
        gain,
        flags,
        tax.penalty,
        fill_by,
    )
    c.basis = basis
    c.taxable, c.bal, c.prior_tax = end["taxable"], {k: v for k, v in end.items() if k != "taxable"}, tax.total
    return row


def project(s: Scenario, data_for=None) -> Projection:
    s = with_ss_case(s)
    c = _start(s, data_for)
    rows, warns = [], []
    for n in range(c.h.n):
        y = _open_year(c, n, warns)
        # SPEC 7.6.1: a fill-to-target year is evaluated in trials of the conversion; undo what a trial changed.
        cfg = s.conversions
        age = cfg and y.ages[c.accts[cfg.source].owner]
        active = [(slot, f) for slot, f in enumerate(cfg.fills) if fill_active(f, age)] if cfg else []  # 7.6.2: ranges may overlap
        search = fill_year(fill_step(s.round_to, s.auto_withdrawals), len(active)) if active else None
        cur, floor, done = *(next(search) if search else (0, D(0))), []
        while True:
            t = _trial_setup(c, y, floor)
            iters, out = _auto_solve(c, y, t)
            if search and (nxt := _fill_feedback(c, y, t, out, search, active, cur, done)) is not None:
                cur, floor = nxt
                continue
            break
        by = fill_set_by(done[0], active, cfg.source, t.dr.conv_total) if done else None
        rows.append(_close_year(c, y, t, out, iters, warns, by))
    return Projection(rows, warns)
