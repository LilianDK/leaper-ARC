// Fenster zu einem Geschäftspartner: alle Felder untereinander, ansehen und bearbeiten.
// Öffnet sich beim Klick auf eine Zeile der Tabelle. Die Felder zum Bearbeiten kommen aus table-edit.js.
import { $, esc } from "./dom.js";
import { PAIRS, state } from "./state.js";
import { documentCell } from "./documents.js";
import { dayText } from "./format.js";
import { noteCell } from "./notes.js";
import { groupCell, label } from "./shares.js";
import { editFields, editMessage, isEditingIn, isSaving, startEdit, stopEdit } from "./table-edit.js";
import { valueHtml } from "./table-row.js";
import { tierHtml } from "./tiers.js";

let partnerId = null;

const fieldsBox = () => $("partner-fields");
const block = (name, html, wide = false) => `<div class="partner-field${wide ? " wide" : ""}">${name}<div class="partner-value">${html}</div></div>`;
const heading = (text, own = false) => `<span class="label"${own ? ' translate="no"' : ""}>${text}</span>`;

const attributeHeading = (a) => heading(`${esc(a.name)}${a.required ? " *" : ""}`, true);

const isLong = (p, a) => a.type === "text" && p.values[a.id]?.length > 60;

function viewFields(p) {
  return state.attributes.map((a) => block(attributeHeading(a), valueHtml(p, a), isLong(p, a))).join("")
    + block(heading("Konzern"), groupCell(p, "")) + block(heading("Dokumente"), documentCell(p.id)) + block(heading("Notizen"), noteCell(p.id));
}

/** Neu zeichnen, auch nach jeder Änderung an der Tabelle. tier: Map aus tiers() */
export function renderPartner(tier) {
  if (partnerId === null) return;
  const p = state.partners.find((x) => x.id === partnerId);
  if (!p) { closePartner(); return; }  // inzwischen gelöscht
  const editing = isEditingIn(fieldsBox());
  $("partner-title").textContent = label(p.id);
  $("partner-number").textContent = p.number;
  $("partner-tier").innerHTML = tierHtml(tier.get(p.id));
  $("partner-close").hidden = editing;  // erst speichern oder abbrechen, damit keine Eingabe verloren geht
  fieldsBox().classList.toggle("editing", editing);
  fieldsBox().innerHTML = editing ? editFields((a, html) => block(attributeHeading(a), html, isLong(p, a) || a.type in PAIRS)) : viewFields(p);
  $("partner-msg").innerHTML = editing ? editMessage() : "";
  $("partner-changed").textContent = `${dayText(p.updated_at)} · ${p.updated_by}`;
  $("partner-edit").hidden = editing;
  for (const id of ["partner-save", "partner-cancel"]) Object.assign($(id), { hidden: !editing, disabled: isSaving() });
}

export function openPartner(id) {
  partnerId = id;
  $("partner").showModal();
  fieldsBox().scrollTop = 0;
}

export const isPartnerOpen = () => partnerId !== null;
export function closePartner() { $("partner").close(); }

export const editPartner = () => startEdit(state.partners.find((p) => p.id === partnerId), fieldsBox());

/** render zeichnet Tabelle und Fenster neu. */
export function initPartnerWindow(render) {
  const dialog = $("partner");
  $("partner-close").addEventListener("click", closePartner);
  dialog.addEventListener("cancel", (e) => {  // Escape: erst die Bearbeitung abbrechen, dann schließen
    if (e.target !== dialog || !isEditingIn(fieldsBox())) return;
    e.preventDefault();
    $("partner-cancel").click();
  });
  dialog.addEventListener("close", (e) => {
    if (e.target !== dialog) return;
    partnerId = null;
    if (isEditingIn(fieldsBox())) stopEdit();
    render();
  });
}
