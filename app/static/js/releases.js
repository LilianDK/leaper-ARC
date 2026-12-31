// Release Notes: Info-Symbol in der Kopfzeile öffnet ein Fenster. Lesen dürfen alle, pflegen nur Admins.
import { $, esc, errorHtml } from "./dom.js";
import { api } from "./api.js";
import { dateText, today } from "./format.js";

let info = null;      // { version, build }
let admin = false;
let releases = [];
let editing = null;   // { id, revision, title, released_on, text }, id = null bei neuem Eintrag
let deleting = null;  // ID des Eintrags, für den gerade „Löschen?“ gefragt wird
let error = "";
let busy = false;

function form() {
  return `<form class="release-form" data-release-form>
    <input class="input" name="title" required maxlength="100" value="${esc(editing.title)}" placeholder="Version" aria-label="Version oder Titel">
    <input class="input" name="released_on" type="date" required value="${esc(editing.released_on)}" aria-label="Datum">
    <textarea class="input" name="text" required maxlength="10000" rows="7" placeholder="Was ist neu?" aria-label="Text">${esc(editing.text)}</textarea>
    <div class="release-buttons"><button class="primary" type="submit" ${busy ? "disabled" : ""}>Speichern</button>
      <button class="ghost" type="button" data-release="cancel">Abbrechen</button></div>
  </form>`;
}

function entry(r) {
  if (editing?.id === r.id) return form();
  const actions = !admin || editing ? "" : deleting === r.id
    ? `Löschen? <button class="primary" type="button" data-release="delete" data-id="${r.id}">Ja</button> <button class="ghost" type="button" data-release="keep">Nein</button>`
    : `<button class="link" type="button" data-release="edit" data-id="${r.id}">Bearbeiten</button> <button class="link" type="button" data-release="ask" data-id="${r.id}">Löschen</button>`;
  return `<article class="release"><header><h3>${esc(r.title)}</h3><time datetime="${r.released_on}">${dateText(r.released_on)}</time><span class="release-actions">${actions}</span></header>
    <p translate="no">${esc((Lang.current === "en" && r.text_en) || r.text)}</p></article>`;
}

function render() {
  $("release-list").innerHTML = (editing && editing.id === null ? form() : "") + releases.map(entry).join("")
    || `<p class="hint">Noch keine Release Notes.${admin ? " Mit „+ Eintrag“ den ersten anlegen." : ""}</p>`;
  $("release-add").hidden = !admin || editing !== null;
  $("release-msg").innerHTML = error ? errorHtml(error) : "";
}

/** Aufruf ausführen und die Liste neu holen. Bei einem Fehler bleiben die Eingaben stehen. */
async function run(action) {
  if (busy) return;
  busy = true;
  error = "";
  render();
  try {
    await action();
    editing = deleting = null;
    releases = await api.releases();
  } catch (err) {
    error = err.message;
  } finally {
    busy = false;
  }
  render();
}

const actions = {
  edit: (id) => { deleting = null; editing = { ...releases.find((r) => r.id === id) }; },
  cancel: () => { editing = null; error = ""; },
  ask: (id) => { deleting = id; },
  keep: () => { deleting = null; },
};

function onClick(e) {
  const { release, id } = e.target.closest("[data-release]")?.dataset ?? {};
  if (release === "delete") {
    const r = releases.find((x) => x.id === Number(id));
    run(() => api.deleteRelease(r.id, r.revision));
  } else if (release) {
    actions[release](Number(id));
    render();
    $("release-list").querySelector("[name=text]")?.focus();
  }
}

/** Erst nach der Anmeldung aufrufen, vorher bleibt das Symbol ausgeblendet. */
export function initReleases(appInfo, isAdmin) {
  info = appInfo;
  admin = isAdmin;
  const dialog = $("releases");
  $("release-build").textContent = `Version ${info.version}${info.build ? ` · ${info.build}` : ""}`;
  $("release-open").hidden = false;
  $("release-open").addEventListener("click", () => {
    dialog.showModal();
    if (!editing) run(async () => {});
  });
  document.addEventListener("lang:change", render);
  $("release-close").addEventListener("click", () => dialog.close());
  $("release-add").addEventListener("click", () => {
    deleting = null;
    editing = { id: null, title: info.version, released_on: today(), text: "" };
    render();
    $("release-list").querySelector("[name=text]").focus();
  });
  const list = $("release-list");
  list.addEventListener("click", onClick);
  list.addEventListener("input", (e) => { editing[e.target.name] = e.target.value; });
  list.addEventListener("submit", (e) => {
    e.preventDefault();
    const { id, revision, title, released_on, text } = editing;
    run(() => (id === null ? api.createRelease({ title, released_on, text }) : api.updateRelease(id, { revision, title, released_on, text })));
  });
}
