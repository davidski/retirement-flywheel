"""Multi-year projection (SPEC 3, 3.1, 4.1, 6, 7): one person, taxable + traditional IRA + Roth."""
from dataclasses import dataclass
from decimal import Decimal

from .events import Event, EventYear, Spia, SpiaState, SpiaYear, events_for
from .medicare import Medicare, MedicareConfig, MedicareYear
from .tax import Tax, federal_tax, rnd, year_data

D = Decimal
MAX_ITER, TOL = 50, D(1)  # automatic-withdrawal solve (SPEC 8.3)


@dataclass(frozen=True)
class Person:
    birth_year: int
    rmd_start_age: int | None = None  # None = SECURE 2.0 age for the birth year (data file)


@dataclass(frozen=True)
class Withdrawal:
    """Scheduled withdrawal (SPEC 7.2). Starts the first plan year at or after start_age."""
    amount: Decimal
    change: Decimal = D(0)  # yearly growth of the scheduled amount
    start_age: int = 0
    end_age: int | None = None  # last age paid; None = horizon

    def __post_init__(self):
        if not (self.amount >= 0 and self.change > -1 and self.start_age >= 0
                and (self.end_age is None or self.end_age >= self.start_age)):
            raise ValueError(f"invalid withdrawal: {self}")


@dataclass(frozen=True)
class Account:
    """A tax-deferred ("ira") or tax-free ("roth") account. The taxable account is joint, on Scenario."""
    name: str
    kind: str  # "ira" or "roth"
    balance: Decimal
    rate: Decimal  # nominal return (method a)
    owner: int = 0  # index into Scenario.people
    withdrawals: tuple[Withdrawal, ...] = ()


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
    auto_withdrawals: bool = False
    taxable_minimum: Decimal = D(0)
    withdrawal_order: tuple[str, ...] | None = None  # account names; None = IRAs then Roths
    round_to: Decimal = D(100)  # SPEC 3.2; 0.01 = exact cents
    federal_index: Decimal = D(0)  # indexing rate after the last data year (SPEC 8.1)
    parity: bool = False  # RPM quirks: P1 (prior-year tax in the auto-withdrawal size), P2, P11
    medicare: MedicareConfig | None = None  # None = no IRMAA, premiums or ACA flags (SPEC 6)
    spia: Spia | None = None  # SPEC 5.3
    events: tuple[Event, ...] = ()  # SPEC 5.4

    def __post_init__(self):
        names = [a.name for a in self.accounts]
        ok = (
            len(self.people) == 1  # ponytail: couples arrive with the next slice
            and isinstance(self.start_year, int)
            and self.start_year >= 2026  # first data/<year>.toml
            and "taxable" not in names  # reserved for the taxable account
            and all(len(a.withdrawals) <= 2 for a in self.accounts)  # SPEC 7.2
            and 1 <= self.years <= 40  # SPEC 1
            and self.round_to > 0
            and self.living_expenses >= 0
            and self.taxable_minimum >= 0
            and self.inflation > -1
            and self.federal_index > -1
            and all(pct > -1 for _, pct in self.steps)
            and 0 <= self.qualified_share <= 1
            and self.taxable_balance >= 0
            and self.taxable_return > -1
            and len(set(names)) == len(names)
            and all(a.kind in ("ira", "roth") and a.balance >= 0 and a.rate > -1
                    and 0 <= a.owner < len(self.people) for a in self.accounts)
            and all(p.birth_year <= self.start_year for p in self.people)
            and all(e.person < len(self.people) for e in self.events)
            and (self.spia is None or self.spia.kind(self.accounts) is not None)
            and all(p.rmd_start_age is None or p.rmd_start_age >= 72 for p in self.people)
            and (self.withdrawal_order is None or (
                set(self.withdrawal_order) <= set(names)
                and len(set(self.withdrawal_order)) == len(self.withdrawal_order)))
        )
        if not ok:
            raise ValueError(f"invalid scenario: {self}")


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
    medicare: MedicareYear | None = None
    events: EventYear | None = None
    spia: SpiaYear | None = None


@dataclass
class Projection:
    rows: list[YearRow]
    warnings: list[str]


