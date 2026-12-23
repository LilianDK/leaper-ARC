// Ansicht „Radar“: Welcher Partner kann was, und aus welchem Satz wissen wir das? Die Zuordnung rechnet das Backend.
import { $, esc, errorHtml } from "./dom.js";
import { api } from "./api.js";
import { momentText } from "./format.js";
import { state } from "./state.js";
import { label, numberOf } from "./shares.js";
import { TIERS, tierHtml, tiers } from "./tiers.js";
import { draw } from "./radar-draw.js";
import { initTopics } from "./radar-topics.js";

const KINDS = { proven: "durch Notiz belegt", claimed: "nur Beschreibung", caveat: "mit Vorbehalt" };

let radar = null;       // { revision, topics, items, sources }
let partnerId = null;   // Partner im Bereich rechts
let topicId = null;     // hervorgehobenes Thema
let busy = false;

/** Ein Eintrag je Partner und Thema. Ein Vorbehalt geht vor, danach zählt eine Notiz mehr als die Beschreibung. */
function entries() {
  const source = $("radar-source").value, found = new Map();
  for (const item of radar.items) {
    if (item.topic === null || (source && (source === "note") !== (item.note_id !== null))) continue;
    const id = `${item.partner_id}-${item.topic}`;
    if (!found.has(id)) found.set(id, { id, partner: item.partner_id, topic: item.topic, items: [] });
    found.get(id).items.push(item);
  }
  return [...found.values()].map((e) => ({
    ...e, kind: e.items.some((i) => i.caveat) ? "caveat" : e.items.some((i) => i.note_id !== null) ? "proven" : "claimed",
  }));
}

function drawRadar() {
  if (!radar) return;
  const term = $("radar-search").value.trim().toLowerCase(), tier = tiers();
  const place = new Map(radar.topics.map((t, i) => [t.id, i]));
  // Partner, die inzwischen jemand anders angelegt hat, kennt die Tabelle noch nicht
  const dots = entries().filter((e) => tier.has(e.partner)).map((e) => {
    const topic = place.get(e.topic), { rank, name } = tier.get(e.partner), who = label(e.partner);
    const text = [who, numberOf(e.partner), radar.topics[topic].name, ...e.items.map((i) => i.sentence)].join(" ").toLowerCase();
    return { id: e.id, topic, ring: rank, kind: e.kind, number: String(e.partner), label: `${who}: ${radar.topics[topic].name}, ${name}, ${KINDS[e.kind]}`,
      dim: !text.includes(term) || (topicId !== null && topicId !== e.topic), selected: e.partner === partnerId };
  });
  draw($("radar"), { topics: radar.topics.map((t) => t.name), rings: TIERS, dots });
}

// ---------- Belege zum Partner ----------
function evidence(item, i) {
  const note = state.notes.find((n) => n.id === item.note_id);
  const origin = item.note_id === null ? state.attributes.find((a) => a.id === item.attribute)?.name ?? "Beschreibung"
    : note?.created_at ? `Notiz · ${note.author} · ${momentText(note.created_at)}` : "Notiz";
  const hint = item.corrected ? `Von Hand zugeordnet · <button class="link" type="button" data-undo="${i}">Zurücksetzen</button>`
    : item.unsure ? "Zuordnung unsicher, bitte prüfen" : "";
  const options = radar.topics.map((t) => `<option value="${t.id}" ${t.id === item.topic ? "selected" : ""}>${esc(t.name)}</option>`).join("");
  return `<article class="evidence ${item.note_id === null ? "" : "from-note"}${item.topic === null ? " unused" : ""}">
    <p>${esc(item.sentence)}</p>
    <div class="evidence-origin">${esc(origin)}</div>
    <div class="evidence-tools"><select class="input" data-topic="${i}" aria-label="Thema" ${busy ? "disabled" : ""}>${options}<option value="" ${item.topic === null ? "selected" : ""}>Nicht im Radar</option></select>
      <label class="graph-option"><input type="checkbox" data-caveat="${i}" ${item.caveat ? "checked" : ""} ${busy || item.topic === null ? "disabled" : ""}> Vorbehalt</label></div>
    ${hint ? `<div class="evidence-origin">${hint}</div>` : ""}</article>`;
}

