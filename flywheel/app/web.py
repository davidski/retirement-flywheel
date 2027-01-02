"""The local web app (SPEC 11.1): Starlette routes over the scenario store, with one in-memory draft per open scenario.

Edits go to the draft (recalculated, not saved); Save writes it. The draft is what every tab shows, so a tab change
never loses an edit. Everything is bound to 127.0.0.1 by `app.cli`; the middleware below also refuses a foreign Host
(DNS rebinding) and a cross-site POST, because any web page can aim a form at localhost.
"""

import hashlib
import io
import json
import os
import re
import subprocess
import zipfile
from dataclasses import dataclass, replace
from datetime import datetime
from email import policy as email_policy
from email.parser import BytesParser
from importlib import metadata
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlsplit

from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import Request
from starlette.responses import PlainTextResponse, RedirectResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles
from starlette.templating import Jinja2Templates

from flywheel.app import form, notes, rpm, store, views
from flywheel.engine import compare, derive_baseline, project, sweep
from flywheel.engine.serialize import results_doc
from flywheel.engine.tax import DATA_YEARS

HERE = Path(__file__).parent
MAX_BODY = 64_000
MAX_BOOK = 32 << 20  # an RPM workbook is about 3 MB
TABS = (
    ("setup", "Setup"),
    ("conversions", "Roth conversions"),
    ("detail", "Year detail"),
    ("results", "Results"),
    ("cashflow", "Cash flow"),
    ("compare", "Compare"),
)
EXAMPLE = "Example couple"
CSP = (
    "default-src 'self'; style-src 'self'; font-src 'self'; "
    "img-src 'self' data:; script-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
)


@dataclass
class Draft:
    name: str
    values: dict
    saved: dict  # the values as last saved or loaded
    built: form.Built
    good: form.Built | None = None  # the last build that worked: tabs keep showing it while an input is wrong
    readonly: str | None = None  # why the editor cannot show this scenario; results still work (an RPM import, say)
    mtime: int = 0  # the file's st_mtime_ns when loaded: a clean draft whose file changed since is read again

    @property
    def shown(self) -> form.Built | None:
        return self.built if self.built.cmp else self.good

    @property
    def dirty(self) -> bool:
        return self.values != self.saved

    def rebuild(self):
        self.built = form.build(self.values)
        if self.built.cmp:
            self.good = self.built


class App(Starlette):
    folder: Path | None
    templates: Jinja2Templates
    drafts: dict[str, Draft]


def money(x) -> str:
    return "0" if x is None or round(x) == 0 else f"{round(x):,}".replace("-", "−")


def shown(folder: Path) -> str:
    """The folder as pages show it: under the home directory it starts with ~, so pages never carry the user's home path."""
    home = Path.home()
    return "~/" + folder.relative_to(home).as_posix() if folder.is_relative_to(home) else str(folder)


THEMES = ("system", "light", "dark")


def theme_of(request) -> str:
    t = request.cookies.get("flywheel_theme")
    return t if t in THEMES else "system"


def app_version() -> str:
    """FLYWHEEL_VERSION (set by the Docker build), else the release tag or short sha in a checkout, else the installed version."""
    if v := os.environ.get("FLYWHEEL_VERSION"):
        return v

    def git(*args):
        return subprocess.run(["git", *args], cwd=HERE, capture_output=True, text=True, check=True).stdout.strip()

    try:
        try:
            return "v" + git("describe", "--tags", "--exact-match").rpartition("v")[2]  # v0.1.0 or retirement-flywheel-v0.1.0
        except subprocess.CalledProcessError:
            return git("rev-parse", "--short", "HEAD")
    except (OSError, subprocess.CalledProcessError):
        return "v" + metadata.version("retirement-flywheel")


def version_label(v: str) -> str:
    """The footer's text: a release (v0.7.0) as is, a bare commit sha as `dev | sha`."""
    return f"dev | {v}" if re.fullmatch(r"[0-9a-f]{7,40}", v) else v


def pick(request) -> Path:
    return Path(request.app.folder or store.default_dir())


def first_run(request):
    """The example ships on the first visit: an empty folder before the notice is dismissed."""
    d = pick(request)
    if not store.names(d) and request.cookies.get("flywheel_notice") != "1":
        vals = dict(form.EXAMPLE)
        b = form.build(vals)
        store.save(EXAMPLE, b.scenario, b.settings, folder=d)


def page(request, template, status=200, **ctx):
    ctx.setdefault("folder", shown(pick(request)))
    ctx.setdefault("show_notice", request.cookies.get("flywheel_notice") != "1")
    ctx.setdefault("theme", theme_of(request))
    flash = unquote(request.cookies.get("flywheel_error", ""))
    ctx.setdefault("error", flash or None)
    note = unquote(request.cookies.get("flywheel_note", ""))
    ctx.setdefault("note", note or None)
    r = request.app.templates.TemplateResponse(request, template, ctx, status_code=status)
    if flash:
        r.delete_cookie("flywheel_error")  # shown once
    if note:
        r.delete_cookie("flywheel_note")
    return r


def get_draft(request, name: str) -> Draft:
    if not store.NAME.fullmatch(name):
        raise HTTPException(404)
    drafts = request.app.drafts
    if (d := drafts.get(name)) and not d.dirty:
        try:
            if store._path(name, pick(request)).stat().st_mtime_ns != d.mtime:
                del drafts[name]  # changed (or replaced) on disk: unsaved edits would keep it, a clean draft is read again
        except OSError:
            del drafts[name]  # gone: load below says so
    if name not in drafts:
        try:
            mtime = store._path(name, pick(request)).stat().st_mtime_ns
            s, st = store.load(name, folder=pick(request))
        except FileNotFoundError:
            raise HTTPException(404) from None
        except (ValueError, OSError) as e:
            raise HTTPException(422, f"{name} could not be read: {e}") from None
        try:
            v = form.values_of(s, st)
        except ValueError as e:
            try:
                built = form.Built(s, st, cmp=form.compare(s, settings=st))
            except (ValueError, ArithmeticError, KeyError, IndexError) as e2:
                raise HTTPException(422, f"{name} cannot be opened here: {e2}") from None
            v = dict(form.DEFAULTS)  # never shown: the editing tabs show the notice instead
            drafts[name] = Draft(name, v, dict(v), built, built, readonly=str(e), mtime=mtime)
            return drafts[name]
        drafts[name] = d = Draft(name, v, dict(v), form.build(v), mtime=mtime)
        d.good = d.built if d.built.cmp else None
    return drafts[name]


