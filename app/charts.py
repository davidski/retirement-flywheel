"""Server-rendered SVG charts (SPEC 11.1). Each returns a Chart: the SVG, a legend and a data table that says the
same thing in text. Styling is by class (app/static/input.css); the figures are floats already in the view's dollars."""

import math
from dataclasses import dataclass
from html import escape

W, H, L, R, T, B = 1180, 330, 78, 24, 26, 52


@dataclass
class Chart:
    svg: str
    label: str  # what the picture shows, for assistive technology
    key: list[tuple[str, str]]  # (css class of the swatch, text)
    headers: list[str]
    rows: list[list[str]]


def money(x: float, short=True) -> str:
    a = abs(x)
    s = (
        f"{a / 1e6:.2f}".rstrip("0").rstrip(".") + "M"
        if a >= 1e6
        else f"{a / 1e3:.0f}k"
        if a >= 1e4 or (a >= 1e3 and a % 1e3 == 0)
        else f"{a:,.0f}"
    )
    return ("−" if x < 0 else "") + "$" + s


def ticks(lo: float, hi: float, n: int = 5) -> list[float]:
    span = (hi - lo) or 1
    raw = span / n
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw)
    t, out = math.floor(lo / step) * step, []
    while t <= hi + step / 2:
        out.append(round(t, 6))
        t += step
    return out


class Frame:
    def __init__(self, ages, years, lo, hi, right=None, fmt=money):
        self.ages, self.years, self.n, self.fmt = ages, years, len(ages), fmt
        self.ticks = ticks(lo, hi)
        self.lo, self.hi = self.ticks[0], self.ticks[-1]
        self.right = right  # (max, formatter) for a second axis in percent
        self.r = R + (44 if right else 0)

    def x(self, i):
        return L + (W - L - self.r) * i / max(self.n - 1, 1)

    def xb(self, i):  # bar centre
        return L + (W - L - self.r) * (i + 0.5) / self.n

    def y(self, v):
        return T + (H - T - B) * (self.hi - v) / ((self.hi - self.lo) or 1)

    def yr(self, v):
        return T + (H - T - B) * (1 - v / self.right)

    def frame(self, bars=False):
        out = [
            f'<line x1="{L}" x2="{W - self.r}" y1="{self.y(t):.1f}" y2="{self.y(t):.1f}" class="ch-grid"/>'
            f'<text x="{L - 8}" y="{self.y(t) + 4:.1f}" text-anchor="end" class="ch-ax">{self.fmt(t)}</text>'
            for t in self.ticks
        ]
        if self.right:
            for k in range(0, 6):
                v = self.right * k / 5
                out.append(f'<text x="{W - self.r + 8}" y="{self.yr(v) + 4:.1f}" class="ch-ax">{v * 100:.0f}%</text>')
        for i in range(self.n):
            if self.ages[i] % 5 == 0 or (self.n <= 12):
                xx = self.xb(i) if bars else self.x(i)
                out.append(
                    f'<line x1="{xx:.1f}" x2="{xx:.1f}" y1="{H - B}" y2="{H - B + 5}" class="ch-tick"/>'
                    f'<text x="{xx:.1f}" y="{H - B + 19}" text-anchor="middle" class="ch-ax">{self.ages[i]}</text>'
                    f'<text x="{xx:.1f}" y="{H - B + 33}" text-anchor="middle" class="ch-ax2">{self.years[i]}</text>'
                )
        out.append(f'<text x="{W - self.r}" y="{H - 2}" text-anchor="end" class="ch-ax">Age of person 1, and year</text>')
        return "".join(out)

    def layout(self, marks):
        """Place each mark's label to the right of its rule (to the left near the edge), on the first row where it
        crosses no other rule and overlaps no other label. A rule starts at its label's row, so a label only has to
        avoid rules that are already running at its row. -> [(x, label, row, left)]"""
        placed = []
        for age, label in sorted(marks):
            i = next((k for k, a in enumerate(self.ages) if a == age), None)
            if i is None:
                continue
            x, w = self.x(i), 6.6 * len(label)
            left = x + 6 + w > W - self.r
            span = (x - 6 - w, x - 6) if left else (x + 6, x + 6 + w)
            for row in range(12):
                if all(
                    not (span[0] - 2 <= xk <= span[1] + 2 and rk <= row)  # rule k runs through this label
                    and not (sk[0] - 2 <= x <= sk[1] + 2 and row <= rk)  # this rule runs through label k
                    and not (rk == row and span[0] < sk[1] + 4 and sk[0] < span[1] + 4)  # labels overlap
                    for xk, _, rk, sk in placed
                ):
                    break
            placed.append((x, label, row, span))
        return [(x, label, row, span[1] < x) for x, label, row, span in placed]

    def marks(self, marks):
        """Vertical rules with labels (SS claiming, first RMD, deaths)."""
        out = []
        for x, label, row, left in self.layout(marks):
            y = T + row * 15
            out.append(
                f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{y}" y2="{H - B}" class="ch-mark"/>'
                f'<text x="{x + (-6 if left else 6):.1f}" y="{y + 12}"{' text-anchor="end"' if left else ""} class="ch-ml">{escape(label)}</text>'
            )
        return "".join(out)


