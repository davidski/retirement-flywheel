// A range input's readout follows it while dragging (inline handlers are blocked by the CSP).
document.addEventListener("input", (e) => {
  if (e.target.matches("input[type=range]") && e.target.nextElementSibling?.tagName === "OUTPUT") e.target.nextElementSibling.value = e.target.value;
});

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
const openBad = () => document.querySelectorAll("details.sect:not([open])").forEach((d) => { if (d.querySelector(".err:not(:empty)")) d.open = true; });
openBad();
document.addEventListener("htmx:afterSettle", openBad);