def editable(request, name) -> Draft:
    d = get_draft(request, name)
    if d.readonly:
        raise HTTPException(409, f"{name} is read-only here: {d.readonly}")
    return d


def editor(template):
    """A tab that edits inputs: read-only scenarios get the notice instead."""

    def wrap(handler):
        async def tab(request):
            d = get_draft(request, name_of(request))
            if d.readonly:
                return page(request, "readonly.html", **scenario_ctx(request, d.name, template))
            return await handler(request)

        return tab

    return wrap


def nominal_set(request) -> set[str]:
    return {unquote(x) for x in request.cookies.get("flywheel_nominal", "").split(",") if x}


def scenario_ctx(request, name, tab, **extra):
    d = get_draft(request, name)
    sh = d.shown
    nominal = name in nominal_set(request)
    ctx = dict(
        d=d,
        name=name,
        tab=tab,
        v=d.values,
        rest=form.remainders(d.values),
        sums=views.setup_sums(d.values),
        errors=d.built.errors,
        problem=d.built.problem,
        sh=sh,
        nominal=nominal,
        stale=bool(sh) and sh is not d.built,
        no_results=sh is None,
        conv_errors={k: m for k, m in d.built.errors.items() if form.is_conv_key(k)},
    )
    if sh:
        s, cmp = sh.scenario, sh.cmp
        dol = views.Dollars(nominal, s.inflation)
        pv_rate = (
            f"{(sh.settings.discount_rate * 100).normalize():f}%"  # the output setting (SPEC 9.2), named wherever a figure is present value
        )
        ctx.update(s=s, cmp=cmp, dol=dol, strip=views.strip(cmp, s, nominal, sh.settings), cash=views.cash_flags(cmp), pv_rate=pv_rate)
    ctx.update(extra)
    return ctx


def name_of(request) -> str:
    """The scenario a URL's snake_case slug names; 404 when none does."""
    want = request.path_params["name"]
    for n in store.names(pick(request)):
        if store.slug(n) == want:
            return n
    raise HTTPException(404)


def check_new(request, to, renaming=None):
    if not store.NAME.fullmatch(to):
        raise ValueError(
            "Use 1 to 64 letters, digits, spaces, dots, dashes, or underscores, starting with a letter or digit. Windows device names such as CON, NUL, or COM1 aren't allowed."
        )
    for n in store.names(pick(request)):
        if n != renaming and store.slug(n) == store.slug(to):
            raise ValueError(
                f"A scenario named {n} already exists."
                if n == to
                else f"{to} is too close to the existing name {n}: both would be /s/{store.slug(to)}."
            )


def flash(r, message):  # shown once on the next page; kept out of the URL
    r.set_cookie("flywheel_error", quote(message), max_age=60, samesite="strict")
    return r


def oops(message):
    return flash(RedirectResponse("/", 303), message)


async def raw_body(request, limit=MAX_BODY) -> bytes:
    raw = bytearray()
    async for chunk in request.stream():
        raw += chunk
        if len(raw) > limit:
            raise HTTPException(413)
    return bytes(raw)


async def body(request) -> dict[str, str]:
    raw = await raw_body(request)
    return {k: v[-1] for k, v in parse_qs(raw.decode("utf-8", "replace"), keep_blank_values=True).items()}


def back(name, tab="setup", error=None, note=None, frag="", **q):
    qs = "&".join(f"{k}={quote(str(v))}" for k, v in q.items())
    r = RedirectResponse(f"/s/{store.slug(name)}/{tab}" + (f"?{qs}" if qs else "") + (f"#{frag}" if frag else ""), 303)
    if note:  # a success message, shown once like an error
        r.set_cookie("flywheel_note", quote(note), max_age=60, samesite="strict")
    return flash(r, error) if error else r


# ---- library ------------------------------------------------------------------------------------------


async def library(request):
    """The welcome page. Its intro says what the notice says, so it shows no notice and counts as seeing it."""
    first_run(request)
    d = pick(request)
    rows = []
    for n in store.names(d):
        saved = datetime.fromtimestamp(store._path(n, d).stat().st_mtime)
        meta = f"Saved {saved:%b} {saved.day}, {saved.year}"
        try:
            s, _ = store.load(n, folder=d)
            meta += f" · {s.start_year}–{s.start_year + s.years - 1}"
        except (ValueError, OSError):
            pass  # an unreadable file still lists; opening it shows the problem
        rows.append((n, meta))
    r = page(request, "library.html", rows=rows, names=[n for n, _ in rows], show_notice=False)
    r.set_cookie("flywheel_notice", "1", max_age=365 * 86400, samesite="strict")
    return r


async def new(request):
    f = await body(request)
    name = f.get("name", "").strip()
    src = f.get("from", "")
    try:
        check_new(request, name)
        if src and src != "*example":
            s, st = store.load(src, folder=pick(request))
        else:
            b = form.build(form.EXAMPLE if src == "*example" else form.BLANK)
            s, st = b.scenario, b.settings
        store.save(name, s, st, folder=pick(request))
    except (ValueError, OSError) as e:
        return oops(str(e))
    return back(name)