def _svg(f, body, label):
    return f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="{escape(label)}" class="chart">{f.frame(body[1])}{body[0]}</svg>'


def _line(f, vals, cls, right=False):
    yy = f.yr if right else f.y
    return f'<polyline points="{" ".join(f"{f.x(i):.1f},{yy(v):.1f}" for i, v in enumerate(vals))}" class="{cls}"/>'


def _cols(f, **named):
    """Table of named series: {header: (formatter, values)}."""
    headers = ["Age", "Year", *named]
    rows = [[str(f.ages[i]), str(f.years[i]), *[fmt(v[i]) for fmt, v in named.values()]] for i in range(f.n)]
    return headers, rows


def balance(ages, years, plan, base, marks, base_label="Baseline: the same plan with no conversions") -> Chart:
    lo = min(plan + base)
    f = Frame(ages, years, lo if lo < 0 else lo * 0.85, max(plan + base) * 1.04)
    area = (
        f"{f.x(0):.1f},{f.y(f.lo):.1f} "
        + " ".join(f"{f.x(i):.1f},{f.y(v):.1f}" for i, v in enumerate(plan))
        + f" {f.x(f.n - 1):.1f},{f.y(f.lo):.1f}"
    )
    body = f'<polygon points="{area}" class="ch-area"/>' + _line(f, base, "ch-base") + _line(f, plan, "ch-plan") + f.marks(marks)
    label = f"Portfolio balance, plan against baseline, ages {ages[0]} to {ages[-1]}. Data table below."
    h, r = _cols(
        f,
        **{
            "Plan": (money, plan),
            "Baseline": (money, base),
            "Plan minus baseline": (lambda x: money(x), [a - b for a, b in zip(plan, base)]),
        },
    )
    return Chart(_svg(f, (body, False), label), label, [("k-plan", "Plan"), ("k-base", base_label)], h, r)


def stacked(ages, years, series: dict[str, list[float]]) -> Chart:
    names = list(series)
    tot = [sum(max(series[k][i], 0) for k in names) for i in range(len(ages))]
    f = Frame(ages, years, 0, max(tot) * 1.04 or 1)
    below, body = [0.0] * len(ages), []
    for j, k in enumerate(names):
        top = [below[i] + max(series[k][i], 0) for i in range(len(ages))]
        pts = (
            " ".join(f"{f.x(i):.1f},{f.y(top[i]):.1f}" for i in range(len(ages)))
            + " "
            + " ".join(f"{f.x(i):.1f},{f.y(below[i]):.1f}" for i in reversed(range(len(ages))))
        )
        body.append(f'<polygon points="{pts}" class="f{j % 6} ch-stack"/>')
        below = top
    label = f"Balance of each account, stacked, ages {ages[0]} to {ages[-1]}. Data table below."
    h, r = _cols(f, **{k: (money, v) for k, v in series.items()}, Total=(money, tot))
    return Chart(_svg(f, ("".join(body), False), label), label, [(f"f{j % 6}", k) for j, k in enumerate(names)], h, r)


