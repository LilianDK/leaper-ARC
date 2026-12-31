// Ansicht „Prüfen“: Personen, deren Angaben länger niemand bestätigt hat. Gelöscht wird nie von selbst.
import { $, contactHtml, esc, errorHtml } from "./dom.js";
import { api } from "./api.js";
import { state } from "./state.js";
import { dayText } from "./format.js";
import { label, numberOf } from "./shares.js";

const MOST = 200;     // so viele Zeilen zeigt die Liste, weitere findet die Suche

let shown = [];       // gezeigte Personen, siehe people()
let deleting = null;  // Person, für die gerade „Löschen?“ gefragt wird, als Schlüssel
let busy = false;
let onChange = () => {};

/** Ab diesem Tag ist die nächste Prüfung fällig. */
function dueDate(contact) {
  const d = new Date(contact.checked_at), day = d.getDate();
  d.setHours(0, 0, 0, 0);
  d.setDate(1);
  d.setMonth(d.getMonth() + state.review_months);
  d.setDate(Math.min(day, new Date(d.getFullYear(), d.getMonth() + 1, 0).getDate()));  // 31.08. + 6 Monate = 28.02.
  return d;
}
const isDue = (contact) => dueDate(contact) <= new Date();

/** Hinweis in der Partnertabelle, wenn mindestens eine der Personen zu prüfen ist. */
export const dueMark = (contacts) => (contacts.some(isDue) ? ' <span class="expiry soon" title="Angaben im Reiter „Prüfen“ bestätigen">prüfen</span>' : "");

const people = () => state.attributes.filter((a) => a.type === "contacts").flatMap((a) =>
  state.partners.flatMap((p) => (p.values[a.id] ?? []).map((contact) => ({ partner: p, attribute: a, contact, due: isDue(contact) }))));

const keyOf = ({ partner, attribute, contact }) => JSON.stringify([partner.id, attribute.id, contact.label, contact.email]);

/** Zähler am Umschalter. */
export function renderReviewCount() {
  const due = people().filter((x) => x.due).length;
  $("review-due").hidden = !due;
  $("review-due").textContent = due;
  $("review-due").title = `${due} ${due === 1 ? "Person ist" : "Personen sind"} zu prüfen`;
}

function row(x, i) {
  const { partner, attribute, contact, due } = x, off = busy ? "disabled" : "";
  const actions = deleting === keyOf(x)
    ? `Endgültig löschen? <button class="primary" type="button" data-review="delete" data-i="${i}" ${off}>Ja</button> <button class="ghost" type="button" data-review="keep">Nein</button>`
    : `<button class="secondary" type="button" data-review="confirm" data-i="${i}" ${off}>Noch aktuell</button>${state.me.may_delete
      ? ` <button class="ghost" type="button" data-review="ask" data-i="${i}" ${off}>Löschen</button>` : ""}`;
  return `<tr>
    <td title="${numberOf(partner.id)}" translate="no">${esc(label(partner.id))}</td>
    <td translate="no">${esc(attribute.name)}</td>
    <td>${contactHtml(contact)}</td>
    <td class="changed">${dayText(contact.checked_at)} · ${esc(contact.checked_by)}</td>
    <td><span class="expiry ${due ? "soon" : ""}">${due ? "zu prüfen" : `aktuell bis ${dayText(dueDate(contact))}`}</span></td>
    <td class="actions">${actions}</td></tr>`;
}

export function renderReview() {
  const all = people(), due = all.filter((x) => x.due), term = $("review-search").value.trim().toLowerCase();
  const found = ($("review-all").checked ? all : due)
    .filter(({ partner, contact }) => `${label(partner.id)} ${partner.number} ${contact.label} ${contact.email}`.toLowerCase().includes(term))
    .sort((a, b) => a.contact.checked_at.localeCompare(b.contact.checked_at));  // am längsten nicht geprüfte zuerst
  shown = found.slice(0, MOST);
  $("review-count").textContent = due.length;
  $("review-total").textContent = all.length;
  $("review-rows").innerHTML = shown.map(row).join("");
  $("review-table").hidden = !shown.length;
  $("review-empty").hidden = shown.length > 0 && found.length <= MOST;
  $("review-empty").textContent = found.length > MOST ? `${found.length - MOST} weitere, bitte suchen.`
    : term ? "Keine Treffer." : all.length ? "Alles aktuell. Im Moment ist niemand zu prüfen." : "Noch keine Personen hinterlegt.";
  $("review-months").value = state.review_months;
  $("review-months").disabled = !state.me.admin;
  $("review-delete-hint").hidden = !state.me.may_delete;
  renderReviewCount();
}

export function openReview() {
  deleting = null;
  $("review-msg").textContent = "";
  renderReview();
}

async function run(action) {
  if (busy) return;
  busy = true;
  $("review-msg").textContent = "";
  renderReview();
  try {
    await action();
  } catch (err) {
    $("review-msg").innerHTML = errorHtml(err.message);
  }
  busy = false;
  deleting = null;
  renderReview();
  onChange();
}

/** call: api.confirmContact oder api.deleteContact. Beide liefern den Partner im neuen Stand. */
const change = (call, { partner, attribute, contact }) => run(async () => {
  const saved = await call({ partner_id: partner.id, attribute: attribute.id, label: contact.label, email: contact.email });
  state.partners = state.partners.map((p) => (p.id === saved.id ? saved : p));
});

/** changed läuft nach jeder Änderung, damit auch die Partnertabelle neu gezeichnet wird. */
export function initReview(changed) {
  onChange = changed;
  $("review-search").addEventListener("input", renderReview);
  $("review-all").addEventListener("change", renderReview);
  $("review-months").addEventListener("change", (e) => {
    const months = Number(e.target.value);
    if (!Number.isInteger(months) || months < 1 || months > 120) {
      renderReview();
      $("review-msg").innerHTML = errorHtml("Bitte 1 bis 120 Monate angeben.");
      return;
    }
    run(async () => { await api.saveReviewMonths(months); state.review_months = months; });
  });
  $("review-rows").addEventListener("click", (e) => {
    const { review, i } = e.target.closest("[data-review]")?.dataset ?? {};
    if (review === "confirm") change(api.confirmContact, shown[i]);
    if (review === "delete") change(api.deleteContact, shown[i]);
    if (review === "ask") { deleting = keyOf(shown[i]); renderReview(); }
    if (review === "keep") { deleting = null; renderReview(); }
  });
}