async def import_(request):
    """An uploaded RPM workbook becomes a new scenario; inputs that were not imported are listed on its Setup tab."""
    ctype = request.headers.get("content-type", "")
    if not ctype.startswith("multipart/form-data"):
        raise HTTPException(422)
    msg = BytesParser(policy=email_policy.default).parsebytes(
        b"Content-Type: " + ctype.encode() + b"\r\n\r\n" + await raw_body(request, MAX_BOOK)
    )
    parts = {p.get_param("name", header="content-disposition"): p for p in msg.iter_parts()} if msg.is_multipart() else {}
    name = (parts["name"].get_content() if "name" in parts else "").strip()
    book = parts["book"].get_payload(decode=True) if "book" in parts else b""
    try:
        check_new(request, name)
        if not book:
            raise ValueError("Choose an RPM workbook to import.")
        s, st, flags = rpm.read(io.BytesIO(book))
        store.save(name, s, st, folder=pick(request))
    except (ValueError, RuntimeError, OSError, zipfile.BadZipFile, KeyError) as e:
        return oops(f"Import failed: {e}")
    heads = {"not imported": "Not imported", "changed": "Changed on import", "check": "Check by hand"}
    lines = [f"\n{heads[c]}:\n" + "\n".join(f"• {f.message} ({f.ref})" for f in g) for c, g in rpm.grouped(flags)]
    return back(name, note="\n".join(["Imported."] + lines))


async def duplicate(request):
    name = name_of(request)
    f = await body(request)
    return await new_from(request, f.get("to", "").strip(), name)


async def new_from(request, to, src):
    try:
        check_new(request, to)
        s, st = store.load(src, folder=pick(request))
        store.save(to, s, st, folder=pick(request))
    except (ValueError, OSError) as e:
        return oops(str(e))
    return back(to)


async def rename(request):
    name, f = name_of(request), await body(request)
    to = f.get("to", "").strip()
    try:
        check_new(request, to, renaming=name)
        d = get_draft(request, name)
        old = store._path(name, pick(request))
        store._path(to, pick(request))
        old.rename(old.with_name(to + ".json"))
        request.app.drafts[to] = request.app.drafts.pop(name)
        d.name = to
    except HTTPException as e:
        return oops(str(e.detail))
    except (ValueError, OSError) as e:
        return oops(str(e))
    return RedirectResponse("/", 303)


async def delete(request):
    name = name_of(request)
    if not store.NAME.fullmatch(name):
        raise HTTPException(404)
    try:
        store._path(name, pick(request)).unlink()
    except FileNotFoundError:
        pass
    except (ValueError, OSError) as e:
        return oops(str(e))
    request.app.drafts.pop(name, None)
    return RedirectResponse("/", 303)


async def theme(request):
    """Appearance: system (follow the OS), light or dark, kept in a cookie; back to the page it came from."""
    f = await body(request)
    back = urlsplit(request.headers.get("referer") or "/")
    r = RedirectResponse((back.path or "/") + (f"?{back.query}" if back.query else ""), 303)
    r.set_cookie("flywheel_theme", f.get("theme") if f.get("theme") in THEMES else "system", max_age=365 * 86400, samesite="strict")
    return r


async def dismiss(request):
    r = RedirectResponse(request.headers.get("referer") or "/", 303)
    r.set_cookie("flywheel_notice", "1", max_age=365 * 86400, samesite="strict")
    return r


# ---- scenario tabs ------------------------------------------------------------------------------------


async def open_(request):
    return back(name_of(request))


@editor("setup")
async def setup(request):
    return page(request, "setup.html", **scenario_ctx(request, name_of(request), "setup"))


def conv_ctx(ctx):
    """What the Roth conversions tab and its grid need."""
    if ctx["v"]["fill"] != "1":  # the Limit select shows None whenever the fill is off, whatever kind was last chosen
        ctx["v"] = {**ctx["v"], "fill_kind": "none"}
    # the Withdraw column stays on while any year has an amount, $0 included: hiding entered money is not allowed
    ctx["any_wd"] = any(v.strip() for k, v in ctx["v"].items() if k.startswith("cwd_"))
    ctx["fill_sums"] = sums = views.fill_sums(ctx["v"])
    shown = [p for p in form.FILL_PRE if sums[p]]
    # SPEC 7.6.2: one target open with its fields; with several, the ones with a message to show (a target just added or removed
    # opens through the page address, in app.js)
    ctx["fill_open"] = {p: len(shown) < 2 or any(k.startswith(f"{p}_") for k in ctx.get("conv_errors", {})) for p in form.FILL_PRE}
    # the settings collapse beside narrow tables (SPEC 7.6.2): a message in one of their fields opens them; the grid's cells show theirs in place
    ctx["settings_open"] = any(not form.CONV_YEAR.fullmatch(k) for k in ctx.get("conv_errors", {}))
    if ctx["sh"]:
        ctx["conv_names"] = form.conv_accounts(ctx["v"])
        ctx["conv_sum"] = views.conv_sum(ctx["v"], ctx["conv_names"], sums)
        ctx["conv"] = views.conversion_rows(ctx["s"], ctx["cmp"].plan.rows, ctx["conv_names"])
        ctx["mode"] = ctx["v"]["conv_mode"]
        ctx["note_lines"], ctx["notes"] = views.conversion_notes(ctx["s"], ctx["cmp"].plan.warnings)
        ctx["sweep_now"] = sweep_now(ctx["v"], ctx["s"])  # the whole-plan test's ages when left blank
    return ctx


@editor("conversions")
async def conversions(request):
    return page(request, "conversions.html", **conv_ctx(scenario_ctx(request, name_of(request), "conversions")))


