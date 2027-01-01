"""Server-rendered SVG charts (SPEC 11.1). Each returns a Chart: the SVG, a legend and a data table that says the
same thing in text. Styling is by class (flywheel/app/static/input.css); the figures are floats already in the view's dollars.

Two rules (SPEC 11.1): one y-axis per panel (to compare two scales, stack aligned panels that share the year axis, see
`_svg`), and area, stacked and bar charts start at zero. Negative values are drawn below a zero rule, never clamped."""

import math
from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import dataclass, replace
from html import escape

W, L, R, T, B, GAP = 1180, 78, 24, 26, 52, 40
PANEL = 252  # a single panel's height


class Age(int):
    """Person 1's age that also carries the year's text for a household ("67 and 65"), shown in the hover tip."""

    def __new__(cls, n, text):
        self = super().__new__(cls, n)
        self.text = text
        return self


@dataclass
class Chart:
    svg: str
    label: str  # what the picture shows, for assistive technology
    key: list[tuple[str, str]]  # (css class of the swatch, text)
    headers: list[str]
    rows: list[list[str]]


@dataclass
class Panel:
    """One single-axis panel: its y range, height, title and a function drawing the data into a Frame."""

    lo: float
    hi: float
    draw: Callable[["Frame"], str]
    h: int = PANEL
    title: str = ""
    fmt: Callable[[float], str] = None  # defaults to money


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
    while not out or out[-1] < hi - step * 1e-9:  # end on a tick at or above `hi`: nothing is drawn past the top gridline
        out.append(round(t, 6))
        t += step
    return out


class Frame:
    """One panel's coordinates: x from the year index, y from the panel's range. `rm` is the right margin (wider when
    series are labelled at their right ends)."""

    def __init__(self, ages, years, lo, hi, fmt=money, top=T, h=PANEL, rm=R):
        self.ages, self.years, self.n, self.fmt = ages, years, len(ages), fmt or money
        self.ticks = ticks(lo, hi)
        self.lo, self.hi = self.ticks[0], self.ticks[-1]
        self.top, self.bot, self.rm = top, top + h, rm

    def x(self, i):
        return L + (W - L - self.rm) * i / max(self.n - 1, 1)

    def xb(self, i):  # bar centre
        return L + (W - L - self.rm) * (i + 0.5) / self.n

    def xe(self, i):  # left edge of year i's cell (i = n: the right edge)
        return L + (W - L - self.rm) * i / self.n

    def y(self, v):
        return self.top + (self.bot - self.top) * (self.hi - v) / ((self.hi - self.lo) or 1)

    def grid(self):
        return "".join(
            f'<line x1="{L}" x2="{W - self.rm}" y1="{self.y(t):.1f}" y2="{self.y(t):.1f}" class="ch-grid"/>'
            f'<text x="{L - 8}" y="{self.y(t) + 4:.1f}" text-anchor="end" class="ch-ax">{self.fmt(t)}</text>'
            for t in self.ticks
        )

    def zero(self):
        """The zero rule, drawn over the data when the panel runs below zero."""
        return (
            f'<line x1="{L}" x2="{W - self.rm}" y1="{self.y(0):.1f}" y2="{self.y(0):.1f}" class="ch-zero"/>'
            if self.lo < 0 < self.hi
            else ""
        )

    def xaxis(self, bars=False):
        out = []
        for i in range(self.n):
            if self.ages[i] % 5 == 0 or (self.n <= 12):
                xx = self.xb(i) if bars else self.x(i)
                out.append(
                    f'<line x1="{xx:.1f}" x2="{xx:.1f}" y1="{self.bot}" y2="{self.bot + 5}" class="ch-tick"/>'
                    f'<text x="{xx:.1f}" y="{self.bot + 19}" text-anchor="middle" class="ch-ax">{self.ages[i]}</text>'
                    f'<text x="{xx:.1f}" y="{self.bot + 33}" text-anchor="middle" class="ch-ax2">{self.years[i]}</text>'
                )
        out.append(f'<text x="{W - self.rm}" y="{self.bot + B - 2}" text-anchor="end" class="ch-ax">Person 1\'s age and year</text>')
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
            left = x + 6 + w > W - self.rm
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
            y = self.top + row * 15
            out.append(
                f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{y}" y2="{self.bot}" class="ch-mark"/>'
                f'<text x="{x + (-6 if left else 6):.1f}" y="{y + 12}"{' text-anchor="end"' if left else ""} class="ch-ml">{escape(label)}</text>'
            )
        return "".join(out)


