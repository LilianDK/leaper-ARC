// Attribute verwalten (nur Admin): Liste bearbeiten und als Ganzes speichern
import { $, esc, errorHtml } from "./dom.js";
import { api } from "./api.js";
import { state, TYPES } from "./state.js";
import { onOpen, setOpen } from "./accordion.js";
import { loadTable } from "./table.js";
import { isEditing } from "./table-edit.js";
import { refreshView } from "./views.js";

let draft = [];    // Bearbeitungsstand, wird erst beim Speichern übernommen
let removed = [];  // entfernte Attribute im Bearbeitungsstand
let revision = 0;

const hasOptions = (type) => type === "select" || type === "multi";

/** Auswahl des Ja/Nein-Attributs, das auf „Ja“ stehen muss. Neue Attribute stehen erst nach dem Speichern bereit. */
function dependency(a, i) {
  const switches = draft.filter((x) => x.type === "boolean" && x.id !== null);
  if (a.type === "boolean" || !switches.some((x) => x.id === a.depends_on)) a.depends_on = null;
  if (a.type === "boolean" || !switches.length) return '<span class="attr-depends"></span>';
  return `<select class="input attr-depends" data-i="${i}" data-k="depends_on" aria-label="Attribut ${i + 1} nur ausfüllbar bei Ja in">
    <option value="">immer</option>${switches.map((x) => `<option value="${x.id}" ${x.id === a.depends_on ? "selected" : ""}>nur bei ${esc(x.name)} = Ja</option>`).join("")}</select>`;
}

function attrRow(a, i) {
  const n = i + 1;
  const options = Object.entries(TYPES).map(([k, label]) => `<option value="${k}" ${a.type === k ? "selected" : ""}>${label}</option>`).join("");
  return `
    <div class="attr-row">
      <span class="attr-num mono">${n}</span>
      <input class="input" data-i="${i}" data-k="name" value="${esc(a.name)}" maxlength="100" placeholder="z. B. Kundennummer" aria-label="Name von Attribut ${n}">
      <select class="input" data-i="${i}" data-k="type" aria-label="Typ von Attribut ${n}">${options}</select>
      <label class="attr-required"><input type="checkbox" data-i="${i}" data-k="required" ${a.required ? "checked" : ""}> Pflichtfeld</label>
      ${hasOptions(a.type)
        ? `<input class="input attr-options" data-i="${i}" data-k="optionsText" value="${esc(a.optionsText)}" placeholder="Werte mit Semikolon trennen" aria-label="Auswahlwerte von Attribut ${n}">`
        : '<span class="attr-options"></span>'}
      ${dependency(a, i)}
      <span class="attr-actions">
        <button class="icon" type="button" data-move="-1" data-at="${i}" ${i === 0 ? "disabled" : ""} title="Nach vorn" aria-label="Attribut ${n} nach vorn">↑</button>
        <button class="icon" type="button" data-move="1" data-at="${i}" ${i === draft.length - 1 ? "disabled" : ""} title="Nach hinten" aria-label="Attribut ${n} nach hinten">↓</button>
        <button class="icon" type="button" data-del="${i}" title="Entfernen" aria-label="Attribut ${n} entfernen">✕</button>
      </span>
    </div>`;
}

function render() {
  $("attr-list").innerHTML = draft.length
    ? `<div class="attr-row attr-head label"><span>#</span><span>Name</span><span>Typ</span><span>Pflicht</span><span>Auswahlwerte</span><span>Ausfüllbar</span><span></span></div>`
      + draft.map(attrRow).join("")
    : '<p class="hint">Keine Attribute. Lege mit „+ Attribut hinzufügen“ das erste an.</p>';
  $("attr-removed").hidden = !removed.length;
  $("attr-removed").innerHTML = `Entfernte Attribute:<ul>${removed.map((a, i) =>
    `<li>${esc(a.name)} <button class="secondary" type="button" data-restore="${i}">Wiederherstellen</button></li>`).join("")}</ul>`;
}

const toDraft = (a) => ({ ...a, optionsText: a.options.join("; ") });

function open() {
  revision = state.revision;
  draft = state.attributes.map(toDraft);
  removed = state.removed.map(toDraft);
  $("attr-msg").textContent = "";
  render();
}

function add() {
  draft.push({ id: null, name: "", type: "text", required: false, optionsText: "", depends_on: null });
  render();
  [...$("attr-list").querySelectorAll('input[data-k="name"]')].at(-1).focus();
}

function onClick(e) {
  const button = e.target.closest("button");
  if (!button) return;
  const { del, move, at, restore } = button.dataset;
  if (del !== undefined) {
    const [a] = draft.splice(+del, 1);
    if (a.id !== null) removed.push(a);
  } else if (move !== undefined) {
    const [a] = draft.splice(+at, 1);
    draft.splice(+at + +move, 0, a);
  } else if (restore !== undefined) {
    draft.push(...removed.splice(+restore, 1));
  } else return;
  render();
}

async function save() {
  if (isEditing()) {
    $("attr-msg").innerHTML = errorHtml("Bitte zuerst die offene Zeile in der Tabelle speichern oder abbrechen.");
    return;
  }
  if (draft.some((a) => !a.name.trim())) {
    $("attr-msg").innerHTML = errorHtml("Bitte jedem Attribut einen Namen geben.");
    return;
  }
  $("attr-save").disabled = true;
  try {
    await api.saveAttributes(revision, draft.map(({ id, name, type, required, optionsText, depends_on }) =>
      ({ id, name, type, required, depends_on, options: hasOptions(type) ? optionsText.split(";") : [] })));
    await loadTable();
    renderAttributeCount();
    refreshView();
    setOpen("attributes", false);
  } catch (err) {
    $("attr-msg").innerHTML = errorHtml(err.message);
  } finally {
    $("attr-save").disabled = false;
  }
}

export function renderAttributeCount() { $("attr-count").textContent = state.attributes.length; }

export function initAttributes() {
  const list = $("attr-list");
  list.addEventListener("input", (e) => {
    const { i, k } = e.target.dataset;
    if (k === "depends_on") draft[i][k] = Number(e.target.value) || null;
    else if (i !== undefined) draft[i][k] = e.target.type === "checkbox" ? e.target.checked : e.target.value;
  });
  list.addEventListener("change", (e) => { if (e.target.dataset.k === "type") render(); });  // Auswahlwerte ein-/ausblenden
  list.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && e.target.dataset.k === "name") { e.preventDefault(); add(); }
  });
  list.addEventListener("click", onClick);
  $("attr-removed").addEventListener("click", onClick);
  $("attr-add").addEventListener("click", add);
  $("attr-save").addEventListener("click", save);
  $("attr-cancel").addEventListener("click", () => setOpen("attributes", false));
  onOpen("attributes", open);
}
