// Dollar inputs read 900,000 once left; the commas go before anything is sent (htmx, which also trims what the server would).
const group = (t) => {
  const s = t.replace(/[,$\s]/g, "");
  return /^-?\d+(\.\d*)?$/.test(s) ? s.replace(/^(-?)(\d+)/, (_, sign, n) => sign + n.replace(/\B(?=(\d{3})+$)/g, ",")) : t;
};
const groupAll = () => document.querySelectorAll("input[data-money]").forEach((i) => { if (i !== document.activeElement) i.value = group(i.value); });
groupAll();
document.addEventListener("htmx:afterSettle", groupAll); // a swapped grid (Roth conversions) is formatted too, but not the cell being typed in
document.addEventListener("focusout", (e) => {
  if (e.target.matches?.("input[data-money]")) e.target.value = group(e.target.value);
});
document.addEventListener("htmx:configRequest", (e) => {
  const p = e.detail.parameters;
  for (const k of Object.keys(p)) if (typeof p[k] === "string" && /^-?\d{1,3}(,\d{3})+(\.\d*)?$/.test(p[k])) p[k] = p[k].replace(/,/g, "");
});

// Setup: a section index link opens a collapsed section; a section with a message to show opens itself.
document.addEventListener("click", (e) => {
  const d = e.target.closest?.(".sindex a") && document.querySelector(e.target.closest("a").getAttribute("href"));
  if (d?.matches("details")) d.open = true;
});
const openBad = () => document.querySelectorAll("details.sect:not([open]), details.convset:not([open])").forEach((d) => { if (d.querySelector(".err:not(:empty)")) d.open = true; });
openBad();

// A table cell's message goes in a full-width row under its row, so it never squeezes the columns. The message keeps its id,
// so htmx updates still reach it. Every field's red border (aria-invalid) follows its message, which htmx updates alone.
const rowErrors = () => {
  document.querySelectorAll("tr:not(.errrow):has(> td .err)").forEach((tr) => {
    const row = document.createElement("tr"), td = row.insertCell();
    row.className = "errrow";
    td.colSpan = [...tr.cells].reduce((n, c) => n + c.colSpan, 0);
    td.append(...tr.querySelectorAll(":scope > td .err"));
    tr.after(row);
  });
  document.querySelectorAll(".err[id]").forEach((e) => {
    const f = document.querySelector(`[aria-describedby~="${e.id}"]`);
    if (!f) return;
    if (e.textContent.trim()) f.setAttribute("aria-invalid", "true"); else f.removeAttribute("aria-invalid");
  });
};
rowErrors();
document.addEventListener("htmx:afterSettle", rowErrors);
document.addEventListener("htmx:afterSettle", openBad);

// Library pop-ups (Duplicate, Rename, Delete) close on Escape or a click outside them; Escape returns focus to the button.
document.addEventListener("keydown", (e) => {
  const d = e.key === "Escape" && document.querySelector("details.pop[open]");
  if (d) { d.querySelectorAll("details[open]").forEach((x) => { x.open = false; }); d.open = false; d.querySelector("summary").focus(); }
});
document.addEventListener("click", (e) => {
  document.querySelectorAll("details.pop[open]").forEach((d) => { if (!d.contains(e.target)) d.open = false; });
});

// Add row sends the page to the new row's field (#f-...): reload when the field is not there yet, then open the sections around it.
addEventListener("hashchange", () => { if (location.hash.startsWith("#f-") && !document.getElementById(location.hash.slice(1))) location.reload(); });
const openHash = (id = location.hash.slice(1)) => { for (let d = document.getElementById(id)?.closest("details"); d; d = d.parentElement.closest("details")) d.open = true; };
openHash(); addEventListener("hashchange", () => openHash());  /* a link to a collapsed section opens it */
// and so does a click on a link to the address the page is already at (no hashchange then), before the browser scrolls to it
document.addEventListener("click", (e) => { const a = e.target.closest?.("a[href^='#']"); if (a && a.getAttribute("href").length > 1) openHash(a.getAttribute("href").slice(1)); });

// Setup: owner choices say "Person 2 (out)" with one person; the label follows the People choice without a reload.
document.addEventListener("change", (e) => {
  if (e.target.id !== "f-people") return;
  document.querySelectorAll('table.accts option[value="2"], #s-income option[value="2"]').forEach((o) => { o.text = e.target.value === "2" ? "Person 2" : "Person 2 (out)"; });
});