# Set only inside `shared`: a list that `_svg` fills with each panel's (lo, hi), or a tuple of ranges each panel widens to.
_spans: ContextVar[list | tuple | None] = ContextVar("spans", default=None)


def shared(*draws: Callable[[], "Chart"]) -> list["Chart"]:
    """Draw charts of the same kind on matching y-axes: each panel's range becomes the union of that panel's range across
    the charts, so switching between them shows a real change of height, not a rescaled axis."""
    found = []
    for d in draws:
        found.append([])
        tok = _spans.set(found[-1])
        d()
        _spans.reset(tok)
    union = tuple((min(lo for lo, _ in ps), max(hi for _, hi in ps)) for ps in zip(*found))
    out = []
    for d in draws:
        tok = _spans.set(union)
        out.append(d())
        _spans.reset(tok)
    return out


def _hover(f, tips, bars):
    """Hover by year: per year, a transparent full-height cell (data-tip: the year, age and each series' value as the table
    prints it, see app.js) and a guide rule that CSS shows while the cell is hovered or focused. One cell spans every panel."""
    headers, rows = tips
    xs = [f.xb(i) if bars else f.x(i) for i in range(f.n)]
    edges = [L, *[(a + b) / 2 for a, b in zip(xs, xs[1:])], W - f.rm]
    out = []
    for i, (x, row) in enumerate(zip(xs, rows)):
        who = str(getattr(f.ages[i], "text", row[0]))
        lines = [
            f"{row[1]}, age{'s' if ' ' in who else ''} {escape(who)}",
            *[f"{escape(h)}: {escape(v)}" for h, v in zip(headers[2:], row[2:])],
        ]
        out.append(
            f'<rect x="{edges[i]:.1f}" y="{T}" width="{edges[i + 1] - edges[i]:.1f}" height="{f.bot - T}" class="ch-hit"'
            f' role="img" data-rove data-tip="{"&#10;".join(lines)}" aria-label="{", ".join(lines)}" tabindex="{0 if i == 0 else -1}"/>'  # roving: one tab stop, arrows move (app.js)
            f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{T}" y2="{f.bot}" class="ch-guide"/>'
        )
    return "".join(out)


def _svg(ages, years, panels: list[Panel], label, bars=False, rm=R, marks=(), axis=None, tips=None):
    """The shared panel helper: panels stacked top to bottom on one x scale, each with its own single y-axis, titled on
    its left; the year axis is printed once, under the last panel (`axis(frame)` replaces it for a categorical x). Age marks
    run through the first panel. `tips` = (headers, rows) as in the data table: adds hover by year."""
    top, body, f = T, [], None
    spans = _spans.get()
    if isinstance(spans, list):
        spans += [(p.lo, p.hi) for p in panels]
    elif spans:
        panels = [replace(p, lo=min(p.lo, lo), hi=max(p.hi, hi)) for p, (lo, hi) in zip(panels, spans)]
    for k, p in enumerate(panels):
        f = Frame(ages, years, p.lo, p.hi, p.fmt, top, p.h, rm)
        body += [f.grid(), p.draw(f), f.zero(), f.marks(marks) if k == 0 else ""]
        if p.title:
            body.append(f'<text x="{L}" y="{top - 10}" class="ch-pt">{escape(p.title)}</text>')
        top += p.h + GAP
    height = f.bot + B
    inner = f"{''.join(body)}{axis(f) if axis else f.xaxis(bars)}{_hover(f, tips, bars) if tips else ''}"
    role = "group" if "data-tip" in inner else "img"  # an img hides its focusable children; each of those is an img itself
    return f'<svg viewBox="0 0 {W} {height}" role="{role}" aria-label="{escape(label)}" class="chart" data-rm="{rm}">{inner}</svg>'


