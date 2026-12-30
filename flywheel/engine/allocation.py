"""Asset-class returns, glide path, rebalancing and the taxable-earnings split (SPEC 4.2-4.4)."""

from dataclasses import dataclass, field
from decimal import Decimal

D = Decimal
KINDS = ("taxable", "roth", "conversion", "ira", "inherited")  # account kinds the rebalancing order knows


@dataclass(frozen=True)
class ClassReturns:
    """Nominal return of each asset class (SPEC 4.2); used exactly, never rounded to 0.1% (V41)."""

    stocks: Decimal
    bonds: Decimal
    tax_exempt: Decimal
    money_market: Decimal

    def __post_init__(self):
        if not all(x > -1 for x in (self.stocks, self.bonds, self.tax_exempt, self.money_market)):
            raise ValueError(f"invalid class returns: {self}")


@dataclass(frozen=True)
class Mix:
    """Class mix of one account. Money market is the remainder (SPEC 4.2)."""

    stocks: Decimal
    bonds: Decimal = D(0)
    tax_exempt: Decimal = D(0)

    def __post_init__(self):
        if not (min(self.stocks, self.bonds, self.tax_exempt) >= 0 and self.stocks + self.bonds + self.tax_exempt <= 1):
            raise ValueError(f"invalid mix: {self}")

    @property
    def money_market(self) -> Decimal:
        return 1 - self.stocks - self.bonds - self.tax_exempt


