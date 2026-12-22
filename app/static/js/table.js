// Tabelle der Geschäftspartner: suchen, sortieren, direkt in der Zeile bearbeiten
import { $, esc, errorHtml, linkHtml } from "./dom.js";
import { api } from "./api.js";
import { state } from "./state.js";
import { clearNotice, showError } from "./notice.js";
import { documentCell } from "./documents.js";
import { closePanel, groupCell, isOpen, onPanelEvent, panelRow, togglePanel } from "./shares.js";

let editing = null;   // { id, version, values, error, busy }, id = null bei neuem Eintrag
let deleting = null;  // ID des Eintrags, für den gerade „Löschen?“ gefragt wird
const unfolded = new Set();  // aufgeklappte Zellen als "Partner-ID:Attribut-ID"
let sort = { id: null, dir: 1 };  // id: ID des Attributs oder "number"

export const isEditing = () => editing !== null;
const isEmpty = (v) => v === null || v === undefined || v === "";

// ---------- Werte anzeigen ----------
export function plain(value, type) {
  if (isEmpty(value)) return "";
  if (type === "boolean") return value ? "Ja" : "Nein";
  if (type === "multi") return value.join(", ");
  if (type === "links") return value.map((l) => l.label).join(", ");
  if (type === "date") { const [y, m, d] = value.split("-"); return `${d}.${m}.${y}`; }
  if (type === "number") return value.toLocaleString("de-DE", { useGrouping: false, maximumFractionDigits: 15 });
  return String(value);
}

function show(value, type) {
  if (isEmpty(value)) return '<span class="null">–</span>';
  if (type === "links") return value.map(linkHtml).join("<br>");
  return esc(plain(value, type));
}

/** Zelle eines Attributs. Lange Texte und mehrere Links sind eingeklappt, damit die Zeilen niedrig bleiben. */
function cell(p, a) {
  const value = p.values[a.id], key = `${p.id}:${a.id}`, open = unfolded.has(key);
  if (a.type === "text" && !isEmpty(value)) {
    return `<td><div class="long${open ? " open" : ""}">${esc(value)}</div><button class="link more" type="button" data-fold="${key}" aria-expanded="${open}" hidden></button></td>`;
  }
  if (a.type === "links" && value?.length > 1) {
    return `<td><details class="links" ${open ? "open" : ""}><summary data-fold="${key}">${value.length} ${esc(a.name)}</summary>${show(value, a.type)}</details></td>`;
  }
  return `<td>${show(value, a.type)}</td>`;
}

/** „mehr“ nur dort anbieten, wo der Text wirklich abgeschnitten ist. Das hängt von der Spaltenbreite ab. */
function markLongTexts() {
  if (!$("table-wrap").offsetWidth) return;  // ausgeblendet: nichts messbar
  const texts = [...$("partner-rows").querySelectorAll(".long")];
  texts.forEach((t) => t.classList.remove("open"));
  const cut = texts.map((t) => t.scrollHeight > t.clientHeight + 1);
  texts.forEach((t, i) => {
    const button = t.nextElementSibling, open = unfolded.has(button.dataset.fold);
    t.classList.toggle("open", open);
    button.hidden = !cut[i];
    button.textContent = open ? "weniger" : "mehr";
    button.setAttribute("aria-expanded", String(open));
  });
}

/** Zelle auf- oder zuklappen. Links klappt der Browser selbst auf (details), hier wird es nur gemerkt. */
function fold(key) {
  if (!unfolded.delete(key)) unfolded.add(key);
  markLongTexts();
}

function changed(p) {
  const when = new Date(p.updated_at).toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit", year: "numeric" });
  return `${when} · ${esc(p.updated_by)}`;
}

// ---------- Zeilen ----------
const columnCount = () => state.attributes.length + 5;  // plus ID, Konzern, Dokumente, Geändert, Aktionen

function viewRow(p) {
  const cells = state.attributes.map((a) => cell(p, a)).join("");
  const off = editing ? "disabled" : "";
  const linked = state.shares.filter((s) => s.parent === p.id || s.child === p.id).length;
  const question = linked ? `Mit ${linked} ${linked === 1 ? "Beteiligung" : "Beteiligungen"} löschen?` : "Löschen?";
  const actions = deleting === p.id
    ? `${question} <button class="primary" type="button" data-act="delete" data-id="${p.id}">Ja</button>
       <button class="ghost" type="button" data-act="keep">Nein</button>`
    : `<button class="secondary" type="button" data-act="edit" data-id="${p.id}" ${off}>Bearbeiten</button>
       <button class="ghost" type="button" data-act="ask" data-id="${p.id}" ${off}>Löschen</button>`;
  return `<tr class="${isOpen(p.id) ? "open" : ""}"><td class="number">${p.number}</td>${cells}<td class="group">${groupCell(p, off)}</td><td class="group">${documentCell(p.id)}</td><td class="changed">${changed(p)}</td><td class="actions">${actions}</td></tr>`
    + (isOpen(p.id) ? panelRow(p, columnCount()) : "");
}

