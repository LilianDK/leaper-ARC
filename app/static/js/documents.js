// Dokumentenablage mit Ablaufdatum: Links und Pfade, dazu die bis 1.3.0 hochgeladenen Dateien
import { $, copyText, esc, errorHtml, linkHtml } from "./dom.js";
import { api } from "./api.js";
import { state } from "./state.js";
import { label, numberOf, partnerOptions } from "./shares.js";

const KINDS = { nda: "NDA", cooperation: "Kooperationsvertrag", other: "Sonstiges" };
const WARN_DAYS = 90;  // so viele Tage vor dem Ablauf wird gewarnt

let filter = null;     // nur Dokumente dieses Partners zeigen
let deleting = null;   // Dokument, für das gerade „Löschen?“ gefragt wird
let onChange = () => {};

// ---------- Ablauf ----------
const german = (iso) => iso.split("-").reverse().join(".");

/** Tage bis zum Ablauf. Am Ablauftag selbst gilt der Vertrag noch (0). */
function daysLeft(d) {
  const now = new Date();
  return Math.round((Date.parse(d.valid_until) - Date.UTC(now.getFullYear(), now.getMonth(), now.getDate())) / 864e5);
}

/** Unbefristet oder noch nicht abgelaufen. */
export const isValid = (d) => !d.valid_until || daysLeft(d) >= 0;

function expiry(d) {
  if (!d.valid_until) return { level: "ok", text: "unbefristet" };
  const days = daysLeft(d);
  if (days < 0) return { level: "expired", text: "abgelaufen" };
  if (days <= WARN_DAYS) return { level: "soon", text: days === 0 ? "läuft heute ab" : `noch ${days} ${days === 1 ? "Tag" : "Tage"}` };
  return { level: "ok", text: "gültig" };
}

const badge = (d) => { const { level, text } = expiry(d); return `<span class="expiry ${level}">${text}</span>`; };
const byExpiry = (a, b) => (a.valid_until ?? "9999").localeCompare(b.valid_until ?? "9999");  // unbefristete ans Ende

// ---------- Spalte in der Partnertabelle ----------
export function documentCell(partnerId) {
  const own = state.documents.filter((d) => d.partner_id === partnerId).sort(byExpiry);
  const lines = own.map((d) => `${KINDS[d.kind]}${d.valid_until ? ` bis ${german(d.valid_until)}` : ""}${expiry(d).level === "ok" ? "" : ` ${badge(d)}`}`);
  return `<button class="link" type="button" data-documents="${partnerId}">${lines.map((t) => `<span class="line">${t}</span>`).join("") || "Hinzufügen"}</button>`;
}

// ---------- Ansicht „Dokumente“ ----------
const size = (bytes) => (bytes < 1e6 ? `${Math.max(1, Math.round(bytes / 1e3))} KB` : `${(bytes / 1e6).toLocaleString("de-DE", { maximumFractionDigits: 1 })} MB`);

/** Link, Pfad oder hochgeladene Datei. Pfade öffnet der Browser nicht aus einer Webseite, deshalb zum Kopieren. */
function source(d) {
  if (!d.url) return `<a href="api/documents/${d.id}/file" target="_blank" rel="noopener">${esc(d.filename)}</a> <span class="share-info">${size(d.size)}</span>`;
  if (/^https?:/i.test(d.url)) return linkHtml({ label: d.filename, url: d.url });
  return `${esc(d.filename)} <button class="link" type="button" data-copy="${d.id}">Pfad kopieren</button><div class="path">${esc(d.url)}</div>`;
}

