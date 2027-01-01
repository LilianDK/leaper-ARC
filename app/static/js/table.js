// Tabelle der Geschäftspartner: laden, suchen, sortieren, aufklappen, löschen, exportieren.
// Eine Zeile zeichnet table-row.js, in Bearbeitung table-edit.js.
import { $, esc, saveFile } from "./dom.js";
import { api } from "./api.js";
import { attributeOf, columnCount, state } from "./state.js";
import { isEmpty, plain } from "./format.js";
import { clearNotice, showError } from "./notice.js";
import { noteMatches } from "./notes.js";
import { closePartner, editPartner, initPartnerWindow, isPartnerOpen, openPartner, renderPartner } from "./partner-window.js";
import { renderReviewCount } from "./review.js";
import { closePanel, isOpen, onPanelEvent, openPanel, panelRow, togglePanel } from "./shares.js";
import { actions as editActions, editRow, initEditing, isEdited, isEditing, isEditingNew, startEdit, stopEdit } from "./table-edit.js";
import { partnerRow } from "./table-row.js";
import { tiers } from "./tiers.js";

const PAGE = 100;     // so viele Zeilen kommen auf einmal in die Seite, weitere beim Scrollen
let limit = PAGE;
let rows = [];        // alle passenden Einträge in der gezeigten Reihenfolge
let tier = new Map(); // Stufe je Partner, bei jedem Zeichnen neu berechnet
let sort = { id: null, dir: 1 };  // id: ID des Attributs, "number" oder "tier"
let deleting = null;  // ID des Eintrags, für den gerade „Löschen?“ gefragt wird
const unfolded = new Set();  // IDs der aufgeklappten Einträge, alle anderen sind einzeilig

const exportButtons = () => document.querySelectorAll("[data-export]");
const partnerOf = (id) => state.partners.find((p) => p.id === id);

// ---------- Suchen und sortieren ----------
const collator = new Intl.Collator("de", { numeric: true });

function compare(a, b, attribute) {
  const x = a.values[attribute.id], y = b.values[attribute.id];
  if (isEmpty(x) || isEmpty(y)) return isEmpty(x) - isEmpty(y);  // leere Werte immer ans Ende
  if (typeof x === "number") return sort.dir * (x - y);
  const text = (v) => (attribute.type === "date" ? v : plain(v, attribute.type));  // Datum bleibt JJJJ-MM-TT
  return sort.dir * collator.compare(text(x), text(y));
}

function visible() {
  const term = $("search").value.trim().toLowerCase();
  const noted = new Set(term ? state.notes.filter((n) => noteMatches(n, term)).map((n) => n.partner_id) : []);
  const matches = (p) => p.number.toLowerCase().includes(term) || noted.has(p.id) || tier.get(p.id).name.toLowerCase() === term
    || state.attributes.some((a) => plain(p.values[a.id], a.type).toLowerCase().includes(term));
  const found = state.partners.filter((p) => !term || isEdited(p.id) || isOpen(p.id) || matches(p));
  if (sort.id === "number") return found.sort((a, b) => sort.dir * (a.id - b.id));
  if (sort.id === "tier") return found.sort((a, b) => sort.dir * (tier.get(a.id).rank - tier.get(b.id).rank));
  const by = attributeOf(sort.id);
  return by ? found.sort((a, b) => compare(a, b, by)) : found;
}

// ---------- Zeichnen ----------
/** Zeile ohne den aufgeklappten Konzern darunter. */
const plainRow = (p) => partnerRow(p, { tier: tier.get(p.id), unfolded: unfolded.has(p.id), asking: deleting === p.id, disabled: isEditing() });

function viewRow(p) {
  if (isEdited(p.id)) return editRow(tier.get(p.id));
  return plainRow(p) + (isOpen(p.id) ? panelRow(p, columnCount()) : "");
}

function headRow() {
  const head = (id, title) => {
    const dir = sort.id === id ? sort.dir : 0;
    return `<th aria-sort="${dir ? (dir > 0 ? "ascending" : "descending") : "none"}"><button type="button" data-sort="${id}">${title}${dir ? (dir > 0 ? " ▲" : " ▼") : ""}</button></th>`;
  };
  const attributes = state.attributes.map((a) => head(a.id, `<span translate="no">${esc(a.name)}</span>${a.required ? " *" : ""}`)).join("");
  return `<tr>${head("number", "ID")}${head("tier", "Stufe")}${attributes}<th>Konzern</th><th>Dokumente</th><th>Notizen</th><th>Geändert</th><th class="actions"></th></tr>`;
}

function emptyText() {
  if (!state.attributes.length) return "Es sind keine Attribute festgelegt. Ein Admin kann sie anlegen.";
  return state.partners.length ? "Keine Treffer." : "Noch keine Geschäftspartner. Mit „+ Geschäftspartner“ den ersten anlegen.";
}

/** Eintrag auf- oder zuklappen. Nur seine Zeile wird neu gezeichnet. */
function fold(id, row) {
  if (!unfolded.delete(id)) unfolded.add(id);
  row.outerHTML = plainRow(partnerOf(id));
  $("partner-rows").querySelector(`.fold[data-fold="${id}"]`).focus();
}