def sweep_ages(f):
    """The age range typed in the whole-plan test: (from, to), each None while blank. ValueError names a bad one."""
    out = []
    for k, label in (("from", "From age"), ("to", "To age")):
        text = f.get(k, "").strip()
        if text and not (text.isdigit() and int(text) <= 120):
            raise ValueError(f"{label}: enter a whole number from 0 to 120, or leave it blank.")
        out.append(int(text) if text else None)
    if None not in out and out[1] < out[0]:
        raise ValueError("To age is before From age.")
    return tuple(out)


def first_age(v, s) -> int:
    """The converting owner's age in the plan's first year: a new limit 1 over the whole plan starts there (SPEC 9.5.1). 0 when the source
    account is not in the plan; building the plan then says so."""
    a = next((a for a in s.accounts if a.name == form.conv_accounts(v)[0]), None)
    return s.start_year - s.people[a.owner].birth_year if a else 0


def last_age(v, s) -> int:
    """The converting owner's age in the plan's final year: where a blank To age ends (SPEC 9.5.1)."""
    return first_age(v, s) + s.years - 1


def sweep_now(v, s) -> tuple[int, int | None]:
    """The ages the whole-plan test runs over when left blank (SPEC 9.5): the plan's conversions', else the whole plan."""
    if not s.conversions:
        return first_age(v, s), None
    lo, hi = sweep.default_ages(s)  # a target's blank From age is 0: show the converting person's first age instead (the run is the same)
    if lo == 0:
        lo = first_age(v, s) if hi is None else min(first_age(v, s), hi)
    return lo, hi


def sweep_plan(v, s):
    """The plan for the whole-plan test, which needs a Conversions block even with conversions off: the plan built with a fill on, so the accounts
    are the ones selected on the tab, then with no target. Only that selection is validated: the fill is a placeholder (the test replaces fills),
    and targets kept behind a None are not read. ValueError names a selection the plan cannot use (nothing is substituted)."""
    if s.conversions:
        return s
    holder = dict(fill="1", fill_kind="bracket", fill_bracket="22", fill_from="0", fill_to="", fill2_kind="none", fill3_kind="none")
    b = form.build({**v, **holder})
    if not b.cmp:
        raise ValueError(next(iter(b.errors.values()), b.problem or "The engine rejected this combination of inputs."))
    return replace(b.scenario, conversions=replace(b.scenario.conversions, fills=()))


def fingerprint(d: Draft) -> str:
    """Names the draft as it stands: a comparison applies only to the plan it was measured on (SPEC 9.5.1)."""
    return hashlib.sha256(json.dumps(d.values, sort_keys=True).encode()).hexdigest()[:16]


STALE = "Your plan changed since this comparison. Compare again."
STALE_TEST = "Your plan changed since this test. Test targets again."


async def sweep_redirect(request):
    """The Test targets tab is gone (SPEC 9.5): its address leads to the Roth conversions tab."""
    return back(name_of(request), "conversions")


async def sweep_run(request):
    """Run the whole-plan sweep (SPEC 9.5) with the form's ages and targets (blank: the defaults) and return its result; nothing is kept. Only
    for a draft that builds: the result carries the draft's fingerprint, and Add is refused for any other draft."""
    name = name_of(request)
    d = editable(request, name)
    ctx = scenario_ctx(request, name, "conversions")
    ctx.update(result=None, sweep_error=None, sweep_link=None, f=await body(request), can_add=no_conversions(d.values))
    if not d.built.cmp:  # the tabs keep showing the last good plan, but a test of it would not be of this draft
        ctx.update(sweep_error="Fix the highlighted input before testing", can_add=False)
        ctx["sweep_link"] = error_link(name, d.built.errors) if d.built.errors else None
        return request.app.templates.TemplateResponse(request, "_sweep_result.html", ctx)
    draft, settings, f = d.built.scenario, d.built.settings, ctx["f"]
    try:
        s = sweep_plan(d.values, draft)
        now = sweep.default_ages(s)
        lo, hi = sweep_ages(f)
        ages = (now[0] if lo is None else lo, now[1] if hi is None and lo is None else hi)
        sw = sweep.sweep(s, settings, sweep.targets_for(s, f.get("irmaa") == "1", f.get("aca") == "1"), ages)
        proj = project(draft)
        # the test's plan has an account the draft lacks (a Conversion Roth with conversions off): no row of it is the draft
        own_base = None
        if {a.name for a in s.accounts} != {a.name for a in draft.accounts}:
            base = derive_baseline(draft)
            own_base = sweep.outcome(base, project(base), settings)
        ctx["result"] = views.sweep_view(s, sw, (sweep.outcome(draft, proj, settings), sweep.fill_warnings(proj)), own_base)
        ctx["fp"] = fingerprint(d)
    except (ValueError, ArithmeticError, KeyError, IndexError) as e:
        ctx["sweep_error"] = str(e) or "The engine rejected this sweep."
    return request.app.templates.TemplateResponse(request, "_sweep_result.html", ctx)


def no_conversions(v) -> bool:
    """Step 1 None and no targets: the only draft a whole-plan test row can be added to (SPEC 9.5.1)."""
    return v["conv_mode"] == "none" and v["fill"] != "1"


async def sweep_use(request):
    """Add a tested target of the whole-plan test as target 1 over the ages it ran (SPEC 9.5.1), only to a draft with no conversions: step 1
    None and no targets. The draft is then the plan that was measured."""
    name, f = name_of(request), await body(request)
    d = editable(request, name)
    key = f.get("target", "")
    if f.get("fp") != fingerprint(d):
        return back(name, "conversions", error=STALE_TEST)
    if not d.built.cmp:
        return back(name, "conversions", error="Fix the highlighted inputs before adding a target.")
    if not no_conversions(d.values):
        return back(
            name, "conversions", error="Your plan now has conversions set. To use a target, add a target or compare other targets for one."
        )
    target = views.target_of(key)
    if not target:
        raise HTTPException(404)
    try:
        lo, hi = sweep_ages(f)
    except ValueError as e:
        return back(name, "conversions", error=str(e))
    kind, level = target
    d.values.update(fill="1", fill_from=str(lo or 0), fill_to="" if hi is None else str(hi), fill2_kind="none", fill3_kind="none")
    d.values.update(fill_target_values("fill", kind, level))
    d.rebuild()
    return back(name, "conversions")


