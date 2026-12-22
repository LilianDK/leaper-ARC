// Tabelle der Geschäftspartner: suchen, sortieren, aufklappen, direkt in der Zeile bearbeiten
import { $, contactHtml, esc, errorHtml, linkHtml } from "./dom.js";
import { api } from "./api.js";
import { PAIRS, state } from "./state.js";
import { clearNotice, showError } from "./notice.js";
import { documentCell } from "./documents.js";
import { noteCell, noteMatches, notesOf } from "./notes.js";
import { tierHtml, tiers } from "./tiers.js";
import { closePanel, groupCell, isOpen, onPanelEvent, panelRow, togglePanel } from "./shares.js";

let editing = null;   // { id, version, values, error, busy, losing }, id = null bei neuem Eintrag
let deleting = null;  // ID des Eintrags, für den gerade „Löschen?“ gefragt wird
const unfolded = new Set();  // IDs der aufgeklappten Einträge, alle anderen sind einzeilig
const PAGE = 100;     // so viele Zeilen kommen auf einmal in die Seite, weitere beim Scrollen
let limit = PAGE;
let rows = [];        // alle passenden Einträge in der gezeigten Reihenfolge
let tier = new Map(); // Stufe je Partner, bei jedem Zeichnen neu berechnet
let sort = { id: null, dir: 1 };  // id: ID des Attributs, "number" oder "tier"

export const isEditing = () => editing !== null;
const exportButtons = () => document.querySelectorAll("[data-export]");
const isEmpty = (v) => v === null || v === undefined || v === "";

// ---------- Werte anzeigen ----------
export function plain(value, type) {
  if (isEmpty(value)) return "";
  if (type === "boolean") return value ? "Ja" : "Nein";
  if (type === "multi") return value.join(", ");
  if (type === "links") return value.map((l) => l.label).join(", ");
  if (type === "contacts") return value.map((c) => (c.email && c.email !== c.label ? `${c.label} (${c.email})` : c.label)).join(", ");
  if (type === "date") { const [y, m, d] = value.split("-"); return `${d}.${m}.${y}`; }
  if (type === "number") return value.toLocaleString("de-DE", { useGrouping: false, maximumFractionDigits: 15 });
  return String(value);
}

function show(value, type) {
  if (isEmpty(value)) return '<span class="null">–</span>';
  if (type === "links") return value.map((l) => `<span class="line">${linkHtml(l)}</span>`).join("");
  if (type === "contacts") return value.map((c) => `<span class="line">${contactHtml(c)}</span>`).join("");
  return esc(plain(value, type));
}

const attribute = (id) => state.attributes.find((a) => a.id === id);

/** Wert, den es nach der Regel „nur bei Ja“ nicht geben dürfte, etwa weil er älter ist als die Regel. */
function mismatch(p, a) {
  if (!a.depends_on || isEmpty(p.values[a.id]) || p.values[a.depends_on] === true) return "";
  return `<span class="mismatch" title="„${esc(attribute(a.depends_on).name)}“ steht nicht auf Ja">⚠</span> `;
}

/** Zelle eines Attributs. Zugeklappt steht bei mehreren Links die Anzahl da, bei Ansprechpartnern der erste Name. */
function cell(p, a) {
  const value = p.values[a.id];
  if (unfolded.has(p.id)) return `<td>${mismatch(p, a)}${a.type === "text" && value?.length > 60 ? `<div class="long">${esc(value)}</div>` : show(value, a.type)}</td>`;
  if (a.type === "links" && value?.length > 1) return `<td><button class="link" type="button" data-fold="${p.id}">${value.length} ${esc(a.name)}</button></td>`;
  if (a.type === "contacts" && value) {
    const more = value.length > 1 ? ` <span class="share-info">+${value.length - 1}</span>` : "";
    return `<td title="${esc(plain(value, a.type))}"><button class="link" type="button" data-fold="${p.id}">${esc(value[0].label)}${more}</button></td>`;
  }
  return `<td${value?.length > 15 && a.type !== "links" ? ` title="${esc(plain(value, a.type))}"` : ""}>${mismatch(p, a)}${show(value, a.type)}</td>`;
}

/** Eintrag auf- oder zuklappen. Nur seine Zeile wird neu gezeichnet. */
function fold(id, row) {
  if (!unfolded.delete(id)) unfolded.add(id);
  row.outerHTML = partnerRow(state.partners.find((p) => p.id === id));
  $("partner-rows").querySelector(`.fold[data-fold="${id}"]`).focus();
}

function changed(p) {
  const when = new Date(p.updated_at).toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit", year: "numeric" });
  return `${when} · ${esc(p.updated_by)}`;
}