def _line(f, vals, cls):
    """A polyline; a None value is a gap, so the line breaks there, and a run of one year is a dot."""
    runs, run = [], []
    for i, v in enumerate(vals + [None]):
        if v is None:
            runs, run = runs + [run], []
        else:
            run.append((f.x(i), f.y(v)))
    return "".join(
        f'<polyline points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in r)}" class="{cls}"/>'
        if len(r) > 1
        else f'<circle cx="{r[0][0]:.1f}" cy="{r[0][1]:.1f}" r="3.5" class="{cls} ch-dot"/>'
        for r in runs
        if r
    )


def _step(f, vals, cls):
    """Annual values as a step line across each year's cell (rates change at year boundaries)."""
    pts = " ".join(f"{f.xe(i):.1f},{f.y(v):.1f} {f.xe(i + 1):.1f},{f.y(v):.1f}" for i, v in enumerate(vals))
    return f'<polyline points="{pts}" class="{cls}"/>'


def _signed(f, vals, uid="ch"):
    """Area and line from the zero rule: plan colour above zero, unfavourable colour below (two clips of one shape)."""
    z, pts = f.y(0), " ".join(f"{f.x(i):.1f},{f.y(v):.1f}" for i, v in enumerate(vals))
    area = f"{f.x(0):.1f},{z:.1f} {pts} {f.x(f.n - 1):.1f},{z:.1f}"
    w = W - L - f.rm
    out = [
        f'<clipPath id="{uid}-pos"><rect x="{L}" y="{f.top}" width="{w}" height="{z - f.top:.1f}"/></clipPath>'
        f'<clipPath id="{uid}-neg"><rect x="{L}" y="{z:.1f}" width="{w}" height="{f.bot - z:.1f}"/></clipPath>'
    ]
    for sign, fill, line in (("pos", "ch-area-pos", "ch-plan"), ("neg", "ch-area-neg", "ch-bad")):
        out.append(
            f'<g clip-path="url(#{uid}-{sign})"><polygon points="{area}" class="{fill}"/><polyline points="{pts}" class="{line}"/></g>'
        )
    return "".join(out)


def _bands(series: list[list[float]]):
    """Stack series in order: positives upward from zero, negatives downward. Returns, per series, value lists
    (pos_lo, pos_hi, neg_lo, neg_hi), and the top and bottom of the whole stack."""
    n = len(series[0])
    pb, nb, out = [0.0] * n, [0.0] * n, []
    for vals in series:
        phi = [pb[i] + max(vals[i], 0) for i in range(n)]
        nlo = [nb[i] + min(vals[i], 0) for i in range(n)]
        out.append((pb, phi, nlo, nb))
        pb, nb = phi, nlo
    return out, pb, nb


def _poly(f, upper, lower, cls):
    pts = (
        " ".join(f"{f.x(i):.1f},{f.y(upper[i]):.1f}" for i in range(f.n))
        + " "
        + " ".join(f"{f.x(i):.1f},{f.y(lower[i]):.1f}" for i in reversed(range(f.n)))
    )
    return f'<polygon points="{pts}" class="{cls} ch-stack"/>'


def _bars(f, upper, lower, cls, bw):
    return "".join(
        f'<rect x="{f.xb(i) - bw / 2:.1f}" y="{f.y(upper[i]):.1f}" width="{bw:.1f}" height="{f.y(lower[i]) - f.y(upper[i]):.1f}" class="{cls}"/>'
        for i in range(f.n)
        if upper[i] > lower[i]
    )


def _clip(text, n=24):
    return text if len(text) <= n else text[: n - 1] + "…"


def _rm(texts):
    """Right margin wide enough for labels set at the right end of the series."""
    return max(R, int(34 + 6.4 * max((len(_clip(t)) for t in texts), default=0)))