def fill_target_values(pre, kind, level):
    """The editor's keys that make slot `pre` the limit of `kind` at `level`."""
    return {f"{pre}_kind": kind, f"{pre}_{kind}": form.txt(level if kind in ("irmaa", "agi") else level * 100)}


def error_link(name, errors):
    """(address, text) of the first field with a problem, for a message that points to it."""
    key = next(iter(errors))
    tab = "conversions" if form.is_conv_key(key) else "setup"
    return f"/s/{store.slug(name)}/{tab}#f-{key}", errors[key]


def changed_values(v, s, n, target):
    """A copy of the draft's values with limit `n` changed as the comparison's row does (SPEC 9.5.1): set to `target` (kind, level), or removed when
    target is None. With no limit (n = 0) the target becomes limit 1 over the whole plan, and limits kept behind a None are cleared, so the plan is
    the one measured. The comparison builds these and Use, Add and Remove apply them: one function, so what is measured is what is applied."""
    v = dict(v)
    if target is None:
        form.remove_limit(v, n)
    elif n:
        v.update(fill_target_values(form.FILL_PRE[n - 1], *target))
    else:
        v.update(fill="1", fill_from=str(first_age(v, s)), fill_to="", fill2_kind="none", fill3_kind="none")
        v.update(fill_target_values("fill", *target))
    return v


def limit_count(s) -> int:
    return len(s.conversions.fills) if s.conversions else 0


async def compare_run(request):
    """Compare targets for one limit (SPEC 9.5.1) on the draft with the form's pending edits applied; returns the table, which carries the draft's
    fingerprint. `limit` is the slot (1 to 3), or 0 when the plan has no limit. Every row is the draft built as its button would leave it."""
    name = name_of(request)
    d, f = editable(request, name), await body(request)
    n = request.query_params.get("limit", "")
    if n not in ("0", "1", "2", "3"):
        raise HTTPException(422)
    n = int(n)
    apply(d, f)
    d.rebuild()
    ctx = scenario_ctx(request, name, "conversions", limit=n, err=None, err_text=None, cmp_view=None)
    if not d.built.cmp:
        ctx["err"] = error_link(name, d.built.errors) if d.built.errors else None
        ctx["err_text"] = d.built.problem
        return request.app.templates.TemplateResponse(request, "_compare.html", ctx)
    s = d.built.scenario
    if (n == 0) != (limit_count(s) == 0) or n > limit_count(s):
        raise HTTPException(422)
    candidates, bad = [], None
    for t in (*sweep.limit_targets(s, n), *([None] if n else [])):
        b = form.build(changed_values(d.values, s, n, t))
        if not b.cmp:
            bad = b
            break
        candidates.append((sweep.NO_FILL if t is None else t, b.scenario))
    if bad:  # e.g. an account selection the plan cannot use: said, never replaced by other accounts
        ctx["err"] = error_link(name, bad.errors) if bad.errors else None
        ctx["err_text"] = bad.problem
    else:
        try:
            old = s.conversions.fills[n - 1] if n else None
            ages = (old.start_age, old.end_age) if old else (first_age(d.values, s), None)
            lc = sweep.compare_limit(s, tuple(candidates), n, ages, d.built.settings)
            ctx.update(cmp_view=views.limit_compare_view(lc, s, last_age(d.values, s)), fp=fingerprint(d))
        except (ValueError, ArithmeticError, KeyError, IndexError) as e:
            ctx["err_text"] = str(e) or "The engine rejected this comparison."
    return request.app.templates.TemplateResponse(request, "_compare.html", ctx)


async def compare_apply(request):
    """Use a target for limit N, add it as limit 1, or remove limit N (SPEC 9.5.1), refused when the draft is not the one compared."""
    name, f = name_of(request), await body(request)
    d = editable(request, name)
    n, remove = f.get("limit", ""), "target" not in f  # a row's button sends its target (use or add) or remove=1
    if f.get("fp") != fingerprint(d):
        return back(name, "conversions", error=STALE)
    if not d.built.cmp or n not in ("0", "1", "2", "3") or (remove and f.get("remove") != "1"):
        raise HTTPException(422)
    n, s = int(n), d.built.scenario
    if (n == 0) != (limit_count(s) == 0) or n > limit_count(s) or (remove and not n):
        raise HTTPException(422)
    target = None if remove else views.target_of(f.get("target", ""))
    if not remove and (not target or target[0] in (None, "agi")):
        raise HTTPException(404)
    d.values = changed_values(d.values, s, n, target)
    d.rebuild()
    return back(name, "conversions")


async def detail(request):
    ctx = scenario_ctx(request, name_of(request), "detail")
    if ctx["sh"]:
        s, cmp, dol = ctx["s"], ctx["cmp"], ctx["dol"]
        plan = views.figs(s, cmp.plan.rows, dol)
        try:
            i = int(request.query_params.get("y", "")) - s.start_year
        except ValueError:
            i = 0
        i = min(max(i, 0), len(plan) - 1)
        year_notes = notes.notes(s, cmp.plan.warnings)[1].get(plan[i]["year"], [])
        ctx.update(
            det=views.detail(s, cmp.plan.rows, plan, i, dol), years=[(f["year"], f["ages"]) for f in plan], i=i, year_notes=year_notes
        )
    return page(request, "detail.html", **ctx)


