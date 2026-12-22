// Filter des Graphen nach OPIDs, genauer nach den Einträgen aller Attribute vom Typ Links.
import { $, esc, saveFile } from "./dom.js";
import { api } from "./api.js";
import { state } from "./state.js";
import { showError } from "./notice.js";

const MOST = 200;             // so viele Einträge zeigt die Liste, weitere findet die Suche
let all = new Map();          // Schlüssel -> { attribute, label, count }
const chosen = new Set();     // Schlüssel der gewählten Einträge

export const linkAttributes = () => state.attributes.filter((a) => a.type === "links");
/** Gleiche Bezeichnung heißt gleicher Eintrag, unabhängig von Groß- und Kleinschreibung. */
export const linkKey = (attributeId, name) => `a${attributeId}:${name.toLowerCase()}`;
export const isChosen = (key) => !chosen.size || chosen.has(key);
const byName = (a, b) => a[1].label.localeCompare(b[1].label, "de", { numeric: true });

/** Alle Partner ohne Filter, sonst die mit mindestens einem gewählten Eintrag. */
export function filteredPartners() {
  if (!chosen.size) return state.partners;
  return state.partners.filter((p) => linkAttributes().some((a) => (p.values[a.id] ?? []).some((l) => chosen.has(linkKey(a.id, l.label)))));
}

function renderList() {
  const term = $("link-search").value.trim().toLowerCase(), several = linkAttributes().length > 1;
  const found = [...all].filter(([, l]) => l.label.toLowerCase().includes(term)).sort(byName)
    .sort((a, b) => chosen.has(b[0]) - chosen.has(a[0]));  // gewählte zuerst
  $("link-options").innerHTML = found.slice(0, MOST).map(([key, l]) =>
    `<label><input type="checkbox" value="${esc(key)}" ${chosen.has(key) ? "checked" : ""}> ${esc(several ? `${l.attribute.name}: ${l.label}` : l.label)} <span class="share-info">${l.count}</span></label>`).join("")
    + (found.length > MOST ? `<p class="hint">${found.length - MOST} weitere, bitte suchen.</p>` : "")
    || '<p class="hint">Keine Treffer.</p>';
}

function renderSummary() {
  const name = linkAttributes().map((a) => a.name).join(" / "), names = [...chosen].map((key) => all.get(key).label);
  $("link-summary").textContent = names.length > 2 ? `${names.length} ${name} gewählt` : names.join(", ") || `Nach ${name} filtern`;
  $("link-reset").hidden = $("link-contacts").hidden = $("link-count").hidden = !chosen.size;
  const count = filteredPartners().length;
  $("link-count").textContent = `${count} Unternehmen`;
}

/** Auswahl an die aktuellen Daten anpassen und anzeigen. */
export function renderLinkFilter() {
  all = new Map();
  for (const a of linkAttributes()) for (const p of state.partners) for (const l of p.values[a.id] ?? []) {
    const key = linkKey(a.id, l.label);
    if (!all.has(key)) all.set(key, { attribute: a, label: l.label, count: 0 });
    all.get(key).count += 1;
  }
  for (const key of chosen) if (!all.has(key)) chosen.delete(key);
  $("link-filter").hidden = !all.size;
  renderSummary();
  if (!$("link-box").contains(document.activeElement) || document.activeElement.type !== "checkbox") renderList();  // Fokus behalten
}

export function chooseOnly(key) { chosen.clear(); chosen.add(key); renderList(); }

/** Excel-Datei mit allen Kontakten der Unternehmen zu diesen Einträgen. */
export async function exportContacts(keys = [...chosen]) {
  try {
    saveFile(await api.exportContacts(keys.map((key) => ({ attribute: all.get(key).attribute.id, label: all.get(key).label }))));
  } catch (err) { showError(err); }
}

/** changed zeichnet den Graphen neu. */
export function initLinkFilter(changed) {
  const box = $("link-box");
  $("link-search").addEventListener("input", renderList);
  $("link-options").addEventListener("change", (e) => {
    if (e.target.checked) chosen.add(e.target.value); else chosen.delete(e.target.value);
    changed();
  });
  $("link-reset").addEventListener("click", () => { chosen.clear(); $("link-search").value = ""; renderList(); changed(); });
  $("link-contacts").addEventListener("click", () => exportContacts());
  box.addEventListener("toggle", () => { if (box.open) { renderList(); $("link-search").focus(); } });
  box.addEventListener("keydown", (e) => { if (e.key === "Escape") { box.open = false; $("link-summary").focus(); } });
  document.addEventListener("click", (e) => { if (!box.contains(e.target)) box.open = false; });
}