function row(d) {
  const kinds = Object.entries(KINDS).map(([k, text]) => `<option value="${k}" ${k === d.kind ? "selected" : ""}>${text}</option>`).join("");
  const actions = deleting === d.id
    ? `Endgültig löschen? <button class="primary" type="button" data-delete="${d.id}">Ja</button> <button class="ghost" type="button" data-keep>Nein</button>`
    : `<button class="ghost" type="button" data-ask="${d.id}">Löschen</button>`;
  return `<tr>
    <td title="${numberOf(d.partner_id)}">${esc(label(d.partner_id))}</td>
    <td><select class="input" data-doc="${d.id}" data-k="kind" aria-label="Art von ${esc(d.filename)}">${kinds}</select></td>
    <td>${source(d)}</td>
    <td><input class="input" type="date" data-doc="${d.id}" data-k="valid_until" value="${d.valid_until ?? ""}" aria-label="Ablaufdatum von ${esc(d.filename)}"></td>
    <td>${badge(d)}</td>
    <td class="changed">${new Date(d.uploaded_at).toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit", year: "numeric" })} · ${esc(d.uploaded_by)}</td>
    <td class="actions">${actions}</td></tr>`;
}

export function renderDocuments() {
  if (!state.partners.some((p) => p.id === filter)) filter = null;
  const options = partnerOptions(state.partners);
  $("doc-filter").innerHTML = `<option value="">Alle Geschäftspartner</option>${options}`;
  $("doc-partner").innerHTML = `<option value="">Geschäftspartner wählen</option>${options}`;
  $("doc-filter").value = $("doc-partner").value = filter ?? "";
  const rows = state.documents.filter((d) => filter === null || d.partner_id === filter).sort(byExpiry);
  $("doc-rows").innerHTML = rows.map(row).join("");
  $("doc-table").hidden = !rows.length;
  $("doc-empty").hidden = rows.length > 0;
  $("doc-count").textContent = rows.length;
  renderDue();
}

/** Zähler am Umschalter: abgelaufene und bald ablaufende Dokumente. */
export function renderDue() {
  const due = state.documents.filter((d) => expiry(d).level !== "ok").length;
  $("doc-due").hidden = !due;
  $("doc-due").textContent = due;
  $("doc-due").title = `${due} abgelaufen oder in den nächsten ${WARN_DAYS} Tagen fällig`;
}

export function filterDocuments(partnerId) { filter = partnerId; deleting = null; $("doc-msg").textContent = ""; renderDocuments(); }

async function run(action) {
  $("doc-msg").textContent = "";
  try {
    await action();
  } catch (err) {
    $("doc-msg").innerHTML = errorHtml(err.message);
  }
  deleting = null;
  renderDocuments();
  onChange();
}

/** changed läuft nach jeder Änderung, damit auch die Partnertabelle neu gezeichnet wird. */
export function initDocuments(changed) {
  onChange = changed;
  $("doc-kind").innerHTML = Object.entries(KINDS).map(([k, text]) => `<option value="${k}">${text}</option>`).join("");
  $("doc-filter").addEventListener("change", (e) => filterDocuments(Number(e.target.value) || null));
  $("doc-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const form = e.target, data = new FormData(form), button = form.querySelector("button");
    if (!data.get("valid_until")) data.delete("valid_until");
    button.disabled = true;
    await run(async () => {
      const saved = await api.createDocument({ ...Object.fromEntries(data), partner_id: Number(data.get("partner_id")) });
      state.documents = [...state.documents, saved];
      form.reset();
    });
    button.disabled = false;
  });
  $("doc-rows").addEventListener("change", (e) => {
    const { doc, k } = e.target.dataset;
    if (!doc) return;
    const next = { ...state.documents.find((d) => d.id === Number(doc)), [k]: e.target.value || null };
    run(async () => {
      const saved = await api.updateDocument(next.id, next.kind, next.valid_until);
      state.documents = state.documents.map((d) => (d.id === saved.id ? saved : d));
    });
  });
  $("doc-rows").addEventListener("click", (e) => {
    const button = e.target.closest("button");
    if (!button) return;
    if (button.dataset.copy) {
      copyText(state.documents.find((d) => d.id === Number(button.dataset.copy)).url)
        .then((done) => { button.textContent = done ? "Kopiert" : "Bitte von Hand kopieren"; });
    }
    if (button.dataset.ask) { deleting = Number(button.dataset.ask); renderDocuments(); }
    if (button.dataset.keep !== undefined) { deleting = null; renderDocuments(); }
    if (button.dataset.delete) {
      const id = Number(button.dataset.delete);
      run(async () => { await api.deleteDocument(id); state.documents = state.documents.filter((d) => d.id !== id); });
    }
  });
}