// ---------- Zeilen ----------
const columnCount = () => state.attributes.length + 7;  // plus ID, Stufe, Konzern, Dokumente, Notizen, Geändert, Aktionen

function partnerRow(p) {
  const cells = state.attributes.map((a) => cell(p, a)).join("");
  const off = editing ? "disabled" : "";
  const linked = state.shares.filter((s) => s.parent === p.id || s.child === p.id).length;
  const notes = notesOf(p.id).length;
  const lost = [linked && `${linked} ${linked === 1 ? "Beteiligung" : "Beteiligungen"}`, notes && `${notes} ${notes === 1 ? "Notiz" : "Notizen"}`].filter(Boolean);
  const question = lost.length ? `Mit ${lost.join(" und ")} löschen?` : "Löschen?";
  const actions = deleting === p.id
    ? `${question} <button class="primary" type="button" data-act="delete" data-id="${p.id}">Ja</button>
       <button class="ghost" type="button" data-act="keep">Nein</button>`
    : `<button class="secondary" type="button" data-act="edit" data-id="${p.id}" ${off}>Bearbeiten</button>
       <button class="ghost" type="button" data-act="ask" data-id="${p.id}" ${off}>Löschen</button>`;
  const open = unfolded.has(p.id);
  const toggle = `<button class="fold" type="button" data-fold="${p.id}" aria-expanded="${open}" aria-label="${p.number} ${open ? "zuklappen" : "aufklappen"}">${open ? "▾" : "▸"}</button>`;
  return `<tr class="${open ? "full" : "short"}${isOpen(p.id) ? " open" : ""}"><td class="number">${toggle}${p.number}</td><td>${tierHtml(tier.get(p.id))}</td>${cells}<td class="group">${groupCell(p, off)}</td><td class="group">${documentCell(p.id)}</td><td class="group">${noteCell(p.id)}</td><td class="changed">${changed(p)}</td><td class="actions">${actions}</td></tr>`;
}

const viewRow = (p) => (p.id === editing?.id ? editRow() : partnerRow(p) + (isOpen(p.id) ? panelRow(p, columnCount()) : ""));

/** Gesperrt, solange das Ja/Nein-Attribut, von dem a abhängt, nicht auf „Ja“ steht. */
const isLocked = (a) => Boolean(a.depends_on) && editing.values[a.depends_on] !== "Ja";
/** Wert in der Bearbeitung als Text, "" wenn leer. */
const draftText = (a) => [editing.values[a.id]].flat().map((v) => (typeof v === "object" ? v.label || v.url || v.email : v)).filter(Boolean).join(", ");

function field(a) {
  const value = editing.values[a.id];
  if (isLocked(a)) return `<div class="locked">${esc(draftText(a)) || "–"}<small>Nur bei „${esc(attribute(a.depends_on).name)}“ = Ja</small></div>`;
  const common = `class="input" data-attr="${a.id}" aria-label="${esc(a.name)}"${a.required ? " required" : ""}`;
  const choice = (options) => `<select ${common}><option value="">–</option>${options.map((o) =>
    `<option ${o === value ? "selected" : ""}>${esc(o)}</option>`).join("")}</select>`;
  if (a.type === "boolean") return choice(["Ja", "Nein"]);
  if (a.type === "select") return choice(a.options);
  if (a.type === "date") return `<input ${common} type="date" value="${esc(value)}">`;
  if (a.type === "multi") {
    return `<details class="multi"><summary class="input">${esc(value.join(", ")) || "–"}</summary>${a.options.map((o) =>
      `<label><input type="checkbox" data-multi="${a.id}" value="${esc(o)}" ${value.includes(o) ? "checked" : ""}> ${esc(o)}</label>`).join("")}</details>`;
  }
  if (PAIRS[a.type]) {
    const pair = PAIRS[a.type];
    return value.map((l, i) => {
      const part = (k, placeholder) => `<input class="input" data-link="${a.id}" data-i="${i}" data-k="${k}" value="${esc(l[k])}" placeholder="${placeholder}" aria-label="${esc(a.name)} ${i + 1}: ${placeholder}">`;
      return `<div class="link-edit">${part("label", pair.label)}${part(pair.key, pair.target)}
        <button class="icon" type="button" data-link-del="${i}" data-link-attr="${a.id}" title="Entfernen" aria-label="${esc(a.name)} ${i + 1} entfernen">✕</button></div>`;
    }).join("") + `<button class="link" type="button" data-link-add="${a.id}">+ ${esc(a.name)}</button>`;
  }
  if (a.type === "text") return `<textarea ${common} rows="${value.length > 60 || value.includes("\n") ? 5 : 1}">${esc(value)}</textarea>`;
  return `<input ${common} type="text" ${a.type === "number" ? 'inputmode="decimal"' : ""} value="${esc(value)}">`;
}

