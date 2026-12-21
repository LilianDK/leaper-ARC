// Tabelle der Geschäftspartner: suchen, sortieren, direkt in der Zeile bearbeiten
import { $, esc, errorHtml } from "./dom.js";
import { api } from "./api.js";
import { state } from "./state.js";
import { clearNotice, showError } from "./notice.js";
import { closePanel, groupCell, isOpen, onPanelEvent, panelRow, togglePanel } from "./shares.js";

let editing = null;   // { id, version, values, error, busy }, id = null bei neuem Eintrag
let deleting = null;  // ID des Eintrags, für den gerade „Löschen?“ gefragt wird
let sort = { id: null, dir: 1 };

export const isEditing = () => editing !== null;
const isEmpty = (v) => v === null || v === undefined || v === "";

// ---------- Werte anzeigen ----------
function plain(value, type) {
  if (isEmpty(value)) return "";
  if (type === "boolean") return value ? "Ja" : "Nein";
  if (type === "date") { const [y, m, d] = value.split("-"); return `${d}.${m}.${y}`; }
  if (type === "number") return value.toLocaleString("de-DE", { useGrouping: false, maximumFractionDigits: 15 });
  return String(value);
}

function changed(p) {
  const when = new Date(p.updated_at).toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit", year: "numeric" });
  return `${when} · ${esc(p.updated_by)}`;
}

// ---------- Zeilen ----------
function viewRow(p) {
  const cells = state.attributes.map((a) => `<td>${isEmpty(p.values[a.id]) ? '<span class="null">–</span>' : esc(plain(p.values[a.id], a.type))}</td>`).join("");
  const off = editing ? "disabled" : "";
  const linked = state.shares.filter((s) => s.parent === p.id || s.child === p.id).length;
  const question = linked ? `Mit ${linked} ${linked === 1 ? "Beteiligung" : "Beteiligungen"} löschen?` : "Löschen?";
  const actions = deleting === p.id
    ? `${question} <button class="primary" type="button" data-act="delete" data-id="${p.id}">Ja</button>
       <button class="ghost" type="button" data-act="keep">Nein</button>`
    : `<button class="secondary" type="button" data-act="edit" data-id="${p.id}" ${off}>Bearbeiten</button>
       <button class="ghost" type="button" data-act="ask" data-id="${p.id}" ${off}>Löschen</button>`;
  return `<tr class="${isOpen(p.id) ? "open" : ""}">${cells}<td class="group">${groupCell(p, off)}</td><td class="changed">${changed(p)}</td><td class="actions">${actions}</td></tr>`
    + (isOpen(p.id) ? panelRow(p, state.attributes.length + 3) : "");
}

function field(a) {
  const value = editing.values[a.id];
  const common = `class="input" data-attr="${a.id}" aria-label="${esc(a.name)}"${a.required ? " required" : ""}`;
  const choice = (options) => `<select ${common}><option value="">–</option>${options.map((o) =>
    `<option ${o === value ? "selected" : ""}>${esc(o)}</option>`).join("")}</select>`;
  if (a.type === "boolean") return choice(["Ja", "Nein"]);
  if (a.type === "select") return choice(a.options);
  if (a.type === "date") return `<input ${common} type="date" value="${esc(value)}">`;
  return `<input ${common} type="text" ${a.type === "number" ? 'inputmode="decimal"' : ""} value="${esc(value)}">`;
}

function editRow() {
  const cells = state.attributes.map((a) => `<td>${field(a)}</td>`).join("");
  const off = editing.busy ? "disabled" : "";
  const row = `<tr class="editing">${cells}<td class="group"></td><td class="changed"></td><td class="actions">
    <button class="primary" type="button" data-act="save" ${off}>Speichern</button>
    <button class="ghost" type="button" data-act="cancel" ${off}>Abbrechen</button></td></tr>`;
  if (!editing.error) return row;
  const reload = editing.error.status === 409 || editing.error.status === 404
    ? ' <button class="secondary" type="button" data-act="reload">Verwerfen und neu laden</button>' : "";
  return `${row}<tr class="row-error" role="alert"><td colspan="${state.attributes.length + 3}">${errorHtml(editing.error.message)}${reload}</td></tr>`;
}

function compare(a, b, attribute) {
  const x = a.values[attribute.id], y = b.values[attribute.id];
  if (isEmpty(x) || isEmpty(y)) return isEmpty(x) - isEmpty(y);  // leere Werte immer ans Ende
  return sort.dir * (typeof x === "string" ? x.localeCompare(y, "de", { numeric: true }) : x - y);
}

function visible() {
  const term = $("search").value.trim().toLowerCase();
  const rows = state.partners.filter((p) => p.id === editing?.id || isOpen(p.id) || !term
    || state.attributes.some((a) => plain(p.values[a.id], a.type).toLowerCase().includes(term)));
  const by = state.attributes.find((a) => a.id === sort.id);
  return by ? rows.sort((a, b) => compare(a, b, by)) : rows;
}