def _spread(ys, gap, lo, hi):
    """Push label rows apart to at least `gap`, keeping them in [lo, hi]."""
    order, out, prev = sorted(range(len(ys)), key=ys.__getitem__), list(ys), lo - gap
    for i in order:
        out[i] = max(out[i], prev + gap)
        prev = out[i]
    nxt = hi + gap
    for i in reversed(order):
        out[i] = min(out[i], nxt - gap)
        nxt = out[i]
    return out


def _end_labels(f, items):
    """Direct labels at the right end of each series: [(y, text, swatch class)]. Replaces reading colour off a legend."""
    if not items:
        return ""
    ys = _spread([y for y, _, _ in items], 15, f.top + 6, f.bot - 2)
    x = W - f.rm + 8
    return "".join(
        (
            f'<rect x="{x}" y="{y - 8:.1f}" width="10" height="10" class="{cls}"/>'
            if cls.startswith("f")
            else f'<line x1="{x}" x2="{x + 10}" y1="{y - 3:.1f}" y2="{y - 3:.1f}" class="{cls}"/>'
        )
        + f'<text x="{x + 15}" y="{y + 1:.1f}" class="ch-dl">{escape(_clip(text))}</text>'
        for y, (_, text, cls) in zip(ys, items)
    )


def _cols(ages, years, **named):
    """Table of named series: {header: (formatter, values)}."""
    headers = ["Age", "Year", *named]
    rows = [[str(ages[i]), str(years[i]), *[fmt(v[i]) for fmt, v in named.values()]] for i in range(len(ages))]
    return headers, rows


def _last(f, v, text):
    """A direct label for a series' final value, just right of its end point."""
    return f'<text x="{f.x(f.n - 1) + 8:.1f}" y="{f.y(v) + 4:.1f}" class="ch-dl">{escape(text)}</text>'


def balance(ages, years, plan, base, marks, base_label="Baseline: the same plan with no conversions", unit="") -> Chart:
    """`unit` names the dollars (today's or nominal) in the difference panel's title, which also labels its final value."""
    diff = [a - b for a, b in zip(plan, base)]
    last = ("+" if diff[-1] > 0 else "") + money(diff[-1])
    top = max(0, *plan, *base) * 1.04 or 1  # zero stays in range: the area closes at 0

    def main(f):
        area = (
            f"{f.x(0):.1f},{f.y(0):.1f} "
            + " ".join(f"{f.x(i):.1f},{f.y(v):.1f}" for i, v in enumerate(plan))
            + f" {f.x(f.n - 1):.1f},{f.y(0):.1f}"
        )
        return f'<polygon points="{area}" class="ch-area"/>' + _line(f, base, "ch-base") + _line(f, plan, "ch-plan")

    d_hi, d_lo = max(max(diff), 0), min(min(diff), 0)
    panels = [
        Panel(min(0, *plan, *base) * 1.04, top, main, 230, "Portfolio balance"),
        Panel(
            d_lo * 1.1,
            d_hi * 1.1 or -d_lo * 0.1 or 1,
            lambda f: _signed(f, diff) + _last(f, diff[-1], last),
            110,
            f"Balances, plan minus baseline, {unit}" if unit else "Balances, plan minus baseline",
        ),
    ]
    label = f"Portfolio balance, plan against baseline, ages {ages[0]} to {ages[-1]}, and the difference beneath. Data table below."
    h, r = _cols(ages, years, **{"Plan": (money, plan), "Baseline": (money, base), "Plan minus baseline": (money, diff)})
    return Chart(
        _svg(ages, years, panels, label, marks=marks, rm=_rm([last]), tips=(h, r)),
        label,
        [("k-plan", "Plan"), ("k-base", base_label)],
        h,
        r,
    )