def cashflow(ages, years, parts: dict[str, list[float]], out: dict[str, list[float]]) -> Chart:
    """Bars: money in by source. Line: living expenses and taxes together (what the household has to cover)."""
    n = len(ages)
    tot = [sum(max(p[i], 0) for p in parts.values()) for i in range(n)]
    spend = [sum(o[i] for o in out.values()) for i in range(n)]
    f = Frame(ages, years, 0, max(tot + spend) * 1.04 or 1)
    bw = (W - L - f.r) / n * 0.72
    below, body = [0.0] * n, []
    for j, vals in enumerate(parts.values()):
        for i in range(n):
            v = max(vals[i], 0)
            if v:
                body.append(
                    f'<rect x="{f.xb(i) - bw / 2:.1f}" y="{f.y(below[i] + v):.1f}" width="{bw:.1f}" height="{f.y(below[i]) - f.y(below[i] + v):.1f}" class="f{j % 6}"/>'
                )
            below[i] += v
    body.append('<polyline points="' + " ".join(f"{f.xb(i):.1f},{f.y(v):.1f}" for i, v in enumerate(spend)) + '" class="ch-spend"/>')
    label = f"Money in by source against living expenses and taxes, ages {ages[0]} to {ages[-1]}. Data table below."
    h, r = _cols(
        f, **{k: (money, v) for k, v in parts.items()}, **{k: (money, v) for k, v in out.items()}, **{"Expenses and taxes": (money, spend)}
    )
    return Chart(
        _svg(f, ("".join(body), True), label),
        label,
        [(f"f{j % 6}", k) for j, k in enumerate(parts)] + [("k-spend", "Living expenses and taxes")],
        h,
        r,
    )


def taxes(ages, years, federal: list[float], state: list[float], avg: list[float], marg: list[float]) -> Chart:
    n = len(ages)
    top = max(max(marg + avg), 0.05)
    rmax = math.ceil(top * 20) / 20  # next 5%
    f = Frame(ages, years, 0, max(a + b for a, b in zip(federal, state)) * 1.08 or 1, right=rmax)
    bw = (W - L - f.r) / n * 0.72
    body = []
    for i in range(n):
        for k, (v, cls) in enumerate(((federal[i], "f0"), (state[i], "f1"))):
            base = federal[i] if k else 0
            if v > 0:
                body.append(
                    f'<rect x="{f.xb(i) - bw / 2:.1f}" y="{f.y(base + v):.1f}" width="{bw:.1f}" height="{f.y(base) - f.y(base + v):.1f}" class="{cls}"/>'
                )
    for vals, cls in ((marg, "ch-marg"), (avg, "ch-avg")):
        body.append('<polyline points="' + " ".join(f"{f.xb(i):.1f},{f.yr(v):.1f}" for i, v in enumerate(vals)) + f'" class="{cls}"/>')
    pc = lambda x: f"{x * 100:.1f}%"
    label = f"Federal and state tax with average and marginal federal rates, ages {ages[0]} to {ages[-1]}. Data table below."
    h, r = _cols(
        f,
        **{
            "Federal tax": (money, federal),
            "State tax": (money, state),
            "Average federal rate": (pc, avg),
            "Marginal federal rate": (pc, marg),
        },
    )
    return Chart(
        _svg(f, ("".join(body), True), label),
        label,
        [("f0", "Federal tax"), ("f1", "State tax"), ("k-marg", "Marginal rate (right axis)"), ("k-avg", "Average rate (right axis)")],
        h,
        r,
    )


