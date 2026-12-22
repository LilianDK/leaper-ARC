// Notizen: ein eigenes Fenster mit Zetteln je Geschäftspartner. Datum und Autor setzt das Backend.
import { $, esc, errorHtml } from "./dom.js";
import { api } from "./api.js";
import { state } from "./state.js";
import { label, numberOf } from "./shares.js";

let partnerId = null;
let everywhere = false;     // Zettel aller Geschäftspartner zeigen
let editing = null;         // { id, revision, text }
let deleting = null;        // ID des Zettels, für den gerade „Löschen?“ gefragt wird
let error = "";
let busy = false;
let onChange = () => {};
const drafts = new Map();   // angefangene neue Notizen je Partner, überstehen das Schließen des Fensters

const german = (iso) => new Date(iso).toLocaleString("de-DE", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" });
/** Autor und Datum. Aus einem früheren Textfeld übernommene Notizen haben beides nicht. */
const origin = (n) => (n.created_at ? `${n.author} · ${german(n.created_at)}` : "Übernommen, ohne Datum und Autor");
const mayChange = (n) => state.me.admin || (n.author !== "" && n.author === state.me.name);

export const notesOf = (id) => state.notes.filter((n) => n.partner_id === id);
export const noteMatches = (n, term) => n.text.toLowerCase().includes(term) || origin(n).toLowerCase().includes(term);

// ---------- Spalte in der Partnertabelle ----------
export function noteCell(id) {
  const count = notesOf(id).length;
  return `<button class="link" type="button" data-notes="${id}" aria-haspopup="dialog">${count ? `${count} ${count === 1 ? "Notiz" : "Notizen"}` : "Hinzufügen"}</button>`;
}

// ---------- Fenster ----------
function form(text, isNew) {
  return `<form class="note note-form" data-note-form="${isNew ? "new" : "edit"}">
    <textarea name="text" required maxlength="5000" rows="5" placeholder="Neue Notiz" aria-label="${isNew ? "Neue Notiz" : "Notiz bearbeiten"}">${esc(text)}</textarea>
    <footer><button class="primary" type="submit" ${busy ? "disabled" : ""}>${isNew ? "Anheften" : "Speichern"}</button>
      ${isNew ? "" : '<button class="ghost" type="button" data-note="cancel">Abbrechen</button>'}</footer></form>`;
}

function note(n) {
  if (editing?.id === n.id) return form(editing.text, false);
  const actions = !mayChange(n) || editing ? "" : deleting === n.id
    ? `Löschen? <button class="primary" type="button" data-note="delete" data-id="${n.id}">Ja</button> <button class="ghost" type="button" data-note="keep">Nein</button>`
    : `<button class="link" type="button" data-note="edit" data-id="${n.id}">Bearbeiten</button> <button class="link" type="button" data-note="ask" data-id="${n.id}">Löschen</button>`;
  return `<article class="note">${everywhere ? `<button class="link note-partner" type="button" data-note="goto" data-id="${n.partner_id}">${esc(label(n.partner_id))}</button>` : ""}
    <p>${esc(n.text)}</p>
    <footer><span>${esc(origin(n))}${n.updated_at ? `<br>geändert von ${esc(n.updated_by)} · ${german(n.updated_at)}` : ""}</span><span>${actions}</span></footer></article>`;
}

function render() {
  const term = $("note-search").value.trim().toLowerCase();
  const all = everywhere ? state.notes : notesOf(partnerId);
  // Neueste zuerst. Der Zettel in Bearbeitung bleibt auch dann stehen, wenn er nicht zur Suche passt
  const found = all.filter((n) => !term || n.id === editing?.id || noteMatches(n, term)).sort((a, b) => b.id - a.id);
  $("note-title").textContent = everywhere ? "Notizen aller Geschäftspartner" : `Notizen zu ${label(partnerId)}`;
  $("note-title").title = everywhere ? "" : numberOf(partnerId);
  $("note-count").textContent = found.length < all.length ? `${found.length} von ${all.length}` : `${all.length}`;
  $("note-list").innerHTML = (everywhere ? "" : form(drafts.get(partnerId) ?? "", true)) + found.map(note).join("");
  $("note-empty").hidden = found.length > 0;
  $("note-empty").textContent = all.length ? "Keine Treffer." : "Noch keine Notizen.";
  $("note-msg").innerHTML = error ? errorHtml(error) : "";
}

/** Bei einem Fehler bleiben die Eingaben stehen. */
async function run(action) {
  if (busy) return;
  busy = true;
  error = "";
  render();
  try {
    await action();
    editing = deleting = null;
  } catch (err) {
    error = err.message;
  } finally {
    busy = false;
  }
  render();
  onChange();
}

const actions = {
  edit: (id) => { const { revision, text } = state.notes.find((n) => n.id === id); deleting = null; editing = { id, revision, text }; },
  cancel: () => { editing = null; error = ""; },
  ask: (id) => { deleting = id; },
  keep: () => { deleting = null; },
  goto: (id) => { show(id); },
};

function show(id) {
  partnerId = id;
  everywhere = $("note-all").checked = false;
  $("note-search").value = "";
  editing = deleting = null;
  error = "";
}

function onClick(e) {
  const button = e.target.closest("[data-note]");
  if (!button) return;
  const id = Number(button.dataset.id);
  if (button.dataset.note === "delete") {
    const { revision } = state.notes.find((n) => n.id === id);
    run(async () => { await api.deleteNote(id, revision); state.notes = state.notes.filter((n) => n.id !== id); });
    return;
  }
  actions[button.dataset.note](id);
  render();
  $("note-list").querySelector('[data-note-form="edit"] textarea')?.focus();
}

function onSubmit(e) {
  e.preventDefault();
  if (e.target.dataset.noteForm === "edit") {
    const { id, revision, text } = editing;
    run(async () => { const saved = await api.updateNote(id, revision, text); state.notes = state.notes.map((n) => (n.id === id ? saved : n)); });
    return;
  }
  const id = partnerId;
  run(async () => { const saved = await api.createNote(id, drafts.get(id) ?? ""); state.notes = [...state.notes, saved]; drafts.delete(id); });
}

/** changed läuft nach jeder Änderung, damit auch die Partnertabelle neu gezeichnet wird. */
export function initNotes(changed) {
  onChange = changed;
  const dialog = $("notes"), list = $("note-list");
  $("partner-rows").addEventListener("click", (e) => {
    const button = e.target.closest("[data-notes]");
    if (!button) return;
    show(Number(button.dataset.notes));
    render();
    dialog.showModal();
  });
  $("note-close").addEventListener("click", () => dialog.close());
  $("note-search").addEventListener("input", render);
  $("note-all").addEventListener("change", (e) => { everywhere = e.target.checked; editing = deleting = null; render(); });
  list.addEventListener("click", onClick);
  list.addEventListener("submit", onSubmit);
  list.addEventListener("input", (e) => {
    if (e.target.form.dataset.noteForm === "edit") editing.text = e.target.value;
    else drafts.set(partnerId, e.target.value);
  });
}