def stacked(ages, years, series: dict[str, list[float]], share=False) -> Chart:
    """Stacked areas of each named series. `share`: each year's values as a share of that year's total, on a 0 to 100% axis."""
    names = list(series)
    if share:
        tots = [sum(series[k][i] for k in names) for i in range(len(ages))]
        series = {k: [v / t if t > 0 else 0.0 for v, t in zip(vs, tots)] for k, vs in series.items()}
    bands, top, bottom = _bands(list(series.values()))
    rm = R

    def draw(f):
        out = []
        for j, (plo, phi, nlo, nhi) in enumerate(bands):
            if any(v > 0 for v in series[names[j]]):
                out.append(_poly(f, phi, plo, f"f{j % 6}"))
            if any(v < 0 for v in series[names[j]]):
                out.append(_poly(f, nhi, nlo, f"f{j % 6}"))
        return "".join(out)

    if share:
        pc = lambda x: f"{x * 100:.0f}%"
        panel = Panel(0, 1, draw, fmt=pc)
        label = f"Share of the portfolio by tax treatment, ages {ages[0]} to {ages[-1]}. Data table below."
        h, r = _cols(ages, years, **{k: (pc, v) for k, v in series.items()})
    else:
        panel = Panel(min(bottom) * 1.04, max(top) * 1.04 or 1, draw)
        label = f"Balance of each account, stacked, ages {ages[0]} to {ages[-1]}. Data table below."
        tot = [sum(series[k][i] for k in names) for i in range(len(ages))]
        h, r = _cols(ages, years, **{k: (money, v) for k, v in series.items()}, Total=(money, tot))
    return Chart(_svg(ages, years, [panel], label, rm=rm, tips=(h, r)), label, [(f"f{j % 6}", k) for j, k in enumerate(names)], h, r)


def cashflow(ages, years, parts: dict[str, list[float]], out: dict[str, list[float]]) -> Chart:
    """Bars: money in by source. Line: living expenses and taxes together (what the household has to cover)."""
    parts = {k: v for k, v in parts.items() if any(v)}  # a source that is 0 every year is left out
    n = len(ages)
    spend = [sum(o[i] for o in out.values()) for i in range(n)]
    bands, top, bottom = _bands(list(parts.values()))
    rm = R

    def draw(f):
        bw = (W - L - f.rm) / n * 0.72
        body = "".join(
            _bars(f, phi, plo, f"f{j % 6}", bw) + _bars(f, nhi, nlo, f"f{j % 6}", bw) for j, (plo, phi, nlo, nhi) in enumerate(bands)
        )
        return body + '<polyline points="' + " ".join(f"{f.xb(i):.1f},{f.y(v):.1f}" for i, v in enumerate(spend)) + '" class="ch-spend"/>'

    panel = Panel(min(*bottom, *spend, 0) * 1.04, max(*top, *spend, 0) * 1.04 or 1, draw)
    label = f"Money in by source against expenses and taxes, ages {ages[0]} to {ages[-1]}. Data table below."
    h, r = _cols(
        ages,
        years,
        **{k: (money, v) for k, v in parts.items()},
        **{k: (money, v) for k, v in out.items()},
        **{"Expenses and taxes": (money, spend)},
    )
    return Chart(
        _svg(ages, years, [panel], label, bars=True, rm=rm, tips=(h, r)),
        label,
        [(f"f{j % 6}", k) for j, k in enumerate(parts)] + [("k-spend", "Expenses and taxes")],
        h,
        r,
    )