def rate(ages, years, plan: list[float], base: list[float]) -> Chart:
    pc = lambda x: f"{x * 100:.0f}%" if abs(x * 100 - round(x * 100)) < 1e-9 or x == 0 else f"{x * 100:.1f}%"
    f = Frame(ages, years, min(0, *plan, *base), max(plan + base + [0.01]) * 1.1, fmt=pc)
    body = _line(f, base, "ch-base") + _line(f, plan, "ch-plan")
    label = f"Withdrawal rate, plan against baseline, ages {ages[0]} to {ages[-1]}. Data table below."
    h, r = _cols(f, **{"Plan": (lambda x: f"{x * 100:.1f}%", plan), "Baseline": (lambda x: f"{x * 100:.1f}%", base)})
    return Chart(_svg(f, (body, False), label), label, [("k-plan", "Plan"), ("k-base", "Baseline")], h, r)


def sweep(names: list[str], vals: list[float], fmt, best: int | None, higher: bool, what: str) -> Chart:
    """One measure across the sweep's targets (SPEC 9.5), plan minus baseline: one bar per target on one axis that
    includes 0. A bar is the plan's colour where the plan beats the baseline on this measure and the unfavourable
    colour where it does not; the best target is outlined and labelled."""
    n = len(vals)
    tk = ticks(min(0, *vals), max(0, *vals))
    lo, hi = tk[0], tk[-1]
    y = lambda v: T + (H - T - B) * (hi - v) / ((hi - lo) or 1)
    bw = (W - L - R) / n
    xc = lambda i: L + bw * (i + 0.5)
    out = [
        f'<line x1="{L}" x2="{W - R}" y1="{y(t):.1f}" y2="{y(t):.1f}" class="{"ch-zero" if t == 0 else "ch-grid"}"/>'
        f'<text x="{L - 8}" y="{y(t) + 4:.1f}" text-anchor="end" class="ch-ax">{fmt(t)}</text>'
        for t in tk
    ]
    out.append(f'<text x="{L}" y="14" class="ch-ax">{escape(what)}, plan minus baseline</text>')
    for i, (name, v) in enumerate(zip(names, vals)):
        out.append(f'<text x="{xc(i):.1f}" y="{H - B + 19}" text-anchor="middle" class="ch-ax">{escape(name)}</text>')
        if v:
            good = (v > 0) == higher
            top, bottom = sorted((y(v), y(0)))
            out.append(
                f'<rect x="{xc(i) - bw * 0.3:.1f}" y="{top:.1f}" width="{bw * 0.6:.1f}" height="{bottom - top:.1f}" '
                f'class="{"ch-good" if good else "ch-worse"}{" ch-best" if i == best else ""}"/>'
            )
    out.append(f'<text x="{W - R}" y="{H - 2}" text-anchor="end" class="ch-ax">Fill target</text>')
    if best is not None:
        v = vals[best]
        edge = "start" if best == 0 else "end" if best == n - 1 else "middle"
        x = xc(best) + (-bw * 0.3 if edge == "start" else bw * 0.3 if edge == "end" else 0)
        out.append(
            f'<text x="{x:.1f}" y="{y(v) + (-8 if v > 0 else 18):.1f}" text-anchor="{edge}" class="ch-ml ch-bl">Best: {escape(names[best])}, {fmt(v)}</text>'
        )
    label = f"{what}, plan minus baseline, by fill target." + (f" Best: {names[best]}, {fmt(vals[best])}." if best is not None else "")
    svg = f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="{escape(label)}" class="chart">{"".join(out)}</svg>'
    rows = [[nm, fmt(v)] for nm, v in zip(names, vals)]
    return Chart(svg, label, [("sw-good", "Better than the baseline"), ("sw-worse", "Worse than the baseline")], ["Target", what], rows)
