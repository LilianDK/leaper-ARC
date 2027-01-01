// Eine Zeile der Tabelle: Werte, Stufe, Konzern, Dokumente, Notizen und Knöpfe
import { contactHtml, esc, linkHtml } from "./dom.js";
import { attributeOf, state } from "./state.js";
import { documentCell } from "./documents.js";
import { dayText, isEmpty, plain } from "./format.js";
import { noteCell, notesOf } from "./notes.js";
import { dueMark } from "./review.js";
import { daughters, groupCell, isOpen, mothers } from "./shares.js";
import { tierHtml } from "./tiers.js";

// ---------- Werte ----------
function show(value, type) {
  if (isEmpty(value)) return '<span class="null">–</span>';
  if (type === "links") return value.map((l) => `<span class="line">${linkHtml(l)}</span>`).join("");
  if (type === "contacts") return value.map((c) => `<span class="line">${contactHtml(c)}${dueMark([c])}</span>`).join("");
  return type === "text" ? `<span translate="no">${esc(value)}</span>` : esc(plain(value, type));
}

/** Wert, den es nach der Regel „nur bei Ja“ nicht geben dürfte, etwa weil er älter ist als die Regel. */
function mismatch(p, a) {
  if (!a.depends_on || isEmpty(p.values[a.id]) || p.values[a.depends_on] === true) return "";
  return `<span class="mismatch" title="„${esc(attributeOf(a.depends_on).name)}“ steht nicht auf Ja">⚠</span> `;
}

/** Ganzer Wert eines Attributs, mit Hinweis, falls er nicht zur Regel passt. */
export const valueHtml = (p, a) => mismatch(p, a) + show(p.values[a.id], a.type);

/** Zelle eines Attributs. Zugeklappt steht bei mehreren Links die Anzahl da, bei Ansprechpartnern der erste Name. */
function cell(p, a, unfolded) {
  const value = p.values[a.id];
  if (unfolded) {
    const long = a.type === "text" && value?.length > 60;
    return `<td>${mismatch(p, a)}${long ? `<div class="long" translate="no">${esc(value)}</div>` : show(value, a.type)}</td>`;
  }
  if (a.type === "links" && value?.length > 1) return `<td><button class="link" type="button" data-fold="${p.id}">${value.length} ${esc(a.name)}</button></td>`;
  if (a.type === "contacts" && value) {
    const more = value.length > 1 ? ` <span class="share-info">+${value.length - 1}</span>` : "";
    return `<td title="${esc(plain(value, a.type))}"><button class="link" type="button" data-fold="${p.id}">${esc(value[0].label)}${more}</button>${dueMark(value)}</td>`;
  }
  return `<td${value?.length > 15 && a.type !== "links" ? ` title="${esc(plain(value, a.type))}"` : ""}>${valueHtml(p, a)}</td>`;
}

// ---------- Zeile ----------
/** Beteiligungen und Notizen gehen beim Löschen mit verloren, das soll vorher jeder sehen. */
function deleteQuestion(id) {
  const shares = mothers(id).length + daughters(id).length, notes = notesOf(id).length;
  const lost = [shares && `${shares} ${shares === 1 ? "Beteiligung" : "Beteiligungen"}`, notes && `${notes} ${notes === 1 ? "Notiz" : "Notizen"}`].filter(Boolean);
  return lost.length ? `Mit ${lost.join(" und ")} löschen?` : "Löschen?";
}

/** view: { tier, unfolded, asking, disabled }. asking: Gerade wird „Löschen?“ gefragt. disabled: Ein anderer Eintrag ist in
 *  Bearbeitung, so lange sind die Knöpfe gesperrt. */
export function partnerRow(p, view) {
  const cells = state.attributes.map((a) => cell(p, a, view.unfolded)).join("");
  const off = view.disabled ? "disabled" : "";
  const actions = view.asking
    ? `${deleteQuestion(p.id)} <button class="primary" type="button" data-act="delete" data-id="${p.id}">Ja</button>
       <button class="ghost" type="button" data-act="keep">Nein</button>`
    : `<button class="secondary" type="button" data-act="edit" data-id="${p.id}" ${off}>Bearbeiten</button>${state.me.may_delete
      ? ` <button class="ghost" type="button" data-act="ask" data-id="${p.id}" ${off}>Löschen</button>` : ""}`;
  const open = view.unfolded;
  const toggle = `<button class="fold" type="button" data-fold="${p.id}" aria-expanded="${open}" aria-label="${p.number} ${open ? "zuklappen" : "aufklappen"}">${open ? "▾" : "▸"}</button>`;
  return `<tr class="${open ? "full" : "short"}${isOpen(p.id) ? " open" : ""}" data-partner="${p.id}"><td class="number">${toggle}<button class="link" type="button" data-act="open" data-id="${p.id}" aria-haspopup="dialog" title="Alle Felder zeigen" ${off}>${p.number}</button></td><td>${tierHtml(view.tier)}</td>${cells}
    <td class="group">${groupCell(p, off)}</td><td class="group">${documentCell(p.id)}</td><td class="group">${noteCell(p.id)}</td><td class="changed">${dayText(p.updated_at)} · ${esc(p.updated_by)}</td><td class="actions">${actions}</td></tr>`;
}