/** Die nächsten Zeilen anhängen, ohne die vorhandenen neu zu zeichnen. */
function showMore() {
  if (limit >= rows.length) return;
  $("partner-rows").insertAdjacentHTML("beforeend", rows.slice(limit, limit + PAGE).map(viewRow).join(""));
  limit += PAGE;
  $("table-more").hidden = limit >= rows.length;
}

export function renderTable() {
  tier = tiers();
  rows = visible();
  // Ein Eintrag, der bearbeitet wird oder dessen Konzern offen ist, muss immer dabei sein
  limit = Math.max(limit, rows.findIndex((p) => isEdited(p.id) || isOpen(p.id)) + 1);
  $("partner-head").innerHTML = headRow();
  $("partner-rows").innerHTML = (isEditingNew() ? editRow() : "") + rows.slice(0, limit).map(viewRow).join("");
  $("table-more").hidden = limit >= rows.length;
  $("partner-count").textContent = rows.length < state.partners.length ? `${rows.length} von ${state.partners.length}` : state.partners.length;
  const nothing = !rows.length && !isEditing();
  $("table-wrap").hidden = nothing;
  $("empty").hidden = !nothing;
  $("empty").textContent = emptyText();
  renderReviewCount();
  $("partner-add").disabled = isEditing() || !state.attributes.length;
  for (const button of exportButtons()) button.disabled = !state.partners.length;
  renderPartner(tier);
}

export async function loadTable() {
  const { revision, attributes, removed = [], partners, shares, documents, notes, review_months } = await api.table();
  Object.assign(state, { revision, attributes, removed, partners, shares, documents, notes, review_months });
  closePanel();
  stopEdit();
  deleting = null;
  renderTable();
}

// ---------- Aktionen ----------
async function remove(id) {
  const { version } = partnerOf(id);
  deleting = null;
  try {
    await api.deletePartner(id, version);
    state.partners = state.partners.filter((p) => p.id !== id);
    state.notes = state.notes.filter((n) => n.partner_id !== id);
    state.shares = state.shares.filter((s) => s.parent !== id && s.child !== id);
    if (isOpen(id)) closePanel();
    clearNotice();
    renderTable();
  } catch (err) {
    if (err.status === 409 || err.status === 404) await loadTable().catch(() => {});
    renderTable();
    showError(err);
  }
}

/** Eintrag bearbeiten, ohne partner einen neuen anlegen. */
function edit(partner) {
  deleting = null;
  closePanel();
  startEdit(partner);
}

/** Konzern auf- oder zuklappen. Aus dem Fenster heraus geht es in der Tabelle weiter. */
function showGroup(id) {
  deleting = null;
  if (isPartnerOpen()) { closePartner(); openPanel(id); } else togglePanel(id);
  renderTable();
}

function openWindow(id) {
  openPartner(id);
  renderPartner(tier);
}

const actions = {
  ...editActions,
  open: openWindow,
  "edit-window": editPartner,
  edit: (id) => edit(partnerOf(id)),
  ask: (id) => { deleting = id; renderTable(); },
  keep: () => { deleting = null; renderTable(); },
  delete: remove,
  group: showGroup,
  reload: () => loadTable().catch(showError),
};

async function exportFile(format) {
  try {
    saveFile(await api.exportFile(format));
  } catch (err) { showError(err); }
}

function onAction(e) {
  const button = e.target.closest("button[data-act]");
  if (button && actions[button.dataset.act]) actions[button.dataset.act](Number(button.dataset.id));
}

export function initTable() {
  const body = $("partner-rows");
  initEditing(renderTable);
  initPartnerWindow(renderTable);
  body.addEventListener("click", (e) => {
    const folded = e.target.closest("[data-fold]");
    if (folded) fold(Number(folded.dataset.fold), folded.closest("tr"));
    onAction(e);
    const row = e.target.closest("tr[data-partner]");
    // Knöpfe, Links und die Spalte mit den Aktionen behalten ihre Aufgabe. Wer Text markiert, will kein Fenster
    if (!row || isEditing() || e.target.closest("button, a, td.actions") || !getSelection().isCollapsed) return;
    openWindow(Number(row.dataset.partner));
  });
  $("partner").addEventListener("click", onAction);
  // Kurz vor dem Ende der Tabelle die nächsten Zeilen holen
  new IntersectionObserver(([end]) => { if (end.isIntersecting) showMore(); }, { rootMargin: "800px" }).observe($("table-more"));
  for (const type of ["click", "change", "submit"]) body.addEventListener(type, (e) => onPanelEvent(e, renderTable));
  $("partner-head").addEventListener("click", (e) => {
    const button = e.target.closest("button[data-sort]");
    if (!button) return;
    const id = Number(button.dataset.sort) || button.dataset.sort;
    sort = { id, dir: sort.id === id ? -sort.dir : 1 };
    limit = PAGE;
    renderTable();
  });
  $("search").addEventListener("input", () => { limit = PAGE; renderTable(); });
  document.addEventListener("lang:change", () => { if (!isEditing()) renderTable(); });
  $("partner-add").addEventListener("click", () => edit(null));
  for (const button of exportButtons()) button.addEventListener("click", () => exportFile(button.dataset.export));
}
