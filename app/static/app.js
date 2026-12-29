// A range input's readout follows it while dragging (inline handlers are blocked by the CSP).
document.addEventListener("input", (e) => {
  if (e.target.matches("input[type=range]") && e.target.nextElementSibling?.tagName === "OUTPUT") e.target.nextElementSibling.value = e.target.value;
});