function editRow() {
  const cells = state.attributes.map((a) => `<td>${field(a)}</td>`).join("");
  const off = editing.busy ? "disabled" : "";
  const number = state.partners.find((p) => p.id === editing.id)?.number ?? '<span title="Wird beim Speichern vergeben">neu</span>';
  const row = `<tr class="editing"><td class="number">${number}</td><td>${tier.has(editing.id) ? tierHtml(tier.get(editing.id)) : ""}</td>${cells}<td class="group"></td><td class="group"></td><td class="group"></td><td class="changed"></td><td class="actions">
    <button class="primary" type="button" data-act="save" ${off}>Speichern</button>
    <button class="ghost" type="button" data-act="cancel" ${off}>Abbrechen</button></td></tr>`;
  if (editing.losing) {
    const [{ depends_on }] = editing.losing;
    return `${row}<tr class="row-error" role="alert"><td colspan="${columnCount()}"><div>${errorHtml(`„${attribute(depends_on).name}“ steht nicht auf Ja. Beim Speichern wird entfernt: ${editing.losing.map((a) => `${a.name} (${draftText(a)})`).join("; ")}.`)}
      <button class="primary" type="button" data-act="lose">Entfernen und speichern</button> <button class="secondary" type="button" data-act="back">Zurück</button></div></td></tr>`;
  }
  if (!editing.error) return row;
  const reload = editing.error.status === 409 || editing.error.status === 404
    ? ' <button class="secondary" type="button" data-act="reload">Verwerfen und neu laden</button>' : "";
  return `${row}<tr class="row-error" role="alert"><td colspan="${columnCount()}"><div>${errorHtml(editing.error.message)}${reload}</div></td></tr>`;
}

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
  const found = state.partners.filter((p) => p.id === editing?.id || isOpen(p.id) || !term
    || p.number.toLowerCase().includes(term) || noted.has(p.id) || tier.get(p.id).name.toLowerCase() === term || state.attributes.some((a) => plain(p.values[a.id], a.type).toLowerCase().includes(term)));
  if (sort.id === "number") return found.sort((a, b) => sort.dir * (a.id - b.id));
  if (sort.id === "tier") return found.sort((a, b) => sort.dir * (tier.get(a.id).rank - tier.get(b.id).rank));
  const by = state.attributes.find((a) => a.id === sort.id);
  return by ? found.sort((a, b) => compare(a, b, by)) : found;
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
  limit = Math.max(limit, rows.findIndex((p) => p.id === editing?.id || isOpen(p.id)) + 1);
  const head = (id, title) => {
    const dir = sort.id === id ? sort.dir : 0;
    return `<th aria-sort="${dir ? (dir > 0 ? "ascending" : "descending") : "none"}"><button type="button" data-sort="${id}">${title}${dir ? (dir > 0 ? " ▲" : " ▼") : ""}</button></th>`;
  };
  $("partner-head").innerHTML = `<tr>${head("number", "ID")}${head("tier", "Stufe")}${state.attributes.map((a) => head(a.id, `${esc(a.name)}${a.required ? " *" : ""}`)).join("")}<th>Konzern</th><th>Dokumente</th><th>Notizen</th><th>Geändert</th><th class="actions"></th></tr>`;
  $("partner-rows").innerHTML = (editing && editing.id === null ? editRow() : "")
    + rows.slice(0, limit).map(viewRow).join("");
  $("table-more").hidden = limit >= rows.length;
  $("partner-count").textContent = rows.length < state.partners.length ? `${rows.length} von ${state.partners.length}` : state.partners.length;
  const nothing = !rows.length && !editing;
  $("table-wrap").hidden = nothing;
  $("empty").hidden = !nothing;
  $("empty").textContent = !state.attributes.length ? "Es sind keine Attribute festgelegt. Ein Admin kann sie anlegen."
    : state.partners.length ? "Keine Treffer." : "Noch keine Geschäftspartner. Mit „+ Geschäftspartner“ den ersten anlegen.";
  $("partner-add").disabled = isEditing() || !state.attributes.length;
  for (const button of exportButtons()) button.disabled = !state.partners.length;
}

export async function loadTable() {
  const { revision, attributes, removed = [], partners, shares, documents, notes } = await api.table();
  Object.assign(state, { revision, attributes, removed, partners, shares, documents, notes });
  closePanel();
  editing = deleting = null;
  renderTable();
}