function renderDetail() {
  const partner = state.partners.find((p) => p.id === partnerId);
  if (!partner) { $("radar-detail").innerHTML = '<p class="hint">Einen Punkt anklicken, um die Sätze dahinter zu sehen.</p>'; return; }
  const items = radar.items.map((item, i) => [item, i]).filter(([item]) => item.partner_id === partnerId)
    .sort(([a], [b]) => (a.topic === null) - (b.topic === null) || (a.note_id === null) - (b.note_id === null));
  $("radar-detail").innerHTML = `<h2>${esc(label(partnerId))}</h2>
    <p class="hint">${numberOf(partnerId)} ${tierHtml(tiers().get(partnerId))} <button class="link" type="button" data-show="${partnerId}">In der Tabelle zeigen</button></p>
    ${items.map(([item, i]) => evidence(item, i)).join("")}`;
}

// ---------- Abdeckung je Thema ----------
function renderCoverage() {
  const all = entries(), rows = radar.topics.map((t) => {
    const own = all.filter((e) => e.topic === t.id);
    return { ...t, total: own.length, proven: own.filter((e) => e.kind === "proven").length };
  }).sort((a, b) => b.total - a.total);
  const most = Math.max(1, ...rows.map((r) => r.total));
  $("radar-coverage").innerHTML = rows.map((r) => `<button type="button" data-cover="${r.id}" aria-pressed="${r.id === topicId}">
    <span>${esc(r.name)}</span><span class="cover-bar"><i class="proven" style="width:${r.proven / most * 100}%"></i><i style="width:${(r.total - r.proven) / most * 100}%"></i></span>
    <span class="cover-count">${r.total} Partner, ${r.proven} belegt</span></button>`).join("");
}

function render() {
  const inRadar = new Set(radar.items.filter((i) => i.topic !== null).map((i) => i.partner_id));
  $("radar-count").textContent = inRadar.size;
  $("radar-source-hint").hidden = radar.sources.length > 0;
  $("radar-empty").hidden = inRadar.size > 0;
  $("radar-body").hidden = !radar.items.length;
  if (topicId !== null && !radar.topics.some((t) => t.id === topicId)) topicId = null;
  drawRadar();
  renderDetail();
  renderCoverage();
}

async function run(action) {
  if (busy) return;
  busy = true;
  $("radar-msg").textContent = "";
  if (radar) renderDetail();
  try {
    radar = await action();
  } catch (err) {
    $("radar-msg").innerHTML = errorHtml(err.message);
  }
  busy = false;
  if (radar) render();
}

export const openRadar = () => run(api.radar);

function select(id) {
  const [partner, topic] = id.split("-").map(Number);
  partnerId = partner;
  drawRadar();
  renderDetail();
  $("radar").querySelector(`[data-dot="${partner}-${topic}"]`)?.focus({ preventScroll: true });
  if (matchMedia("(max-width: 900px)").matches) $("radar-detail").scrollIntoView({ block: "start" });
}

/** showPartner öffnet einen Partner in der Tabelle. */
export function initRadar(showPartner) {
  $("radar-search").addEventListener("input", drawRadar);
  $("radar-source").addEventListener("change", render);
  $("radar").addEventListener("click", (e) => { const dot = e.target.closest("[data-dot]"); if (dot) select(dot.dataset.dot); });
  $("radar").addEventListener("keydown", (e) => {
    const dot = e.target.closest("[data-dot]");
    if (dot && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); select(dot.dataset.dot); }
  });
  $("radar-coverage").addEventListener("click", (e) => {
    const button = e.target.closest("[data-cover]");
    if (!button) return;
    const id = Number(button.dataset.cover);
    topicId = topicId === id ? null : id;
    render();
    $("radar-coverage").querySelector(`[data-cover="${id}"]`).focus({ preventScroll: true });
  });
  const detail = $("radar-detail");
  detail.addEventListener("change", (e) => {
    const { topic, caveat } = e.target.dataset, item = radar.items[topic ?? caveat];
    const wanted = topic === undefined ? { topic: item.topic, caveat: e.target.checked } : { topic: Number(e.target.value) || null, caveat: item.caveat };
    run(() => api.correctRadar({ partner_id: item.partner_id, key: item.key, ...wanted }));
  });
  detail.addEventListener("click", (e) => {
    const { undo, show } = e.target.closest("button")?.dataset ?? {};
    if (undo !== undefined) { const { partner_id, key } = radar.items[undo]; run(() => api.undoRadar({ partner_id, key })); }
    if (show !== undefined) showPartner(Number(show));
  });
  $("topic-box").hidden = !state.me.admin;
  if (state.me.admin) initTopics(() => radar, (saved) => { radar = saved; render(); });
  let width = 0;
  new ResizeObserver(() => { if ($("radar").clientWidth !== width) { width = $("radar").clientWidth; drawRadar(); } }).observe($("radar"));
}