async def cashflow(request):
    """The portfolio's cash-flow diagram for the whole plan or one year (?year=2031); an unknown year is the whole plan."""
    ctx = scenario_ctx(request, name_of(request), "cashflow")
    if ctx["sh"]:
        rows = ctx["cmp"].plan.rows
        want = request.query_params.get("year", "")
        year = next((r.year for r in rows if str(r.year) == want), None)  # by string: int() takes digits like "²" and "٣"
        years = [(r.year, r.age) for r in rows]
        i = next((k for k, (y, _) in enumerate(years) if y == year), None)  # the selected year's place, for previous and next
        ctx.update(cf=views.cashflow(ctx["s"], rows, ctx["dol"], year), year=year, years=years, i=i)
    return page(request, "cashflow.html", **ctx)


async def results(request):
    ctx = scenario_ctx(request, name_of(request), "results")
    if ctx["sh"]:
        s, cmp, dol = ctx["s"], ctx["cmp"], ctx["dol"]
        plan, base = views.figs(s, cmp.plan.rows, dol), views.figs(s, cmp.baseline.rows, dol)
        which = request.query_params.get("chart", "balance")
        which = which if which in views.CHARTS else "balance"
        baseline = request.query_params.get("show") == "baseline" and which not in views.BOTH
        sets = views.column_sets(s, plan)
        cols = request.query_params.get("cols", "overview")
        cols = cols if cols in sets else "overview"
        ctx.update(
            chart_key=which,
            baseline=baseline,
            both=views.BOTH,
            chart=views.chart(
                which,
                s,
                cmp.plan.rows,
                cmp.baseline.rows,
                plan,
                base,
                dol.label.lower(),
                baseline,
                (views.value_series(cmp, s, dol), cmp.break_even),
            ),
            chart_groups=views.CHART_GROUPS,
            cols=cols,
            sets=sets,
            table=views.year_table(s, plan, base, cols),
            **dict(zip(("note_lines", "notes"), notes.notes(s, cmp.plan.warnings))),
            lede=views.lede(cmp, s, ctx["nominal"], ctx["sh"].settings),
        )
    return page(request, "results.html", **ctx)


async def compare_tab(request):
    name = name_of(request)
    ctx = scenario_ctx(request, name, "compare")
    want = request.query_params.get("other", "")  # a slug, like the path
    other = next((n for n in store.names(pick(request)) if want and store.slug(n) == want), "")
    ctx.update(others=[n for n in store.names(pick(request)) if n != name], other=other, other_error=None)
    if ctx["sh"]:
        s, cmp = ctx["s"], ctx["cmp"]
        label = "Baseline"
        if other:
            try:
                o_s, _ = store.load(other, folder=pick(request))
                cmp = compare(s, o_s, ctx["sh"].settings)
                label = other
            except FileNotFoundError:
                ctx["other_error"] = "That scenario no longer exists."
            except (ValueError, OSError) as e:
                ctx["other_error"] = f"Cannot compare with {other}: {e}"
        if not ctx["other_error"]:
            dol = ctx["dol"]
            a, b = views.figs(s, cmp.plan.rows, dol), views.figs(s, cmp.baseline.rows, dol)
            ctx.update(
                cmp=cmp,
                summary=views.summary_rows(cmp, s, o_s if other else None),
                label=label,
                years=[
                    dict(
                        year=p["year"],
                        age=p["age"],
                        plan=p["end"],
                        base=q["end"],
                        diff=p["end"] - q["end"],
                        tax=p["taxes"] - q["taxes"],
                        income=p["ss"] + p["other_income"] - q["ss"] - q["other_income"],
                    )
                    for p, q in zip(a, b)
                ],
            )
    return page(request, "compare.html", **ctx)


def apply(d, f):
    kind = d.values["fill_kind"]
    for k, v in f.items():
        if form.accepts(k):
            # a blank per-year cell is "not set": its key is absent, as in a stored scenario
            if form.CONV_YEAR.fullmatch(k) and not v.strip():
                d.values.pop(k, None)
            else:
                d.values[k] = form.clean(k, v)
    if "fill_kind" in f:  # the Limit select is the fill's on/off switch; "none" is never stored, the last kind stays
        off = d.values["fill_kind"] == "none"
        if "fill" not in f:  # a page opened before the select existed posts its own fill: that wins
            d.values["fill"] = "0" if off else "1"
        if off:
            d.values["fill_kind"] = kind


async def edit(request):
    name = name_of(request)
    d, f = editable(request, name), await body(request)
    apply(d, f)
    d.rebuild()
    tab = f.get("_tab", "setup")
    ctx = scenario_ctx(request, name, tab)
    if tab == "conversions":
        conv_ctx(ctx)
    keys = [
        k
        for k in form.DEFAULTS | d.values
        if k != "ss_case"
        and not k.endswith(
            ("state_name", "1_lo", "_pia_y", "_current_y")
        )  # no error slot on the page: fixed names, row-1 bounds of 0, hidden exact yearly SS amounts
        and not form.CONV_YEAR.fullmatch(k)
        and form.is_conv_key(k) == (tab == "conversions")
    ]
    r = request.app.templates.TemplateResponse(request, "_edit.html", {**ctx, "keys": keys})
    r.headers["X-Draft"] = fingerprint(d)  # a comparison on show whose draft differs goes stale (SPEC 9.5.1)
    return r


async def addrow(request):
    """The current setup fields (as an edit applies them), then one more blank row in a numbered table (steps, temporary
    expenses, bracket tables) or another conversion limit (add=fill). The page goes to the new row; a draft that was clean and is unchanged by the fields stays clean."""
    name = name_of(request)
    d, f = editable(request, name), await body(request)
    if (pre := request.query_params.get("add")) not in (*form.ROWS, "fill"):
        raise HTTPException(422)
    before, was_clean = dict(d.values), not d.dirty
    apply(d, f)
    same = d.values == before
    if pre == "fill":  # SPEC 7.6.2: another conversion limit; a real change to the plan, so the draft turns unsaved
        key = form.add_limit(d.values)
        d.rebuild()
        return Response(headers={"HX-Redirect": f"/s/{store.slug(name)}/conversions#f-{key}", "HX-Refresh": "true"} if key else {})
    key = form.add_row(d.values, pre)
    if was_clean and same:
        d.saved = dict(d.values)
    d.rebuild()
    return Response(headers={"HX-Redirect": f"/s/{store.slug(name)}/setup#f-{key}"} if key else {})