def taxes(ages, years, federal: list[float], state: list[float], avg: list[float], marg: list[float]) -> Chart:
    """Two aligned panels on the year axis: tax paid in dollars above, federal rates in percent below."""
    n = len(ages)
    bands, top, bottom = _bands([federal, state])
    pc = lambda x: f"{x * 100:.1f}%"
    rm = _rm(["Marginal 100.0%"])

    def dollars(f):
        bw = (W - L - f.rm) / n * 0.72
        return "".join(_bars(f, phi, plo, f"f{j}", bw) + _bars(f, nhi, nlo, f"f{j}", bw) for j, (plo, phi, nlo, nhi) in enumerate(bands))

    def rates(f):
        lab = [(f.y(marg[-1]), f"Marginal {pc(marg[-1])}", "ch-marg"), (f.y(avg[-1]), f"Average {pc(avg[-1])}", "ch-avg")]
        return _step(f, avg, "ch-avg") + _step(f, marg, "ch-marg") + _end_labels(f, lab)

    rmax = math.ceil(max(*marg, *avg, 0.05) * 20) / 20  # next 5%
    panels = [
        Panel(min(bottom) * 1.08, max(top) * 1.08 or 1, dollars, 210, "Tax paid"),
        Panel(min(0, *marg, *avg), rmax, rates, 110, "Federal rates", fmt=lambda x: f"{x * 100:.0f}%"),
    ]
    label = f"Federal and state tax paid, with average and marginal federal rates beneath, ages {ages[0]} to {ages[-1]}. Data table below."
    h, r = _cols(
        ages,
        years,
        **{
            "Federal tax": (money, federal),
            "State tax": (money, state),
            "Average federal rate": (pc, avg),
            "Marginal federal rate": (pc, marg),
        },
    )
    return Chart(
        _svg(ages, years, panels, label, bars=True, rm=rm, tips=(h, r)),
        label,
        [("f0", "Federal tax"), ("f1", "State tax"), ("k-marg", "Marginal federal rate"), ("k-avg", "Average federal rate")],
        h,
        r,
    )


def rate(ages, years, plan: list[float], base: list[float] | None = None, name="Portfolio withdrawal rate") -> Chart:
    """A percentage line (so unaffected by the dollars toggle); with `base`, the baseline's line beside it."""
    pc = lambda x: f"{x * 100:.0f}%" if abs(x * 100 - round(x * 100)) < 1e-9 or x == 0 else f"{x * 100:.1f}%"
    pc1 = lambda x: "—" if x is None else f"{x * 100:.1f}%"  # None: no figure that year (no start balance)
    base = base or []
    known = [v for v in plan + base if v is not None]
    panel = Panel(
        min(0, 0, *known),  # two args: `known` may be empty
        max(known + [0.01]) * 1.1,
        lambda f: (_line(f, base, "ch-base") if base else "") + _line(f, plan, "ch-plan"),
        fmt=pc,
    )
    label = f"{name}{', plan against baseline' if base else ''}, ages {ages[0]} to {ages[-1]}. Data table below."
    cols = {"Plan": (pc1, plan), **({"Baseline": (pc1, base)} if base else {})}
    h, r = _cols(ages, years, **cols)
    return Chart(
        _svg(ages, years, [panel], label, tips=(h, r)), label, [("k-plan", "Plan")] + ([("k-base", "Baseline")] if base else []), h, r
    )


def bars(ages, years, series: dict[str, list[float]], what: str, extra=None) -> Chart:
    """One stacked-bar panel of named dollar series (zero-based; negatives would hang below the zero rule), named in the key
    under the chart, with a Total column in the table when there are several. A series that is 0 every year is left out.
    `extra`: more table (and hover) columns, {header: (formatter, values)}, drawn as nothing."""
    series = {k: v for k, v in series.items() if any(v)} or dict(list(series.items())[:1])
    names = list(series)
    n, rm = len(ages), R
    bands, top, bottom = _bands(list(series.values()))

    def draw(f):
        bw = (W - L - f.rm) / n * 0.72
        return "".join(_bars(f, phi, plo, f"f{j}", bw) + _bars(f, nhi, nlo, f"f{j}", bw) for j, (plo, phi, nlo, nhi) in enumerate(bands))

    panel = Panel(min(bottom) * 1.04, max(top) * 1.04 or 1000, draw)  # all zero: a range of $1,000, not $1
    label = f"{what}, ages {ages[0]} to {ages[-1]}. Data table below."
    cols = {k: (money, v) for k, v in series.items()}
    if n and len(names) > 1:
        cols["Total"] = (money, [sum(v[i] for v in series.values()) for i in range(n)])
    h, r = _cols(ages, years, **cols, **(extra or {}))
    return Chart(_svg(ages, years, [panel], label, bars=True, rm=rm, tips=(h, r)), label, [(f"f{j}", k) for j, k in enumerate(names)], h, r)