export function renderTable() {
  const rows = visible();
  $("partner-head").innerHTML = `<tr>${state.attributes.map((a) => {
    const dir = sort.id === a.id ? sort.dir : 0;
    return `<th aria-sort="${dir ? (dir > 0 ? "ascending" : "descending") : "none"}"><button type="button" data-sort="${a.id}">${esc(a.name)}${a.required ? " *" : ""}${dir ? (dir > 0 ? " ▲" : " ▼") : ""}</button></th>`;
  }).join("")}<th>Konzern</th><th>Geändert</th><th class="actions"></th></tr>`;
  $("partner-rows").innerHTML = (editing && editing.id === null ? editRow() : "")
    + rows.map((p) => (p.id === editing?.id ? editRow() : viewRow(p))).join("");
  $("partner-count").textContent = rows.length < state.partners.length ? `${rows.length} von ${state.partners.length}` : state.partners.length;
  const nothing = !rows.length && !editing;
  $("table-wrap").hidden = nothing;
  $("empty").hidden = !nothing;
  $("empty").textContent = !state.attributes.length ? "Es sind keine Attribute festgelegt. Ein Admin kann sie anlegen."
    : state.partners.length ? "Keine Treffer." : "Noch keine Geschäftspartner. Mit „+ Geschäftspartner“ den ersten anlegen.";
  $("partner-add").disabled = isEditing() || !state.attributes.length;
  $("export").disabled = !state.partners.length;
}

export async function loadTable() {
  const { revision, attributes, removed = [], partners, shares } = await api.table();
  Object.assign(state, { revision, attributes, removed, partners, shares });
  closePanel();
  editing = deleting = null;
  renderTable();
}

// ---------- Aktionen ----------
function edit(partner) {
  deleting = null;
  closePanel();
  editing = { id: partner?.id ?? null, version: partner?.version, error: null, busy: false,
    values: Object.fromEntries(state.attributes.map((a) => {
      const value = partner?.values[a.id];
      return [a.id, a.type === "date" ? value ?? "" : plain(value, a.type)];
    })) };
  renderTable();
  $("partner-rows").querySelector("tr.editing .input")?.focus();
}

async function save() {
  if (editing.busy) return;
  editing.busy = true;
  editing.error = null;
  renderTable();
  try {
    const { id, version, values } = editing;
    const saved = id === null ? await api.createPartner(values) : await api.updatePartner(id, version, values);
    state.partners = id === null ? [saved, ...state.partners] : state.partners.map((p) => (p.id === id ? saved : p));
    editing = null;
    clearNotice();
  } catch (err) {
    editing.busy = false;
    editing.error = err;
    if (err.status === 401) showError(err);
  }
  renderTable();
}

async function remove(id) {
  const partner = state.partners.find((p) => p.id === id);
  deleting = null;
  try {
    await api.deletePartner(id, partner.version);
    state.partners = state.partners.filter((p) => p.id !== id);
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

const actions = {
  edit: (id) => edit(state.partners.find((p) => p.id === id)),
  ask: (id) => { deleting = id; renderTable(); },
  keep: () => { deleting = null; renderTable(); },
  delete: remove,
  group: (id) => { deleting = null; togglePanel(id); renderTable(); },
  save,
  cancel: () => { editing = null; renderTable(); },
  reload: () => loadTable().catch(showError),
};

async function exportExcel() {
  try {
    const { blob, name } = await api.exportExcel();
    const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(blob), download: name });
    a.click();
    URL.revokeObjectURL(a.href);
  } catch (err) { showError(err); }
}

export function initTable() {
  const body = $("partner-rows");
  body.addEventListener("click", (e) => {
    const button = e.target.closest("button[data-act]");
    if (button && actions[button.dataset.act]) actions[button.dataset.act](Number(button.dataset.id));
  });
  body.addEventListener("input", (e) => { if (e.target.dataset.attr) editing.values[e.target.dataset.attr] = e.target.value; });
  body.addEventListener("keydown", (e) => {
    if (!e.target.dataset.attr) return;
    if (e.key === "Enter") { e.preventDefault(); save(); }
    if (e.key === "Escape" && !editing.busy) actions.cancel();
  });
  for (const type of ["click", "change", "submit"]) body.addEventListener(type, (e) => onPanelEvent(e, renderTable));
  $("partner-head").addEventListener("click", (e) => {
    const button = e.target.closest("button[data-sort]");
    if (!button) return;
    const id = Number(button.dataset.sort);
    sort = { id, dir: sort.id === id ? -sort.dir : 1 };
    renderTable();
  });
  $("search").addEventListener("input", renderTable);
  $("partner-add").addEventListener("click", () => edit(null));
  $("export").addEventListener("click", exportExcel);
}