// ---------- Aktionen ----------
function onInput(e) {
  const { attr, multi, link, i, k } = e.target.dataset;
  if (attr) editing.values[attr] = e.target.value;
  if (attr && state.attributes.some((a) => a.depends_on === Number(attr))) {  // abhängige Felder freigeben oder sperren
    editing.losing = null;
    renderTable();
    $("partner-rows").querySelector(`[data-attr="${attr}"]`).focus();
  }
  if (link) editing.values[link][i][k] = e.target.value;
  if (multi) {
    const box = e.target.closest("details");
    editing.values[multi] = [...box.querySelectorAll("input:checked")].map((c) => c.value);
    box.querySelector("summary").textContent = editing.values[multi].join(", ") || "–";
  }
}

/** Link-Zeile in der Bearbeitung hinzufügen oder entfernen. */
function editLinks({ linkAdd, linkDel, linkAttr }) {
  if (linkAdd) editing.values[linkAdd].push({ label: "", [PAIRS[attribute(Number(linkAdd)).type].key]: "" });
  else editing.values[linkAttr].splice(Number(linkDel), 1);
  renderTable();
  if (linkAdd) [...$("partner-rows").querySelectorAll(`[data-link="${linkAdd}"][data-k="label"]`)].at(-1).focus();
}

function edit(partner) {
  deleting = null;
  closePanel();
  editing = { id: partner?.id ?? null, version: partner?.version, error: null, busy: false,
    values: Object.fromEntries(state.attributes.map((a) => {
      const value = partner?.values[a.id];
      if (a.type === "multi") return [a.id, value ?? []];
      if (PAIRS[a.type]) return [a.id, value?.map((l) => ({ ...l })) ?? [{ label: "", [PAIRS[a.type].key]: "" }]];
      return [a.id, a.type === "date" ? value ?? "" : plain(value, a.type)];
    })) };
  renderTable();
  $("partner-rows").querySelector("tr.editing .input")?.focus();
}

/** Gesperrte Felder vor dem Speichern: Werte von früher bleiben unverändert, alle anderen gehen verloren. */
function lockedValues() {
  const before = state.partners.find((p) => p.id === editing.id);
  const locked = state.attributes.filter(isLocked);
  const kept = locked.filter((a) => before && before.values[a.depends_on] !== true);
  return { kept: Object.fromEntries(kept.map((a) => [a.id, before.values[a.id]])), losing: locked.filter((a) => !kept.includes(a) && draftText(a)) };
}

async function save(confirmed = false) {
  if (editing.busy) return;
  const { kept, losing } = lockedValues();
  if (losing.length && !confirmed) {
    Object.assign(editing, { losing, error: null });
    renderTable();
    $("partner-rows").querySelector('[data-act="back"]').focus();
    return;
  }
  const values = { ...editing.values, ...kept, ...Object.fromEntries(losing.map((a) => [a.id, null])) };  // Entwurf bleibt, falls es scheitert
  editing.losing = null;
  editing.busy = true;
  editing.error = null;
  renderTable();
  try {
    const { id, version } = editing;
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

const actions = {
  edit: (id) => edit(state.partners.find((p) => p.id === id)),
  ask: (id) => { deleting = id; renderTable(); },
  keep: () => { deleting = null; renderTable(); },
  delete: remove,
  group: (id) => { deleting = null; togglePanel(id); renderTable(); },
  save: () => save(),
  lose: () => save(true),
  back: () => { editing.losing = null; renderTable(); },
  cancel: () => { editing = null; renderTable(); },
  reload: () => loadTable().catch(showError),
};

async function exportFile(format) {
  try {
    const { blob, name } = await api.exportFile(format);
    const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(blob), download: name });
    a.click();
    URL.revokeObjectURL(a.href);
  } catch (err) { showError(err); }
}

export function initTable() {
  const body = $("partner-rows");
  body.addEventListener("click", (e) => {
    const links = e.target.closest("[data-link-add], [data-link-del]");
    if (links) editLinks(links.dataset);
    const folded = e.target.closest("[data-fold]");
    if (folded) fold(Number(folded.dataset.fold), folded.closest("tr"));
    const button = e.target.closest("button[data-act]");
    if (button && actions[button.dataset.act]) actions[button.dataset.act](Number(button.dataset.id));
  });
  // Kurz vor dem Ende der Tabelle die nächsten Zeilen holen
  new IntersectionObserver(([end]) => { if (end.isIntersecting) showMore(); }, { rootMargin: "800px" }).observe($("table-more"));
  body.addEventListener("input", onInput);
  body.addEventListener("keydown", (e) => {
    if (!e.target.matches("[data-attr], [data-multi], [data-link]")) return;
    if (e.key === "Enter" && !(e.shiftKey && e.target.matches("textarea"))) { e.preventDefault(); save(); }  // Umschalt+Enter: neue Zeile
    if (e.key === "Escape" && !editing.busy) actions.cancel();
  });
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
  $("partner-add").addEventListener("click", () => edit(null));
  for (const button of exportButtons()) button.addEventListener("click", () => exportFile(button.dataset.export));
}