async def removerow(request):
    """The current setup fields, then row `row` of a numbered table (or conversion limit `row`, pre "fill") deleted, as addrow does. A draft that was clean stays
    clean when the deletion leaves the scenario as it was (a blank row)."""
    name = name_of(request)
    d, f = editable(request, name), await body(request)
    pre, row = request.query_params.get("remove"), request.query_params.get("row", "")
    if pre not in (*form.ROWS, "fill") or not row.isdigit():
        raise HTTPException(422)
    old, was_clean = d.built, not d.dirty
    apply(d, f)
    if not (form.remove_limit(d.values, int(row)) if pre == "fill" else form.remove_row(d.values, pre, int(row))):
        raise HTTPException(422)
    d.rebuild()
    if was_clean and old.scenario and (d.built.scenario, d.built.settings) == (old.scenario, old.settings):
        d.saved = dict(d.values)
    if pre == "fill":  # SPEC 7.6.2: the tab reloads at the limit before the one removed (the first, for the first)
        focus = ("fill", "fill", "fill2")[int(row) - 1]
        return Response(headers={"HX-Redirect": f"/s/{store.slug(name)}/conversions#f-{focus}_kind", "HX-Refresh": "true"})
    key = f"{pre}{min(int(row), form.rows(d.values, pre))}_{form.ROWS[pre][0][-1]}"
    # the anchor is already on the stale page, so the redirect alone would not reload it
    return Response(headers={"HX-Redirect": f"/s/{store.slug(name)}/setup#f-{key}", "HX-Refresh": "true"})


async def save(request):
    name = name_of(request)
    d = editable(request, name)
    if not d.dirty:  # nothing to save: leave the page as it is, so results shown in place (a comparison or test) stay
        return Response(status_code=204)
    if not d.built.cmp:
        return back(name, "setup", error="Fix the highlighted inputs before saving.")
    path = store._path(name, pick(request))
    try:  # ponytail: stat-then-replace leaves a millisecond race; fine for one local user
        changed = path.stat().st_mtime_ns != d.mtime
    except FileNotFoundError:
        changed = True
    if changed:
        return back(
            name,
            "setup",
            error=f"{path.name} changed on disk since you opened it. Use Save as to keep your edits, or Discard to load the file.",
        )
    try:
        path = store.save(name, d.built.scenario, d.built.settings, folder=pick(request))
    except (ValueError, OSError) as e:
        return back(name, "setup", error=f"Could not save: {e}")
    d.saved, d.mtime = dict(d.values), path.stat().st_mtime_ns
    return RedirectResponse(safe_next(request, (await body(request)).get("next")) or f"/s/{store.slug(name)}/setup", 303)


async def save_as(request):
    """Save the draft under a new name; the original goes back to its last save and the new scenario opens."""
    name = name_of(request)
    d = editable(request, name)
    if not d.built.cmp:
        return back(name, "setup", error="Fix the highlighted inputs before saving.")
    to = (await body(request)).get("to", "").strip()
    try:
        check_new(request, to)
        store.save(to, d.built.scenario, d.built.settings, folder=pick(request))
    except (ValueError, OSError) as e:
        return back(name, "setup", error=f"Could not save: {e}")
    request.app.drafts.pop(name, None)
    return back(to)


async def discard(request):
    """Drop the unsaved edits: the next request reloads the scenario from its file."""
    name = name_of(request)
    editable(request, name)
    request.app.drafts.pop(name, None)
    return RedirectResponse(safe_next(request, (await body(request)).get("next")) or f"/s/{store.slug(name)}/setup", 303)


def safe_next(request, nxt):
    """A same-site path under /s/ only."""
    return nxt if nxt and re.fullmatch(r"/s/[^/?#]+/[a-z]+(\?[\w=&%.-]*)?", nxt) else None


async def dollars(request):
    name, f = name_of(request), await body(request)
    get_draft(request, name)
    cur = nominal_set(request)
    cur = cur | {name} if f.get("mode") == "nominal" else cur - {name}
    r = RedirectResponse(safe_next(request, f.get("next")) or f"/s/{store.slug(name)}/results", 303)
    r.set_cookie("flywheel_nominal", ",".join(quote(n, safe="") for n in sorted(cur)), max_age=365 * 86400, samesite="strict")
    return r


async def conv_mode(request):
    name, f = name_of(request), await body(request)
    d = editable(request, name)
    mode = f.get("mode")
    if mode in ("entered", "schedule", "none"):
        if mode == "entered" and d.values["conv_mode"] == "schedule" and d.shown:  # keep the calculated amounts as the start
            for y in [k for k in d.values if form.CONV_YEAR.fullmatch(k) and k.startswith("conv_")]:  # the withdrawals stay
                del d.values[y]
            # the schedule alone: a fill's amounts would otherwise be saved as floors
            alone = form.build({**d.values, "fill": "0"}).cmp if d.values["fill"] == "1" else d.shown.cmp
            d.values.update({f"conv_{r.year}": form.txt(r.conversion) for r in (alone.plan.rows if alone else ()) if r.conversion})
        d.values["conv_mode"] = mode
        d.rebuild()
    return back(
        name, "conversions", frag="conv-set"
    )  # the click was inside the settings: they stay open on a narrow window (app.js opens the address's details)


