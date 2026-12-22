// Dokumentenablage mit Ablaufdatum: NDAs als Link, Kooperationsverträge und Sonstiges als Datei
import { $, esc, errorHtml, linkHtml } from "./dom.js";
import { api } from "./api.js";
import { state } from "./state.js";
import { label, numberOf, partnerOptions } from "./shares.js";

const KINDS = { nda: "NDA", cooperation: "Kooperationsvertrag", other: "Sonstiges" };
const LINK_KINDS = ["nda"];  // wie LINK_KINDS in storage.py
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
  return `<button class="link" type="button" data-documents="${partnerId}">${lines.join("<br>") || "Hinzufügen"}</button>`;
}

// ---------- Ansicht „Dokumente“ ----------
const size = (bytes) => (bytes < 1e6 ? `${Math.max(1, Math.round(bytes / 1e3))} KB` : `${(bytes / 1e6).toLocaleString("de-DE", { maximumFractionDigits: 1 })} MB`);

function row(d) {
  const fits = (kind) => kind === d.kind || LINK_KINDS.includes(kind) === Boolean(d.url);  // ein Link bleibt ein Link
  const kinds = Object.entries(KINDS).filter(([k]) => fits(k)).map(([k, text]) => `<option value="${k}" ${k === d.kind ? "selected" : ""}>${text}</option>`).join("");
  const actions = deleting === d.id
    ? `Endgültig löschen? <button class="primary" type="button" data-delete="${d.id}">Ja</button> <button class="ghost" type="button" data-keep>Nein</button>`
    : `<button class="ghost" type="button" data-ask="${d.id}">Löschen</button>`;
  return `<tr>
    <td title="${numberOf(d.partner_id)}">${esc(label(d.partner_id))}</td>
    <td><select class="input" data-doc="${d.id}" data-k="kind" aria-label="Art von ${esc(d.filename)}">${kinds}</select></td>
    <td>${d.url ? linkHtml({ label: d.filename, url: d.url })
      : `<a href="api/documents/${d.id}/file" target="_blank" rel="noopener">${esc(d.filename)}</a> <span class="share-info">${size(d.size)}</span>`}</td>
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

/** Je nach Art das Feld für den Link oder für die Datei zeigen. */
function showSource() {
  const link = LINK_KINDS.includes($("doc-kind").value);
  for (const [id, on] of [["doc-url", link], ["doc-file", !link]]) { $(id).hidden = !on; $(id).disabled = !on; }
  $("doc-submit").textContent = link ? "Link speichern" : "Hochladen";
}

/** changed läuft nach jeder Änderung, damit auch die Partnertabelle neu gezeichnet wird. */
export function initDocuments(changed) {
  onChange = changed;
  $("doc-kind").innerHTML = Object.entries(KINDS).map(([k, text]) => `<option value="${k}">${text}</option>`).join("");
  $("doc-kind").addEventListener("change", showSource);
  showSource();
  $("doc-filter").addEventListener("change", (e) => filterDocuments(Number(e.target.value) || null));
  $("doc-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const form = e.target, data = new FormData(form), button = form.querySelector("button");
    if (!data.get("valid_until")) data.delete("valid_until");
    button.disabled = true;
    await run(async () => {
      const saved = data.has("url")
        ? await api.linkDocument({ ...Object.fromEntries(data), partner_id: Number(data.get("partner_id")) }) : await api.uploadDocument(data);
      state.documents = [...state.documents, saved];
      form.reset();
      showSource();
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
    if (button.dataset.ask) { deleting = Number(button.dataset.ask); renderDocuments(); }
    if (button.dataset.keep !== undefined) { deleting = null; renderDocuments(); }
    if (button.dataset.delete) {
      const id = Number(button.dataset.delete);
      run(async () => { await api.deleteDocument(id); state.documents = state.documents.filter((d) => d.id !== id); });
    }
  });
}
