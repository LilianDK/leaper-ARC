// Themen des Radars verwalten (nur Admin): Liste bearbeiten und als Ganzes speichern
import { $, esc, errorHtml } from "./dom.js";
import { api } from "./api.js";

const FEWEST = 3, MOST = 12;  // wie in models.py

let draft = [];
let revision = 0;

function row(t, i) {
  const n = i + 1;
  return `<div class="topic-row">
    <input class="input" data-i="${i}" data-k="name" value="${esc(t.name)}" maxlength="40" placeholder="Thema" aria-label="Name von Thema ${n}">
    <input class="input" data-i="${i}" data-k="text" value="${esc(t.text)}" placeholder="Stichwörter, mit Komma getrennt" aria-label="Stichwörter von Thema ${n}">
    <button class="icon" type="button" data-remove="${i}" ${draft.length <= FEWEST ? "disabled" : ""} title="Entfernen" aria-label="Thema ${n} entfernen">✕</button></div>`;
}

function render() {
  $("topic-list").innerHTML = draft.map(row).join("");
  $("topic-add").disabled = draft.length >= MOST;
}

function reset(radar) {
  revision = radar.revision;
  draft = radar.topics.map(({ id, name, words }) => ({ id, name, text: words.join(", ") }));
  $("topic-msg").textContent = "";
  render();
}

/** current liefert den geladenen Radar, saved bekommt ihn nach dem Speichern neu. */
export function initTopics(current, saved) {
  const box = $("topic-box");
  box.addEventListener("toggle", () => { if (box.open) reset(current()); });
  $("topic-list").addEventListener("input", (e) => { draft[e.target.dataset.i][e.target.dataset.k] = e.target.value; });
  $("topic-list").addEventListener("click", (e) => {
    const button = e.target.closest("[data-remove]");
    if (button) { draft.splice(Number(button.dataset.remove), 1); render(); }
  });
  $("topic-add").addEventListener("click", () => {
    draft.push({ id: null, name: "", text: "" });
    render();
    $("topic-list").lastElementChild.querySelector("input").focus();
  });
  $("topic-cancel").addEventListener("click", () => { box.open = false; });
  $("topic-save").addEventListener("click", async () => {
    if (draft.some((t) => !t.name.trim())) { $("topic-msg").innerHTML = errorHtml("Bitte jedem Thema einen Namen geben."); return; }
    $("topic-save").disabled = true;
    try {
      saved(await api.saveTopics(revision, draft.map(({ id, name, text }) => ({ id, name, words: text.split(",") }))));
      box.open = false;
    } catch (err) {
      $("topic-msg").innerHTML = errorHtml(err.message);
    } finally {
      $("topic-save").disabled = false;
    }
  });
}