// Setup: the prior-year MAGI boxes matter only when someone is 65 or older in the first two plan years (IRMAA looks back two
// years). Hidden otherwise, never disabled, so a typed value is still saved; a box with an error always shows.
const magiLookback = () => {
  const box = document.getElementById("magi-lookback");
  if (!box) return;
  const n = (id) => parseInt(document.getElementById(id)?.value, 10), start = n("f-start_year");
  const births = [n("f-p1_birth"), document.getElementById("f-people")?.value === "2" ? n("f-p2_birth") : NaN];
  const needed = !start || births.some((b) => b + 65 <= start + 1) || !!box.querySelector(".err:not(:empty)");
  box.hidden = !needed;
  for (const [k, back, word] of [["magi_2", 2, "two years before"], ["magi_1", 1, "year before"]]) {  /* the years the boxes are for */
    const l = box.querySelector(`label[for="f-${k}"]`);
    if (l) l.firstChild.textContent = `Medicare MAGI, ${start ? start - back : word}`;
  }
};
magiLookback();
document.addEventListener("input", magiLookback);
document.addEventListener("change", magiLookback);
document.addEventListener("htmx:afterSettle", magiLookback);

// Setup: the Social Security copy buttons copy every per-set input (ssp* to ssa* or back) and fire input and change, so the
// form's debounced htmx post and the other listeners run. Nothing is saved until the user saves.
document.addEventListener("click", (e) => {
  const b = e.target.closest?.("[data-ss-copy]");
  if (!b) return;
  const [from, to] = b.dataset.ssCopy.split(":");
  document.querySelectorAll(`table.ss [name^="ss${from}"]`).forEach((src) => {
    const dst = document.querySelector(`table.ss [name="${src.name.replace(/^ss[pa]/, "ss" + to)}"]`);
    if (!dst || dst.value === src.value) return;
    dst.value = src.value;
    dst.dispatchEvent(new Event("input", { bubbles: true }));
    dst.dispatchEvent(new Event("change", { bubbles: true }));
  });
});

// Charts: a corner Copy / Save (PNG) pair on each figure, shown on hover or focus. The chart's CSS is inlined into a
// clone first, so the export looks like the page. ponytail: the web font isn't embedded; exports fall back to a system sans.
const STYLE_PROPS = ["fill", "fill-opacity", "stroke", "stroke-width", "stroke-dasharray", "stroke-opacity", "opacity",
  "font-family", "font-size", "font-weight", "text-anchor", "dominant-baseline", "visibility", "display"];
const exportable = (svg) => {
  const out = svg.cloneNode(true), src = [svg, ...svg.querySelectorAll("*")], dst = [out, ...out.querySelectorAll("*")];
  // presentation attributes, not style="": the page CSP (style-src 'self') blocks inline styles in the image in some browsers
  src.forEach((el, i) => { const cs = getComputedStyle(el); STYLE_PROPS.forEach((p) => dst[i].setAttribute(p, cs.getPropertyValue(p))); });
  const vb = svg.viewBox.baseVal;
  out.setAttribute("xmlns", "http://www.w3.org/2000/svg");
  out.setAttribute("width", vb.width); out.setAttribute("height", vb.height);
  out.insertAdjacentHTML("afterbegin", `<rect x="${vb.x}" y="${vb.y}" width="100%" height="100%" fill="${getComputedStyle(document.body).backgroundColor}"/>`);
  return [new XMLSerializer().serializeToString(out), vb];
};
const slug = () => (document.title || "chart").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
const png = async (svg) => {
  const [text, vb] = exportable(svg), img = new Image(), c = document.createElement("canvas");
  img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(text);
  await img.decode();
  c.width = vb.width * 2; c.height = vb.height * 2; // 2x for crisp pastes and prints
  c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
  return new Promise((r) => c.toBlob(r, "image/png"));
};
const download = (blob, ext) => {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `${slug()}.${ext}`; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
};
const savers = {
  save: async (svg) => download(await png(svg), "png"),
  svg: async (svg) => download(new Blob([exportable(svg)[0]], { type: "image/svg+xml" }), "svg"),
  copy: (svg) => navigator.clipboard.write([new ClipboardItem({ "image/png": png(svg) })]),
};
const addExport = () => document.querySelectorAll(".fig:not(:has(> .xport))").forEach((fig) => {
  const svg = fig.querySelector("svg.chart");
  if (!svg) return;
  fig.insertAdjacentHTML("afterbegin", `<div class="xport">${window.isSecureContext ? '<button type="button" data-x="copy" title="Copy chart as image">Copy</button>' : ""}<button type="button" data-x="save" title="Download chart as PNG">PNG</button><button type="button" data-x="svg" title="Download chart as SVG">SVG</button></div>`);
  fig.firstElementChild.style.right = `${(100 * (svg.dataset.rm || 0)) / svg.viewBox.baseVal.width}%`; // flush with the plot's right edge
});
addExport();
document.addEventListener("htmx:afterSettle", addExport);

