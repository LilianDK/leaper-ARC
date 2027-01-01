// Bearbeiten in der Zeile oder im Fenster (partner-window.js): Felder je Attributtyp, abhängige Felder, Speichern
import { $, esc, errorHtml } from "./dom.js";
import { api } from "./api.js";
import { attributeOf, columnCount, PAIRS, state } from "./state.js";
import { plain } from "./format.js";
import { clearNotice, showError } from "./notice.js";
import { tierHtml } from "./tiers.js";

let editing = null;  // { id, version, values, error, busy, losing, root }, id = null bei neuem Eintrag, root: Element mit den Feldern
let changed = () => {};

export const isEditing = () => editing !== null;
export const isEditingNew = () => editing !== null && editing.id === null;
/** Ist die Zeile dieses Eintrags in Bearbeitung? */
export const isEdited = (id) => editing?.id === id && !isEditingIn($("partner-fields"));
export const isEditingIn = (root) => editing?.root === root;
export const isSaving = () => Boolean(editing?.busy);
/** Bearbeitung verwerfen. */
export function stopEdit() { editing = null; }

// ---------- Felder ----------
/** Gesperrt, solange das Ja/Nein-Attribut, von dem a abhängt, nicht auf „Ja“ steht. */
const isLocked = (a) => Boolean(a.depends_on) && editing.values[a.depends_on] !== "Ja";
/** Wert in der Bearbeitung als Text, "" wenn leer. */
const draftText = (a) => [editing.values[a.id]].flat().map((v) => (typeof v === "object" ? v.label || v.url || v.email : v)).filter(Boolean).join(", ");

function field(a) {
  const value = editing.values[a.id];
  if (isLocked(a)) return `<div class="locked">${esc(draftText(a)) || "–"}<small>Nur bei „${esc(attributeOf(a.depends_on).name)}“ = Ja</small></div>`;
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

/** Alle Felder für das Fenster. block(attribut, html) setzt Überschrift und Rahmen. */
export const editFields = (block) => state.attributes.map((a) => block(a, field(a))).join("");

/** Zeile in Bearbeitung, darunter eine Meldung oder Rückfrage. */
export function editRow(tier) {
  const cells = state.attributes.map((a) => `<td>${field(a)}</td>`).join("");
  const off = editing.busy ? "disabled" : "";
  const number = state.partners.find((p) => p.id === editing.id)?.number ?? '<span title="Wird beim Speichern vergeben">neu</span>';
  const row = `<tr class="editing"><td class="number">${number}</td><td>${tier ? tierHtml(tier) : ""}</td>${cells}
    <td class="group"></td><td class="group"></td><td class="group"></td><td class="changed"></td><td class="actions">
    <button class="primary" type="button" data-act="save" ${off}>Speichern</button>
    <button class="ghost" type="button" data-act="cancel" ${off}>Abbrechen</button></td></tr>`;
  const text = editMessage();
  return row + (text && `<tr class="row-error" role="alert"><td colspan="${columnCount()}"><div>${text}</div></td></tr>`);
}

/** Rückfrage, wenn beim Speichern Werte verloren gehen, oder die Fehlermeldung des Backends. */
export function editMessage() {
  const { losing, error } = editing;
  if (losing) {
    return errorHtml(`„${attributeOf(losing[0].depends_on).name}“ steht nicht auf Ja. Beim Speichern wird entfernt: ${losing.map((a) => `${a.name} (${draftText(a)})`).join("; ")}.`)
      + ` <button class="primary" type="button" data-act="lose">Entfernen und speichern</button> <button class="secondary" type="button" data-act="back">Zurück</button>`;
  }
  if (!error) return "";
  return errorHtml(error.message) + (error.status === 409 || error.status === 404
    ? ' <button class="secondary" type="button" data-act="reload">Verwerfen und neu laden</button>' : "");
}

// ---------- Aktionen ----------
function onInput(e) {
  const { attr, multi, link, i, k } = e.target.dataset;
  if (attr) editing.values[attr] = e.target.value;
  if (attr && state.attributes.some((a) => a.depends_on === Number(attr))) {  // abhängige Felder freigeben oder sperren
    editing.losing = null;
    changed();
    editing.root.querySelector(`[data-attr="${attr}"]`).focus();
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
  if (linkAdd) editing.values[linkAdd].push({ label: "", [PAIRS[attributeOf(Number(linkAdd)).type].key]: "" });
  else editing.values[linkAttr].splice(Number(linkDel), 1);
  changed();
  if (linkAdd) [...editing.root.querySelectorAll(`[data-link="${linkAdd}"][data-k="label"]`)].at(-1).focus();
}

/** Zum Bearbeiten öffnen, ohne partner für einen neuen Eintrag. root: Tabelle oder Fenster */
export function startEdit(partner, root = $("partner-rows")) {
  editing = { root, id: partner?.id ?? null, version: partner?.version, error: null, busy: false,
    values: Object.fromEntries(state.attributes.map((a) => {
      const value = partner?.values[a.id];
      if (a.type === "multi") return [a.id, value ?? []];
      if (PAIRS[a.type]) return [a.id, value?.map((l) => ({ ...l })) ?? [{ label: "", [PAIRS[a.type].key]: "" }]];
      return [a.id, a.type === "date" ? value ?? "" : plain(value, a.type)];
    })) };
  changed();
  (root.querySelector("tr.editing .input") ?? root.querySelector(".input"))?.focus();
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
    changed();
    document.querySelector('[data-act="back"]').focus();
    return;
  }
  const values = { ...editing.values, ...kept, ...Object.fromEntries(losing.map((a) => [a.id, null])) };  // Entwurf bleibt, falls es scheitert
  editing.losing = null;
  editing.busy = true;
  editing.error = null;
  changed();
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
  changed();
}

function onKeydown(e) {
  if (!e.target.matches("[data-attr], [data-multi], [data-link]")) return;
  if (e.key === "Enter" && !(e.shiftKey && e.target.matches("textarea"))) { e.preventDefault(); save(); }  // Umschalt+Enter: neue Zeile
  if (e.key === "Escape") { e.preventDefault(); if (!editing.busy) actions.cancel(); }
}

/** Knöpfe der Zeile, dazu die Rückfrage darunter. */
export const actions = {
  save: () => save(),
  lose: () => save(true),
  back: () => { editing.losing = null; changed(); },
  cancel: () => { stopEdit(); changed(); },
};

/** render zeichnet Tabelle und Fenster neu. */
export function initEditing(render) {
  changed = render;
  for (const root of [$("partner-rows"), $("partner-fields")]) {
    root.addEventListener("click", (e) => {
      const button = e.target.closest("[data-link-add], [data-link-del]");
      if (button) editLinks(button.dataset);
    });
    root.addEventListener("input", onInput);
    root.addEventListener("keydown", onKeydown);
  }
}