function field(a) {
  const value = editing.values[a.id];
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
  if (a.type === "links") {
    return value.map((l, i) => {
      const part = (k, placeholder) => `<input class="input" data-link="${a.id}" data-i="${i}" data-k="${k}" value="${esc(l[k])}" placeholder="${placeholder}" aria-label="${esc(a.name)} ${i + 1}: ${placeholder}">`;
      return `<div class="link-edit">${part("label", "Bezeichnung")}${part("url", "https://…")}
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
  const row = `<tr class="editing"><td class="number">${number}</td>${cells}<td class="group"></td><td class="group"></td><td class="changed"></td><td class="actions">
    <button class="primary" type="button" data-act="save" ${off}>Speichern</button>
    <button class="ghost" type="button" data-act="cancel" ${off}>Abbrechen</button></td></tr>`;
  if (!editing.error) return row;
  const reload = editing.error.status === 409 || editing.error.status === 404
    ? ' <button class="secondary" type="button" data-act="reload">Verwerfen und neu laden</button>' : "";
  return `${row}<tr class="row-error" role="alert"><td colspan="${columnCount()}">${errorHtml(editing.error.message)}${reload}</td></tr>`;
}

function compare(a, b, attribute) {
  const x = a.values[attribute.id], y = b.values[attribute.id];
  if (isEmpty(x) || isEmpty(y)) return isEmpty(x) - isEmpty(y);  // leere Werte immer ans Ende
  if (typeof x === "number") return sort.dir * (x - y);
  const text = (v) => (attribute.type === "date" ? v : plain(v, attribute.type));  // Datum bleibt JJJJ-MM-TT
  return sort.dir * text(x).localeCompare(text(y), "de", { numeric: true });
}

function visible() {
  const term = $("search").value.trim().toLowerCase();
  const rows = state.partners.filter((p) => p.id === editing?.id || isOpen(p.id) || !term
    || p.number.toLowerCase().includes(term) || state.attributes.some((a) => plain(p.values[a.id], a.type).toLowerCase().includes(term)));
  if (sort.id === "number") return rows.sort((a, b) => sort.dir * (a.id - b.id));
  const by = state.attributes.find((a) => a.id === sort.id);
  return by ? rows.sort((a, b) => compare(a, b, by)) : rows;
}

export function renderTable() {
  const rows = visible();
  const head = (id, title) => {
    const dir = sort.id === id ? sort.dir : 0;
    return `<th aria-sort="${dir ? (dir > 0 ? "ascending" : "descending") : "none"}"><button type="button" data-sort="${id}">${title}${dir ? (dir > 0 ? " ▲" : " ▼") : ""}</button></th>`;
  };
  $("partner-head").innerHTML = `<tr>${head("number", "ID")}${state.attributes.map((a) => head(a.id, `${esc(a.name)}${a.required ? " *" : ""}`)).join("")}<th>Konzern</th><th>Dokumente</th><th>Geändert</th><th class="actions"></th></tr>`;
  $("partner-rows").innerHTML = (editing && editing.id === null ? editRow() : "")
    + rows.map((p) => (p.id === editing?.id ? editRow() : viewRow(p))).join("");
  $("partner-count").textContent = rows.length < state.partners.length ? `${rows.length} von ${state.partners.length}` : state.partners.length;
  const nothing = !rows.length && !editing;
  $("table-wrap").hidden = nothing;
  markLongTexts();
  $("empty").hidden = !nothing;
  $("empty").textContent = !state.attributes.length ? "Es sind keine Attribute festgelegt. Ein Admin kann sie anlegen."
    : state.partners.length ? "Keine Treffer." : "Noch keine Geschäftspartner. Mit „+ Geschäftspartner“ den ersten anlegen.";
  $("partner-add").disabled = isEditing() || !state.attributes.length;
  $("export").disabled = !state.partners.length;
}

export async function loadTable() {
  const { revision, attributes, removed = [], partners, shares, documents } = await api.table();
  Object.assign(state, { revision, attributes, removed, partners, shares, documents });
  closePanel();
  editing = deleting = null;
  renderTable();
}

// ---------- Aktionen ----------
function onInput(e) {
  const { attr, multi, link, i, k } = e.target.dataset;
  if (attr) editing.values[attr] = e.target.value;
  if (link) editing.values[link][i][k] = e.target.value;
  if (multi) {
    const box = e.target.closest("details");
    editing.values[multi] = [...box.querySelectorAll("input:checked")].map((c) => c.value);
    box.querySelector("summary").textContent = editing.values[multi].join(", ") || "–";
  }
}

/** Link-Zeile in der Bearbeitung hinzufügen oder entfernen. */
function editLinks({ linkAdd, linkDel, linkAttr }) {
  if (linkAdd) editing.values[linkAdd].push({ label: "", url: "" });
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
      if (a.type === "links") return [a.id, value?.map((l) => ({ ...l })) ?? [{ label: "", url: "" }]];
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
    const links = e.target.closest("[data-link-add], [data-link-del]");
    if (links) editLinks(links.dataset);
    const folded = e.target.closest("[data-fold]");
    if (folded) fold(folded.dataset.fold);
    const button = e.target.closest("button[data-act]");
    if (button && actions[button.dataset.act]) actions[button.dataset.act](Number(button.dataset.id));
  });
  // Andere Breite oder gerade erst sichtbar: neu prüfen, was abgeschnitten ist
  new ResizeObserver(markLongTexts).observe($("table-wrap"));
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
    const id = button.dataset.sort === "number" ? "number" : Number(button.dataset.sort);
    sort = { id, dir: sort.id === id ? -sort.dir : 1 };
    renderTable();
  });
  $("search").addEventListener("input", renderTable);
  $("partner-add").addEventListener("click", () => edit(null));
  $("export").addEventListener("click", exportExcel);
}