// Year table: Copy / CSV of the columns shown, as displayed. Each cell's first text node only, so a row's
// Break-even tag and warning popover stay out. The all-columns CSV is in the downloads section.
const tableCsv = (t) => [...t.rows].map((r) => [...r.cells].map((c) => {
  const v = (c.firstChild?.textContent ?? "").trim().replace(/\u2212/g, "-"); // typographic minus reads as text in spreadsheets
  return /[",\n]/.test(v) ? `"${v.replace(/"/g, '""')}"` : v;
}).join(",")).join("\r\n");
const tableCols = () => document.querySelector('.tabs2 [aria-current="true"]')?.dataset.label ?? "table";
const addTableExport = () => document.querySelectorAll(".tfig:not(:has(> .xport))").forEach((f) =>
  f.insertAdjacentHTML("afterbegin", `<div class="xport">${window.isSecureContext ? '<button type="button" data-t="copy" title="Copy the columns shown as CSV">Copy</button>' : ""}<button type="button" data-t="csv" title="Download the columns shown as CSV">CSV</button></div>`));
addTableExport();
document.addEventListener("htmx:afterSettle", addTableExport);
document.addEventListener("click", async (e) => {
  const b = e.target.closest?.(".tfig .xport button");
  if (!b) return;
  const csv = tableCsv(b.closest(".tfig").querySelector("table")), label = b.textContent;
  try {
    if (b.dataset.t === "copy") { await navigator.clipboard.writeText(csv); b.textContent = "Copied"; }
    else {
      const a = document.createElement("a");
      a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
      a.download = `${slug()}-${tableCols().toLowerCase().replace(/[^a-z0-9]+/g, "-")}.csv`; a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 1000); b.textContent = "Saved";
    }
  } catch (err) { console.error(err); b.textContent = "Failed"; }
  setTimeout(() => (b.textContent = label), 1500);
});
document.addEventListener("click", async (e) => {
  const b = e.target.closest?.(".fig .xport button");
  if (!b) return;
  const svg = [...b.closest(".fig").querySelectorAll("svg.chart")].find((s) => s.getClientRects().length); // the visible one (sweep)
  const label = b.textContent;
  try { await savers[b.dataset.x](svg); b.textContent = b.dataset.x === "copy" ? "Copied" : "Saved"; }
  catch (err) { console.error(err); b.textContent = "Failed"; }
  setTimeout(() => (b.textContent = label), 1500);
});

// Year pickers (Cash flow, Year detail) load their year on change; the Show button is kept only for no-JS.
document.addEventListener("change", (e) => {
  if (e.target.matches?.("select[data-autosubmit]")) e.target.form.requestSubmit();
});

// Tooltips: any element with data-tip (the chart's per-year cells) shows its text, lines split on newlines, in one floating
// box on hover, on a tap, and on keyboard focus. Delegated, so charts swapped in by htmx work with no setup.
const tip = Object.assign(document.createElement("div"), { className: "tip", role: "tooltip", hidden: true });
document.body.append(tip);
const clamp = (v, lo, hi) => Math.max(lo, Math.min(v, hi));
const showTip = (el, x, y) => {
  tip.textContent = el.dataset.tip; tip.hidden = false;
  tip.style.left = tip.style.top = "0px"; // measure at the origin, not squeezed against the right edge
  const r = tip.getBoundingClientRect(), vw = document.documentElement.clientWidth;
  y = clamp(y, 0, innerHeight); // a focused cell's top can be scrolled off
  tip.style.left = `${clamp(x + 14, 4, vw - r.width - 4)}px`;
  tip.style.top = `${clamp(y + 14 + r.height > innerHeight ? y - r.height - 14 : y + 14, 4, innerHeight - r.height - 4)}px`; // above the pointer near the bottom
};
const tipAt = (e) => e.target.closest?.("[data-tip]");
let byFocus = false; // a keyboard-opened tip follows its cell when focus scrolls the page; a pointer one hides
const hideTip = () => { tip.hidden = true; byFocus = false; };
const tipAtFocus = (el) => { const r = el.getBoundingClientRect(); showTip(el, r.left + r.width / 2, r.top); byFocus = true; };
for (const t of ["pointerover", "pointermove", "pointerdown"]) document.addEventListener(t, (e) => { byFocus = false; const el = tipAt(e); if (el) showTip(el, e.clientX, e.clientY); else hideTip(); });
document.addEventListener("pointerout", (e) => { if (e.pointerType === "mouse" && tipAt(e)) hideTip(); }); // a touch tip stays until the next tap elsewhere
document.addEventListener("focusin", (e) => { const el = tipAt(e); if (el) tipAtFocus(el); });
document.addEventListener("focusout", hideTip);
document.addEventListener("keydown", (e) => { if (e.key === "Escape") hideTip(); });
document.addEventListener("htmx:beforeSwap", hideTip);
addEventListener("scroll", () => { const a = document.activeElement; if (byFocus && a?.dataset?.tip) tipAtFocus(a); else hideTip(); }, { capture: true, passive: true }); // the tip is fixed, so it would drift off its cell
// A chart's year cells (or sweep bars), marked data-rove, are one tab stop (roving tabindex): whichever is focused, by key or
// click, becomes the stop; arrows, Home and End move focus between them.
const roving = (e) => e.target.closest?.("[data-rove]");
document.addEventListener("focusin", (e) => {
  const cur = roving(e);
  if (cur) cur.ownerSVGElement.querySelectorAll("[data-rove]").forEach((c) => { c.tabIndex = c === cur ? 0 : -1; });
});
document.addEventListener("keydown", (e) => {
  const cur = roving(e), step = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
  if (!cur || (!step && e.key !== "Home" && e.key !== "End")) return;
  const cells = [...cur.ownerSVGElement.querySelectorAll("[data-rove]")], i = cells.indexOf(cur);
  const next = cells[e.key === "Home" ? 0 : e.key === "End" ? cells.length - 1 : i + step];
  if (!next) return;
  e.preventDefault();
  next.focus();
});

// Roth conversions, step 2 (SPEC 7.6.2): Add or Remove target reloads the tab at a target's Fill to select (#f-fill2_kind...); it takes focus.
const focusLimit = () => { const e = /^#f-fill\d?_kind$/.test(location.hash) && document.getElementById(location.hash.slice(1)); if (e) e.focus(); };
focusLimit();

// Roth conversions: compare other targets for one target (SPEC 9.5.1) and the whole-plan test. A comparison shows in #cmp, a test in #sweep-result;
// each carries the fingerprint of the draft it was measured on (data-fp). Edits (debounced), comparisons and tests share the conversion form's
// queue, so each sees the draft the one before left. A comparison, a test or a row's button clicked while an edit is pending sends that edit
// first ("flush"); a row's button then goes ahead only once that edit succeeded and the table is still for the draft.
const cmp = () => document.getElementById("cmp");
const sweepBox = () => document.getElementById("sweep-result");
const reveal = () => cmp().scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start" }); // the comparison sits above the table: bring it to the reader; focus stays on the button
const cmpOpen = (limit) => document.querySelectorAll("button[data-compare]").forEach((b) => b.setAttribute("aria-expanded", String(b.dataset.compare === limit)));
const convForm = () => document.getElementById("conv-form");
const openSettings = () => { const d = document.getElementById("conv-set"); if (d) d.open = true; };
let pending = false, inflight = 0; // an edit typed and not yet sent; edits sent and not yet answered
let waiting = null; // a row's button clicked while an edit was not yet saved
const isEdit = (e) => e.detail.pathInfo?.requestPath.endsWith("/edit");
const rowAction = "button[form=cmp-act], button[form=sweep-use]";
document.addEventListener("input", (e) => { if (e.target.closest?.("#conv-form") && !e.target.closest("#sweep-box")) pending = true; });
document.addEventListener("htmx:beforeRequest", (e) => {
  const b = e.detail.elt;
  if (e.target === convForm() && isEdit(e)) { pending = false; inflight++; }
  if (!b.matches?.("button[data-compare]")) return;
  cmp().innerHTML = "";
  const p = cmp().appendChild(document.createElement("p"));
  p.textContent = b.textContent.replace(/^Compare other targets for/, "Comparing other targets for").replace(/^Compare/, "Comparing") + "…";
  cmpOpen(b.dataset.compare);
  reveal();
});
const failed = (e) => { // a comparison that did not finish must not stay "Comparing…"
  if (e.detail.elt?.matches?.("button[data-compare]")) {
    cmp().replaceChildren(Object.assign(document.createElement("p"), { className: "problem", textContent: "The comparison did not finish. Select the button to try again." }));
    cmpOpen(null);
    reveal();
  }
};
["htmx:sendError", "htmx:responseError", "htmx:sendAbort", "htmx:timeout"].forEach((n) => document.addEventListener(n, failed));
// After each edit: count it, turn a table of another draft into its notice (the server refuses its buttons too), and let a waiting row button
// go ahead only when the edit succeeded, no newer edit is pending, and the table is for exactly the draft the edit left.
document.addEventListener("htmx:afterRequest", (e) => {
  if (e.target !== convForm() || !isEdit(e)) return;
  inflight = Math.max(0, inflight - 1);
  const fp = e.detail.successful ? e.detail.xhr?.getResponseHeader("X-Draft") : null;
  for (const box of [cmp(), sweepBox()]) {
    const body = box?.querySelector("[data-fp]");
    if (!fp || !body || fp === body.dataset.fp) continue;
    body.replaceChildren(body.querySelector("template[data-stale]").content.cloneNode(true));
    delete body.dataset.fp; // stale once: a later edit leaves the notice as it is
  }
  if (!waiting || pending || inflight) return;
  const [act, box] = [waiting, waiting.getAttribute("form") === "sweep-use" ? sweepBox() : cmp()];
  waiting = null;
  if (fp && fp === box?.querySelector("[data-fp]")?.dataset.fp) act.form.requestSubmit(act);
});
document.addEventListener("htmx:afterSwap", (e) => {
  if (e.target === cmp()) { cmpOpen(cmp().querySelector("[data-limit]")?.dataset.limit); reveal(); } // the result is taller than "Comparing…": show its top
});
const flush = () => { if (pending) convForm().dispatchEvent(new Event("flush")); };
document.addEventListener("click", (e) => { if (e.target.closest?.(`button[data-compare], ${rowAction}`)) flush(); }, true); // before the button's own handler
document.addEventListener("submit", (e) => { if (e.target.id === "sweep-form") flush(); }, true); // the test's button or Enter in its ages
document.addEventListener("click", (e) => {
  const act = e.target.closest?.(rowAction);
  if (act && (pending || inflight)) { e.preventDefault(); waiting = act; }
  if (e.target.closest?.(".cmp-hide")) {
    const n = cmp().querySelector("[data-limit]")?.dataset.limit;
    cmp().innerHTML = ""; cmpOpen(null);
    const b = document.querySelector(`button[data-compare="${n}"]`);
    if (b) { openSettings(); b.closest("details")?.setAttribute("open", ""); b.focus(); } // a collapsed settings box or target holds it
  }
  const again = e.target.closest?.("button[data-again]");
  if (again) { // that target's own button (its target is opened first: a collapsed one holds it); else the first that shows (its Fill to may now be None)
    openSettings(); // narrow screens: the settings are collapsed and nothing inside shows
    const open = (s) => { if (s?.offsetParent) s.querySelector("details").open = true; return [...s?.querySelectorAll("button[data-compare]") ?? []].find((b) => b.offsetParent); };
    let b = open(document.querySelectorAll(".fslot")[Math.max(0, again.dataset.again - 1)]);
    for (const s of document.querySelectorAll(".fslot")) b ??= open(s);
    (b ?? [...document.querySelectorAll("button[data-compare]")].find((x) => x.offsetParent))?.click();
  }
});
// The whole-plan test sits inside the edit form: typing in it is not an edit of the plan. Its blank-age placeholders follow the edits.
document.getElementById("sweep-box")?.addEventListener("input", (e) => e.stopPropagation());
// Show withdrawals is view state, not an edit: it sends nothing. The box is locked on while any year has a withdrawal (the grid says so with
// data-wd-forced) and returns to what was chosen once they are cleared.
document.querySelector(".viewopt")?.addEventListener("input", (e) => e.stopPropagation());
const wdBox = document.getElementById("show-wd");
let wdChosen = false;
wdBox?.addEventListener("change", () => { if (!wdBox.disabled) wdChosen = wdBox.checked; openSettings(); }); // ticking it can narrow the layout to the collapsed one: keep the settings open
const syncWd = () => { const forced = !!document.querySelector("#conv-grid [data-wd-forced]"); wdBox.disabled = forced; wdBox.checked = forced || wdChosen; };
document.addEventListener("htmx:afterSettle", () => { if (wdBox) syncWd(); });
document.addEventListener("htmx:afterSettle", () => {
  const n = document.getElementById("sweep-now");
  if (!n) return;
  document.getElementById("sw-from").placeholder = n.dataset.from;
  document.getElementById("sw-to").placeholder = n.dataset.to;
});
