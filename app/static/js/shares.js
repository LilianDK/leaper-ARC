// Konzernstruktur: Mütter und Töchter eines Geschäftspartners, mit Anteil in Prozent.
// Eine Tochter kann mehrere Mütter haben, zusammen höchstens 100 %. Kreise verhindert das Backend.
import { esc, errorHtml } from "./dom.js";
import { api } from "./api.js";
import { state } from "./state.js";

let openId = null;   // Partner, dessen Konzernstruktur aufgeklappt ist
let error = "";
let busy = false;

export const isOpen = (id) => openId === id;
export function closePanel() { openId = null; error = ""; }
export function openPanel(id) { openId = id; error = ""; }
export function togglePanel(id) { openId = openId === id ? null : id; error = ""; }

// ---------- Helfer ----------
let byId = new Map(), indexed = null;
/** Partner zu einer ID. Der Index entsteht neu, sobald state.partners ersetzt wurde. */
function find(id) {
  if (indexed !== state.partners) { indexed = state.partners; byId = new Map(indexed.map((p) => [p.id, p])); }
  return byId.get(id);
}
export const mothers = (id) => state.shares.filter((s) => s.child === id);
export const daughters = (id) => state.shares.filter((s) => s.parent === id);
const number = (n) => n.toLocaleString("de-DE", { useGrouping: false, maximumFractionDigits: 2 });
export const percentText = (p) => (p === null ? "Anteil unbekannt" : `${number(p)} %`);

/** Bezeichnung eines Partners: das erste Textattribut, sonst die ID. */
export function label(id) {
  const first = state.attributes.find((a) => a.type === "text");
  return (first && find(id)?.values[first.id]) || numberOf(id);
}

/** Sichtbare ID, z. B. leaper-001. Vergibt das Backend. */
export const numberOf = (id) => find(id)?.number ?? "";

const collator = new Intl.Collator("de");
/** Einträge für Auswahllisten, nach Name. Mit ID, weil Namen doppelt vorkommen können. */
export const partnerOptions = (partners) => partners.map((p) => [label(p.id), p])
  .sort((a, b) => collator.compare(a[0], b[0]))
  .map(([name, p]) => `<option value="${p.id}">${esc(name === p.number ? name : `${name} (${p.number})`)}</option>`).join("");

/** Leeres Feld = Anteil unbekannt. */
function parsePercent(text) {
  const t = text.replace("%", "").trim().replace(",", ".");
  if (!t) return null;
  const n = Number(t);
  if (!(n > 0 && n <= 100)) throw new Error("Bitte einen Anteil über 0 und bis 100 % angeben.");
  return n;
}

// ---------- Spalte „Konzern“ ----------
export function groupCell(p, off) {
  const up = mothers(p.id).map((s) => `Tochter von ${esc(label(s.parent))}${s.percent === null ? "" : ` (${percentText(s.percent)})`}`);
  const down = daughters(p.id).length;
  if (down) up.push(`${down} ${down === 1 ? "Tochter" : "Töchter"}`);
  return `<button class="link" type="button" data-act="group" data-id="${p.id}" aria-expanded="${isOpen(p.id)}" ${off}>${up.map((t) => `<span class="line">${t}</span>`).join("") || "Verknüpfen"}</button>`;
}

// ---------- Aufgeklappter Bereich ----------
const nameButton = (id) => `<button class="link" type="button" data-goto="${id}">${esc(label(id))}</button>`;

function directLink(s, other) {
  const pair = `data-parent="${s.parent}" data-child="${s.child}"`;
  const value = s.percent === null ? "" : s.percent.toLocaleString("de-DE", { useGrouping: false, maximumFractionDigits: 15 });
  return `<span class="share">${nameButton(other)}
    <span class="share-percent"><input class="input" ${pair} value="${value}" inputmode="decimal" placeholder="?" aria-label="Anteil an ${esc(label(s.child))} in Prozent"> %</span>
    <button class="icon" type="button" data-unlink ${pair} title="Verknüpfung lösen" aria-label="Verknüpfung mit ${esc(label(other))} lösen">✕</button></span>`;
}