async def csv_(request):
    ctx = scenario_ctx(request, name_of(request), "results")
    if not ctx["sh"]:
        raise HTTPException(409, "Fix the inputs first.")
    s, cmp, dol = ctx["s"], ctx["cmp"], ctx["dol"]
    text = views.csv_text(s, views.figs(s, cmp.plan.rows, dol), views.figs(s, cmp.baseline.rows, dol), dol)
    fname = re.sub(r"[^A-Za-z0-9._-]", "_", name_of(request))
    return Response(text, media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{fname}.csv"'})


async def json_(request):
    ctx = scenario_ctx(request, name_of(request), "results")
    if not ctx["sh"]:
        raise HTTPException(409, "Fix the inputs first.")
    sh = ctx["sh"]
    body = results_doc(sh.cmp, sh.scenario, sh.settings, request.app.templates.env.globals["VERSION"])
    fname = re.sub(r"[^A-Za-z0-9._-]", "_", name_of(request))
    return Response(
        json.dumps(body, indent=2) + "\n",
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{fname}-results.json"'},
    )


async def headers_and_origin(request: Request, call_next):
    if request.method == "POST":
        origin = request.headers.get("origin")
        if origin and origin != "null" and urlsplit(origin).netloc != request.headers.get("host"):
            return PlainTextResponse("Cross-site request refused.", 403)
        if origin == "null":
            return PlainTextResponse("Cross-site request refused.", 403)
    resp = await call_next(request)
    resp.headers["Content-Security-Policy"] = CSP
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "same-origin"
    return resp


async def http_error(request, exc):
    msg = exc.detail if exc.status_code in (409, 413, 422) else "Not found" if exc.status_code == 404 else "Request refused"
    return page(request, "error.html", status=exc.status_code, message=msg, code=exc.status_code)


async def server_error(request, exc):  # Starlette still logs the traceback; the user gets the app's page, not bare text
    return page(request, "error.html", status=500, message="Something went wrong. The details are in the server log.", code=500)


def create_app(folder=None) -> App:
    templates = Jinja2Templates(directory=HERE / "templates")
    templates.env.filters.update(
        money=money,
        pct=lambda x: f"{x * 100:.0f}%",
        slug=store.slug,
        ages=lambda a: views.age_span(str(a[0]), "" if a[1] is None else str(a[1])),
    )
    templates.env.globals.update(
        VERSION=app_version(),
        VERSION_LABEL=version_label(app_version()),
        TABS=TABS,
        CSS_V=int((HERE / "static" / "app.css").stat().st_mtime),
        JS_V=int((HERE / "static" / "app.js").stat().st_mtime),
        MAX_YEAR=2100,
        DATA_YEARS=DATA_YEARS,
        MIX_ROWS=form.MIX_ROWS,
        WD_ROWS=form.WD_ROWS,
        BASE_ADJ_SLUGS=form.BASE_ADJ_SLUGS,
        QCD_SLOTS=form.QCD_SLOTS,
        QCD_OPTIONS=tuple((slug, label) for slug, _, label in form.QCD_SOURCES),
        EVENT_SLOTS=form.EVENT_SLOTS,
        ROWS=form.rows,
        REMOVABLE=form.removable,
        MAX_ROWS=form.MAX_ROWS,
        STREAM_LABELS=form.STREAM_LABELS,
        ACCOUNT_SLOTS=form.ACCOUNT_SLOTS,
        WO_KEYS=form.WO_KEYS,
        LAW_KEYS=("law_year", *form.LAW_FIGURES),
        WO_OPTIONS=(("", "None"), *((n, n) for n in form.WO_NAMES)),
    )
    routes = [
        Route("/", library),
        Route("/new", new, methods=["POST"]),
        Route("/import", import_, methods=["POST"]),
        Route("/dismiss", dismiss, methods=["POST"]),
        Route("/theme", theme, methods=["POST"]),
        Route("/s/{name}", open_),
        Route("/s/{name}/duplicate", duplicate, methods=["POST"]),
        Route("/s/{name}/rename", rename, methods=["POST"]),
        Route("/s/{name}/delete", delete, methods=["POST"]),
        Route("/s/{name}/edit", edit, methods=["POST"]),
        Route("/s/{name}/addrow", addrow, methods=["POST"]),
        Route("/s/{name}/removerow", removerow, methods=["POST"]),
        Route("/s/{name}/save", save, methods=["POST"]),
        Route("/s/{name}/save_as", save_as, methods=["POST"]),
        Route("/s/{name}/discard", discard, methods=["POST"]),
        Route("/s/{name}/dollars", dollars, methods=["POST"]),
        Route("/s/{name}/conversions/mode", conv_mode, methods=["POST"]),
        Route("/s/{name}/year_table.csv", csv_),
        Route("/s/{name}/results.json", json_),
        Route("/s/{name}/setup", setup),
        Route("/s/{name}/conversions", conversions),
        Route("/s/{name}/sweep", sweep_redirect),
        Route("/s/{name}/sweep", sweep_run, methods=["POST"]),
        Route("/s/{name}/sweep/use", sweep_use, methods=["POST"]),
        Route("/s/{name}/conversions/compare", compare_run, methods=["POST"]),
        Route("/s/{name}/conversions/apply", compare_apply, methods=["POST"]),
        Route("/s/{name}/detail", detail),
        Route("/s/{name}/results", results),
        Route("/s/{name}/cashflow", cashflow),
        Route("/s/{name}/compare", compare_tab),
        Mount("/static", StaticFiles(directory=HERE / "static"), name="static"),
    ]
    app = App(
        routes=routes,
        exception_handlers={HTTPException: http_error, Exception: server_error},
        middleware=[
            Middleware(
                TrustedHostMiddleware,
                allowed_hosts=["127.0.0.1", "localhost", *filter(None, os.environ.get("FLYWHEEL_ALLOWED_HOSTS", "").split(","))],
            ),
            Middleware(BaseHTTPMiddleware, dispatch=headers_and_origin),
        ],
    )
    app.folder, app.drafts, app.templates = folder, {}, templates
    return app