def _earnings(rate, start, end_before, r):
    """SPEC 4.1: rate x average of start and end-before-earnings; nothing if that end is <= 0."""
    return D(0) if end_before <= 0 else r(rate * (start + end_before) / 2)


def _account_earnings(rate, start, avail, take, cap, r):
    """IRA/Roth earnings with an automatic draw `take` (4.1). An account drained to its cap ends at
    exactly 0 (7.7); one with nothing left before automatic draws earns nothing."""
    if avail <= 0:
        return D(0)
    if take > 0 and take >= cap:
        return take - avail
    return r(rate * (start + avail - take) / 2)


def _drain_cap(rate, start, avail, r):
    """Largest automatic withdrawal T that leaves the account at zero after its own earnings (SPEC 7.7):
    avail - T + rate x (start + avail - T) / 2 = 0, the 4.1 average with T as a flow."""
    if avail <= 0:
        return D(0)
    return max(D(0), r((avail + rate * (start + avail) / 2) / (1 + rate / 2)))


def project(s: Scenario, data_for=None) -> Projection:
    r = lambda x: rnd(x, s.round_to)
    data_for = data_for or (lambda y: year_data(y, s.federal_index, s.round_to))
    accts = {a.name: a for a in s.accounts}
    order = s.withdrawal_order if s.withdrawal_order is not None else tuple(sorted(accts, key=lambda n: accts[n].kind == "roth"))
    bal = {n: r(a.balance) for n, a in accts.items()}
    taxable = r(s.taxable_balance)
    unlisted_warned = False
    last_amount: dict[tuple[str, int], Decimal] = {}  # uncapped scheduled amount, by (account, index)
    living, prior_tax = None, D(0)
    med = Medicare(s.medicare, s.inflation, s.federal_index, s.round_to, s.start_year, s.parity) if s.medicare else None
    spia = SpiaState(s.spia, s.spia.kind(s.accounts), r) if s.spia else None
    rows, warns = [], []

    for n in range(s.years):
        year = s.start_year + n
        ages = [year - p.birth_year for p in s.people]
        d = data_for(year)

        # 3.1 step 3: SPIA purchase (5.3) and events (5.4), judged on start balances.
        sp = spia.year(year, ages[0], taxable if s.spia.funding == "taxable" else bal[s.spia.funding]) if spia else SpiaYear()
        if sp.warning:
            warns.append(sp.warning)
        ev = events_for(s.events, ages, [True] * len(ages), r)  # ponytail: deaths arrive with the household slice
        buy = {s.spia.funding: sp.purchase} if spia else {}

        # 3.1 step 3: RMD on the start balance, then scheduled withdrawals, each capped at what is left.
        rmd, sched, avail = {}, {}, {}
        for name, a in accts.items():
            owner, age = s.people[a.owner], ages[a.owner]
            rmd[name] = D(0)
            if a.kind == "ira":
                table = d["rmd"]["start_age_by_birth_year"]
                start_age = owner.rmd_start_age or max(sa for by, sa in table if by <= owner.birth_year)
                if age >= start_age:
                    rmd[name] = max(D(0), r(bal[name] / d["rmd"]["uniform"][str(min(age, 120))]))
            left, paid = bal[name] - rmd[name] - buy.get(name, D(0)), D(0)
            for i, w in enumerate(a.withdrawals):
                if age < w.start_age or (w.end_age is not None and age > w.end_age):
                    continue
                prev = last_amount.get((name, i))
                want = r(w.amount) if prev is None else max(D(0), r(prev * (1 + w.change)))
                last_amount[name, i] = want  # grows from the uncapped amount (V28)
                take = min(want, max(D(0), left))
                if take < want:
                    warns.append(f"{year}: scheduled withdrawal from {name} capped at {take} (wanted {want})")
                left, paid = left - take, paid + take
            sched[name], avail[name] = paid, left  # avail: before automatic withdrawals and earnings

        # Step 5: IRMAA from two years earlier (6.1), added to living expenses unless reported only.
        iy = med.begin(year, ages, [None] * len(ages), False) if med else None  # ponytail: single filer until the household slice
        irmaa = iy.irmaa if iy and s.medicare.irmaa_in_expenses else D(0)

        # Living expenses (year 1 as entered, then inflation and step changes), temporary expenses.
        if living is None:
            living = r(s.living_expenses)
        else:
            living *= 1 + s.inflation
            for step_age, pct in s.steps:
                if step_age == ages[0]:
                    living *= 1 + pct
            living = r(living)
        temp = sum((e.amount for e in s.temporary_expenses if e.start_year <= year <= e.end_year), D(0))

        # Steps 6-8: earnings, automatic withdrawals and tax. Automatic withdrawals W are flows in the
        # earnings average (4.1) and add taxable income, so everything is evaluated for a given W.
        premiums = iy.premiums if iy else D(0)
        taxable_buy = sp.purchase if spia and s.spia.funding == "taxable" else D(0)
        cash = (taxable + sum(rmd.values()) + sum(sched.values()) - living - irmaa - temp  # taxable, before W/earnings/tax
                - premiums + sp.payment + ev.net - taxable_buy)
        caps = {nm: _drain_cap(accts[nm].rate, bal[nm], avail[nm], r) for nm in order}
        capacity = sum(caps.values())

        def settle(W):
            take, left = {}, W
            for name in order:
                take[name] = min(left, caps[name])
                left -= take[name]
            earn_t = _earnings(s.taxable_return, taxable, cash + W - left, r)
            earn = {name: _account_earnings(a.rate, bal[name], avail[name], take.get(name, D(0)),
                                            caps.get(name, D(0)), r) for name, a in accts.items()}
            income = max(D(0), earn_t)  # a loss lowers the balance but is not income
            qd = r(s.qualified_share * income)
            interest = income - qd
            ira = sum((rmd[nm] + sched[nm] + take.get(nm, D(0)) for nm, a in accts.items() if a.kind == "ira"), D(0))
            tax = federal_tax(d, ages[0], ira + interest + sp.taxable, qd + ev.ltcg,
                              interest + qd + ev.ltcg + sp.nii, s.round_to, s.parity)
            return W - left, take, earn_t, earn, interest, qd, tax

        W, iters, out = D(0), 0, None
        out = settle(W)
        if s.auto_withdrawals:
            for iters in range(1, MAX_ITER + 1):
                sizing_tax = prior_tax if s.parity else out[6].total  # parity: P1, prior year's tax, 0 in year 1
                need = s.taxable_minimum - (cash + out[2] - sizing_tax)  # shortfall before W's own cash
                new = r(min(max(D(0), need), capacity))
                done = abs(new - W) <= TOL  # rounded steps: equal when Round_To > 1 (SPEC 8.3)
                W = new
                out = settle(W)
                if done:
                    break
            else:
                warns.append(f"{year}: automatic withdrawal did not converge in {MAX_ITER} iterations")
        paid_auto, take, earn_t, earn, interest, qd, tax = out

        # Step 9: tax is paid from the taxable account; end balances.
        end = {"taxable": r(cash + paid_auto + earn_t - tax.total)}
        end.update({name: r(avail[name] - take.get(name, D(0)) + earn[name]) for name in accts})
        if s.auto_withdrawals and end["taxable"] < s.taxable_minimum - max(TOL, s.round_to):
            warns.append(f"{year}: taxable ends at {end['taxable']}, below its minimum {s.taxable_minimum}")
            idle = [nm for nm in accts if nm not in order and end[nm] > 0]
            if idle and not unlisted_warned:
                unlisted_warned = True
                warns.append(f"{year}: {', '.join(idle)} not in the withdrawal order, never drawn automatically")
        warns += [f"{year}: {k} ended negative ({v})" for k, v in end.items() if v < 0]
        my = med.end(year, ages, [True] * len(ages), 1, iy, tax.agi) if med else None  # tax-exempt interest: allocation slice

        rows.append(YearRow(
            year, ages[0], {"taxable": taxable, **bal}, {"taxable": earn_t, **earn}, end,
            sum(rmd.values(), D(0)), sum(sched.values(), D(0)), paid_auto, interest, qd,
            living + irmaa, temp, tax, iters, my, ev if s.events else None, sp if spia else None,
        ))
        taxable, bal, prior_tax = end["taxable"], {k: v for k, v in end.items() if k != "taxable"}, tax.total

    return Projection(rows, warns)