def balance_area(ages, years, vals: list[float], what: str, marks=()) -> Chart:
    """One series as an area from the zero rule: above in the plan colour, below (overdrawn, behind) in the unfavourable one."""
    last = money(vals[-1])
    lo, hi = min(0, *vals), max(0, *vals)
    panel = Panel(lo * 1.04, hi * 1.04 or 1000, lambda f: _signed(f, vals) + _last(f, vals[-1], last))
    label = f"{what}, ages {ages[0]} to {ages[-1]}. Data table below."
    h, r = _cols(ages, years, **{what: (money, vals)})
    return Chart(_svg(ages, years, [panel], label, marks=marks, rm=_rm([last]), tips=(h, r)), label, [("k-plan", what)], h, r)


def sweep(names: list[str], vals: list[float], fmt, best: int | None, higher: bool, what: str) -> Chart:
    """One measure across the sweep's targets (SPEC 9.5), plan minus baseline: one bar per target in one panel whose
    axis includes 0. A bar is the plan's colour where the plan beats the baseline on this measure and the unfavourable
    colour where it does not; the best target is outlined and labelled. The panel helper gives the grid and zero rule."""
    n = len(vals)

    def draw(f):
        bw = (W - L - f.rm) / n * 0.6
        out = []
        for i, v in enumerate(vals):
            if v:
                first = not out  # roving tabindex: the first bar is the chart's one tab stop
                top, bottom = sorted((f.y(v), f.y(0)))
                cls = ("ch-good" if (v > 0) == higher else "ch-worse") + (" ch-best" if i == best else "")
                tip = escape(f"{names[i]}\n{what}: {fmt(v)}" + ("\nBest target" if i == best else ""))
                out.append(
                    f'<rect x="{f.xb(i) - bw / 2:.1f}" y="{top:.1f}" width="{bw:.1f}" height="{bottom - top:.1f}" class="{cls}" role="img" data-rove data-tip="{tip}" aria-label="{tip.replace(chr(10), ", ")}" tabindex="{0 if first else -1}"/>'
                )
        if best is not None:
            v = vals[best]
            edge = "start" if best == 0 else "end" if best == n - 1 else "middle"
            x = f.xb(best) + (-bw / 2 if edge == "start" else bw / 2 if edge == "end" else 0)
            out.append(
                f'<text x="{x:.1f}" y="{f.y(v) + (-8 if v >= 0 else 18):.1f}" text-anchor="{edge}" class="ch-ml ch-bl">'
                f"Best: {escape(names[best])}, {fmt(v)}</text>"
            )
        return "".join(out)

    def axis(f):
        labels = "".join(
            f'<text x="{f.xb(i):.1f}" y="{f.bot + 19}" text-anchor="middle" class="ch-ax">{escape(nm)}</text>' for i, nm in enumerate(names)
        )
        return labels + f'<text x="{W - f.rm}" y="{f.bot + B - 2}" text-anchor="end" class="ch-ax">Fill target</text>'

    lo, hi = min(0, *vals), max(0, *vals)
    lo, hi = (
        (lo * 1.15, hi) if best is not None and vals[best] < 0 else (lo, max(hi * 1.15, (hi - lo) * 0.12))
    )  # room for the best bar's label
    label = f"{what}, plan minus baseline, by fill target." + (f" Best: {names[best]}, {fmt(vals[best])}." if best is not None else "")
    svg = _svg(range(n), range(n), [Panel(lo, hi, draw, 330 - T - B, f"{what}, plan minus baseline", fmt)], label, axis=axis)
    return Chart(
        svg,
        label,
        [("sw-good", "Better than the baseline"), ("sw-worse", "Worse than the baseline")],
        ["Target", what],
        [[nm, fmt(v)] for nm, v in zip(names, vals)],
    )