/** Töchter als Baum. effective = durchgerechneter Anteil des geöffneten Partners, null sobald ein Anteil unbekannt ist. */
function tree(id, effective, depth = 0) {
  const items = daughters(id).map((s) => {
    const own = effective === null || s.percent === null ? null : effective * s.percent / 100;
    const line = depth === 0 ? directLink(s, s.child)
      : `<span class="share">${nameButton(s.child)} <span class="share-info">${percentText(s.percent)}${own === null ? "" : ` · durchgerechnet ${number(own)} %`}</span></span>`;
    return `<li>${line}${tree(s.child, own, depth + 1)}</li>`;
  });
  return items.length ? `<ul class="tree">${items.join("")}</ul>` : "";
}

function motherList(id) {
  const list = mothers(id);
  if (!list.length) return '<p class="hint">Keine Mutter eingetragen.</p>';
  const sum = list.reduce((n, s) => n + (s.percent ?? 0), 0);
  return `<ul class="tree">${list.map((s) => `<li>${directLink(s, s.parent)}</li>`).join("")}</ul>
    <p class="hint">Zugeordnet: ${number(sum)} % von 100 %</p>`;
}

export function panelRow(p, columns) {
  return `<tr class="panel-row"><td colspan="${columns}"><div class="group-panel">
    <section><h2 class="label">Mütter von ${esc(label(p.id))}</h2>${motherList(p.id)}</section>
    <section><h2 class="label">Töchter von ${esc(label(p.id))}</h2>${tree(p.id, 100) || '<p class="hint">Keine Töchter eingetragen.</p>'}</section>
    <form class="share-form" data-share-form>
      <select class="input" name="kind" aria-label="Art der Verknüpfung"><option value="child">Tochter hinzufügen</option><option value="parent">Mutter hinzufügen</option></select>
      <select class="input" name="partner" required aria-label="Geschäftspartner"><option value="">Geschäftspartner wählen</option>
        ${partnerOptions(state.partners.filter((x) => x.id !== p.id))}</select>
      <span class="share-percent"><input class="input" name="percent" inputmode="decimal" placeholder="Anteil" aria-label="Anteil in Prozent, leer wenn unbekannt"> %</span>
      <button class="secondary" type="submit">Verknüpfen</button>
    </form>
    <div class="msg" role="alert">${error ? errorHtml(error) : ""}</div>
  </div></td></tr>`;
}

// ---------- Aktionen ----------
async function run(action, render) {
  if (busy) return;
  busy = true;
  try {
    state.shares = await action();
    error = "";
  } catch (err) {
    error = err.message;
  } finally {
    busy = false;
  }
  render();
}

/** Klicks und Eingaben im aufgeklappten Bereich. render zeichnet danach die Tabelle neu. */
export function onPanelEvent(e, render) {
  if (!e.target.closest(".group-panel")) return;
  if (e.type === "submit") {
    e.preventDefault();
    const { kind, partner, percent } = Object.fromEntries(new FormData(e.target));
    const pair = kind === "child" ? [openId, Number(partner)] : [Number(partner), openId];
    if (state.shares.some((s) => s.parent === pair[0] && s.child === pair[1])) {
      error = "Diese Verknüpfung gibt es schon. Der Anteil lässt sich oben ändern.";
      render();
      return;
    }
    run(async () => api.saveShare(...pair, parsePercent(percent)), render);
  } else if (e.type === "change" && e.target.dataset.parent) {
    const { parent, child } = e.target.dataset;
    const text = e.target.value;
    run(async () => api.saveShare(parent, child, parsePercent(text)), render);
  } else if (e.type === "click") {
    const button = e.target.closest("button");
    if (button?.dataset.goto) { openId = Number(button.dataset.goto); error = ""; render(); }
    if (button?.dataset.unlink !== undefined) run(() => api.deleteShare(button.dataset.parent, button.dataset.child), render);
  }
}