@dataclass(frozen=True)
class Allocation:
    """Return method, allocation and taxable-earnings split inputs (SPEC 4.2-4.4).

    method "a": the accounts' own rates are used; only the 4.4 split applies (tax_exempt_share).
    method "c": `returns` and a `mixes` entry for "taxable" and every account. mode "o" keeps each
    account's mix; "t-r" / "r-t" rebalance to `target`, the portfolio stock share (method c only).
    From `change_age` (person 1's age) `mixes_after` and `target_after` apply; class returns do not change.
    """

    method: str = "a"
    mode: str = "o"
    returns: ClassReturns | None = None
    mixes: dict[str, Mix] = field(default_factory=dict)
    target: Decimal | None = None
    change_age: int | None = None
    mixes_after: dict[str, Mix] | None = None
    target_after: Decimal | None = None
    tax_exempt_share: Decimal = D(0)  # method a: tax-exempt share of taxable earnings (4.4)
    undistributed_share: Decimal = D(0)  # 4.4: share of non-tax-exempt earnings never taxed

    def __post_init__(self):
        c = self.method == "c"
        rebal = self.mode in ("t-r", "r-t")
        glide = self.change_age is not None
        ok = (
            self.method in ("a", "c")
            and self.mode in ("o", "t-r", "r-t")
            and (c or (not rebal and not glide and self.returns is None and not self.mixes))  # V42, 4.2
            and (not c or (self.returns is not None and "taxable" in self.mixes))
            and (not rebal or self.target is not None)
            and (self.target is None or 0 <= self.target <= 1)
            and (self.target_after is None or 0 <= self.target_after <= 1)
            and (not glide or (self.change_age >= 0 and self.mixes_after is not None and (not rebal or self.target_after is not None)))
            and all(m.tax_exempt == 0 for n, m in {**self.mixes, **(self.mixes_after or {})}.items() if n != "taxable")
            and 0 <= self.tax_exempt_share <= 1
            and 0 <= self.undistributed_share <= 1
        )
        if not ok:
            raise ValueError(f"invalid allocation: {self}")

    def valid_for(self, names) -> bool:
        """Every account (and the taxable account) has a mix in each phase; no stray names."""
        want = {"taxable", *names}
        return not self.mixes or (set(self.mixes) == want and (self.mixes_after is None or set(self.mixes_after) == want))

    def _changed(self, age):
        return self.change_age is not None and age >= self.change_age

    def mix(self, name, age) -> Mix:
        return (self.mixes_after if self._changed(age) else self.mixes)[name]

    def _target(self, age):
        return self.target_after if self._changed(age) else self.target

    def rates(self, age, base: dict) -> dict:
        """Account rates for the year: `base` (method a) or the mix-weighted class return (method c)."""
        if self.method == "a":
            return base
        c = self.returns
        return {
            n: (m := self.mix(n, age)).stocks * c.stocks + m.bonds * c.bonds + m.tax_exempt * c.tax_exempt + m.money_market * c.money_market
            for n in base
        }

    def earnings(self, age, start, end_before, kinds, parity, r, base, keep=()):
        """Earnings by account name (incl. "taxable") and the taxable account's tax-exempt earnings.

        `base`: earnings the core computed from `rates` (mode o); rebalancing replaces them except for
        accounts in `keep` (drained by automatic withdrawals, 7.7). start/end_before: balances before
        earnings and tax, so the flows are end_before - start."""
        e, te_reb = dict(base), None
        if self.mode != "o":
            reb, te_reb = self.rebalance(age, start, end_before, kinds, parity, r)
            e = {n: base[n] if n in keep else reb[n] for n in base}
        return e, self.tax_exempt(age, start["taxable"], end_before["taxable"], e["taxable"], parity, r, te_reb)

    def tax_exempt(self, age, start, end_before, earn, parity, r, rebalanced=None):
        """Tax-exempt earnings of the taxable account (4.4 step 1; P8, P9)."""
        if self.method == "a":
            return r(self.tax_exempt_share * max(D(0), earn))
        if end_before <= 0:
            return D(0)
        if rebalanced is not None and not parity:
            return rebalanced
        a = self.mix("taxable", age).tax_exempt
        b = self.mixes["taxable"].tax_exempt if parity else a  # P9: flows keep the first mix
        return r(self.returns.tax_exempt * (2 * start * a + (end_before - start) * b) / 2)

    def split(self, income, te, qualified, r):
        """4.4: -> (tax-exempt, undistributed, qualified/LTCG, ordinary interest) of the taxable earnings."""
        rest = max(D(0), income - te)
        undist = r(self.undistributed_share * rest)
        qd = min(r(qualified * rest), rest - undist)  # shares summing past 1 cannot make interest negative
        return te, undist, qd, rest - undist - qd

    def rebalance(self, age, start, end_before, kinds, parity, r):
        """4.3: -> (earnings by account, taxable tax-exempt earnings). P5-P8 behind `parity`."""
        main, short, residual = _orders(self.mode, kinds)
        mix = {n: self.mix(n, age) for n in start}
        flow = {n: end_before[n] - start[n] for n in start}
        fshare = {n: mix[n].stocks for n in start}  # stock share that splits an account's flows
        inh = [n for n in start if kinds[n] == "inherited"]
        if parity and len(inh) > 1 and residual:
            fshare[inh[1]] = fshare[residual]  # P7
        counted = lambda n: not parity or n == "taxable"  # P6: only the taxable account's flows count
        target = max(D(0), sum(start.values()) + sum(flow[n] for n in start if counted(n))) * self._target(age)
        desired = {n: max(D(0), start[n]) * mix[n].stocks for n in start}
        room = {n: max(D(0), start[n]) - desired[n] for n in start}
        want = target - sum(flow[n] * fshare[n] for n in start if counted(n)) - sum(desired.values())
        adj = dict(desired)
        for n in short:  # 4.3 step 4: shortfall goes to accounts with room
            if want <= 0:
                break
            adj[n] += (give := min(want, room[n]))
            want -= give

        held, fstock, left = {}, {}, target  # 4.3 step 3: stock in a fixed order
        for n in main:
            f = flow[n] * fshare[n]
            if parity and kinds[n] == "taxable" and self.mode == "r-t":
                f = min(f, max(D(0), left))  # P6: taxable flow stock capped by the target left
            c = f if counted(n) else D(0)
            if n == residual:
                held[n] = max(D(0), left - c)
                if not parity:
                    held[n] = min(held[n], max(D(0), start[n]))  # P5: uncapped in parity
            else:
                held[n] = max(D(0), min(adj[n], left - c))
            fstock[n] = max(f, -held[n])  # step 5: an outflow cannot exceed the stock held
            left -= held[n] + (fstock[n] if counted(n) else 0)

        c = self.returns
        earn, te = {}, D(0)
        for n in start:
            if end_before[n] <= 0:
                earn[n] = D(0)
                continue
            m = mix[n]
            avg_stock = held[n] + fstock[n] / 2
            avg_rest = (start[n] - held[n] + end_before[n] - held[n] - fstock[n]) / 2
            rest = 1 - m.stocks
            # non-stock dollars keep the account's non-stock mix; 100% stocks has none to keep, so bonds.
            # P8: all non-stock dollars earn the bond return.
            w = (D(1), D(0), D(0)) if parity or rest == 0 else (m.bonds / rest, m.tax_exempt / rest, m.money_market / rest)
            earn[n] = r(c.stocks * avg_stock + avg_rest * (w[0] * c.bonds + w[1] * c.tax_exempt + w[2] * c.money_market))
            if n == "taxable":
                te = r(avg_rest * w[1] * c.tax_exempt)
        return earn, te


def _orders(mode, kinds):
    """Account names in the 4.3 placement order, the shortfall order, and the residual account (IRA 1)."""
    if not set(kinds.values()) <= set(KINDS):
        raise ValueError(f"unknown account kinds: {set(kinds.values()) - set(KINDS)}")
    of = lambda k: [n for n in kinds if kinds[n] == k]
    first = of("roth") + of("conversion") + of("taxable") if mode == "r-t" else of("taxable") + of("roth") + of("conversion")
    ira = of("ira")
    return first + ira[1:] + of("inherited") + ira[:1], first + ira + of("inherited"), ira[0] if ira else None
