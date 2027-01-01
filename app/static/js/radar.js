// Ansicht „Radar“: Welcher Partner kann was, und aus welchem Satz wissen wir das? Die Zuordnung rechnet das Backend.
import { $, esc, errorHtml } from "./dom.js";
import { api } from "./api.js";
import { dateText, dayOf, momentText, shiftDay, today } from "./format.js";
import { state } from "./state.js";
import { label, numberOf } from "./shares.js";
import { TIERS, tierHtml } from "./tiers.js";
import { draw } from "./radar-draw.js";
import { History } from "./radar-history.js";
import { initTopics } from "./radar-topics.js";

const FEW = 10;         // so viele Veränderungen stehen ohne „Alle zeigen“ in der Liste
const PACE = 900;       // Millisekunden je Schritt beim Abspielen
const KINDS = { proven: "durch Notiz belegt", claimed: "nur Beschreibung", caveat: "mit Vorbehalt" };

let radar = null;       // { revision, topics, items, past, past_documents, sources }
let history = null;
let day = null;         // gezeigter Tag, null = heute
let places = null;      // Plätze der Punkte beim letzten Zeichnen
let playing = null;     // Zeitgeber beim Abspielen
let allEvents = false;
let partnerId = null;   // Partner im Bereich rechts
let pointTopic = null;  // Thema des angeklickten Punkts, null = aus der Liste der Veränderungen gewählt
let othersOpen = false; // übrige Sätze des Partners aufgeklappt
let topicId = null;     // hervorgehobenes Thema
let busy = false;

const shownDay = () => day ?? today();
const entries = () => [...history.entries(shownDay(), $("radar-source").value).values()];

/** Tag, mit dem verglichen wird, oder null. Nie vor dem Beginn, sonst wäre alles „neu“. */
function compareDay() {
  const days = Number($("radar-compare").value);
  if (!days) return null;
  const from = shiftDay(shownDay(), -days);
  return from < history.first ? history.first : from;
}

/** Partner mit einer negativen Notiz, die kein Thema betrifft, sondern den Partner insgesamt. */
const criticized = () => new Set($("radar-source").value === "text" ? []
  : radar.items.filter((i) => isGeneral(i) && (!i.since || dayOf(i.since) <= shownDay())).map((i) => i.partner_id));
const isGeneral = (item) => item.topic === null && item.caveat && item.note_id !== null;

/** moving: Die Punkte gleiten von ihrem letzten Platz an den neuen. */
function drawRadar(moving = false) {
  if (!radar) return;
  const term = $("radar-search").value.trim().toLowerCase(), now = history.tiers(shownDay()), from = compareDay();
  const place = new Map(radar.topics.map((t, i) => [t.id, i]));
  const { found, gone } = from ? history.changes(from, shownDay(), $("radar-source").value) : { found: new Map(), gone: [] };
  const old = from && history.tiers(from), general = criticized();
  const dot = (e, { rank, name }, kind, state, change = {}) => {
    const topic = place.get(e.topic), who = label(e.partner), critical = kind !== "gone" && (e.critical || general.has(e.partner)), text = `${who} ${numberOf(e.partner)} ${radar.topics[topic].name}${e.text}`.toLowerCase();
    return { id: e.id, topic, ring: rank, kind, critical, number: String(e.partner),
      label: `${who}: ${radar.topics[topic].name}, ${name}, ${state}${critical ? ", negative Notiz" : ""}`,
      dim: !text.includes(term) || (topicId !== null && topicId !== e.topic), selected: e.partner === partnerId && (pointTopic === null || pointTopic === e.topic), sibling: e.partner === partnerId, ...change };
  };
  // Partner, die inzwischen jemand anders angelegt hat, kennt die Tabelle noch nicht
  const dots = [...entries().filter((e) => now.has(e.partner)).map((e) => dot(e, now.get(e.partner), e.kind, KINDS[e.kind], found.get(e.id))),
    ...gone.filter((e) => old.has(e.partner)).map((e) => dot(e, old.get(e.partner), "gone", "weggefallen", { mark: "gone" }))];
  places = draw($("radar"), { topics: radar.topics.map((t) => t.name), rings: TIERS, dots, before: moving ? places : null });
  $("radar-changes-key").hidden = !from;
}

// ---------- Verlauf ----------
function eventList(events, withPartner) {
  return `<ol class="radar-events">${events.map((e) => `<li><time datetime="${e.day}">${dateText(e.day)}</time><span>${withPartner
    ? `<button class="link" type="button" data-partner="${e.partner}">${esc(label(e.partner))}</button> · ` : ""}${esc(e.text)}</span></li>`).join("")}</ol>`;
}

/** Am ersten Tag kam alles auf einmal in die App, das ist keine Veränderung. */
function renderEvents() {
  const from = compareDay() ?? history.first, found = history.events.filter((e) => e.day > from && e.day <= shownDay());
  $("radar-events").innerHTML = found.length ? eventList(allEvents ? found : found.slice(0, FEW), true)
    : `<p class="hint">Seit dem ${dateText(from)} hat sich nichts verändert.</p>`;
  $("radar-events-all").hidden = allEvents || found.length <= FEW;
  $("radar-events-all").textContent = `Alle ${found.length} zeigen`;
}

function renderTime() {
  const slider = $("radar-day"), length = Math.round((Date.parse(today()) - Date.parse(history.first)) / 864e5);
  $("radar-time").hidden = length < 1;
  slider.max = length;
  slider.value = day ? Math.round((Date.parse(day) - Date.parse(history.first)) / 864e5) : length;
  $("radar-day-text").textContent = day ? dateText(day) : "Heute";
  slider.setAttribute("aria-valuetext", $("radar-day-text").textContent);
  $("radar-first").textContent = dateText(history.first);
  $("radar-play").textContent = playing ? "Anhalten" : "Abspielen";
}

function goTo(next, moving) {
  day = next >= today() ? null : next;
  render(moving);
}

function stop() {
  clearInterval(playing);
  playing = null;
}

/** Vom Anfang bis heute, ein Schritt je Tag mit Veränderungen, bei langem Verlauf höchstens 30. */
function play() {
  if (playing) { stop(); renderTime(); return; }
  const days = [...new Set([history.first, ...history.events.map((e) => e.day).reverse(), today()])];
  const every = Math.ceil(days.length / 30), steps = days.filter((_, i) => i % every === 0 || i === days.length - 1);
  playing = setInterval(() => {
    if ($("view-radar").hidden) { stop(); return; }
    const next = steps.shift();
    if (!steps.length) stop();
    goTo(next, true);
  }, PACE);
  goTo(steps.shift(), true);
}

// ---------- Belege zum Partner ----------
function evidence(item, i) {
  const note = state.notes.find((n) => n.id === item.note_id);
  const origin = item.note_id === null ? state.attributes.find((a) => a.id === item.attribute)?.name ?? "Beschreibung"
    : note?.created_at ? `Notiz · ${note.author} · ${momentText(note.created_at)}` : "Notiz";
  const hint = item.corrected ? `Von Hand zugeordnet · <button class="link" type="button" data-undo="${i}">Zurücksetzen</button>`
    : item.unsure ? "Zuordnung unsicher, bitte prüfen" : "";
  const options = radar.topics.map((t) => `<option value="${t.id}" ${t.id === item.topic ? "selected" : ""}>${esc(t.name)}</option>`).join("");
  return `<article class="evidence ${item.note_id === null ? "" : "from-note"}${item.topic === null && !isGeneral(item) ? " unused" : ""}">
    <p>${esc(item.sentence)}</p>
    <div class="evidence-origin">${esc(origin)}</div>
    <div class="evidence-tools"><select class="input" data-topic="${i}" aria-label="Thema" ${busy ? "disabled" : ""}>${options}<option value="" ${item.topic === null ? "selected" : ""}>Nicht im Radar</option></select>
      <label class="graph-option"><input type="checkbox" data-caveat="${i}" ${item.caveat ? "checked" : ""} ${busy || (item.topic === null && item.note_id === null) ? "disabled" : ""}> ${item.note_id === null ? "Vorbehalt" : "Negativ"}</label></div>
    ${hint ? `<div class="evidence-origin">${hint}</div>` : ""}</article>`;
}

/** Sätze zum angeklickten Punkt, die übrigen des Partners eingeklappt darunter. items: [[Satz, Stelle in radar.items]] */
function sentences(items) {
  const cards = (list) => list.map(([item, i]) => evidence(item, i)).join("");
  const topic = radar.topics.find((t) => t.id === pointTopic);
  if (!topic) return cards(items);
  const own = items.filter(([item]) => item.topic === topic.id), general = items.filter(([item]) => isGeneral(item));
  const others = items.filter(([item]) => item.topic !== topic.id && !isGeneral(item));
  return `<h3 translate="no">${esc(topic.name)}</h3>${cards(own) || '<p class="hint">Zu diesem Punkt gibt es keinen Satz mehr.</p>'}
    ${general.length ? `<h3>Kritik am Partner insgesamt</h3>${cards(general)}` : ""}
    ${others.length ? `<details class="other-evidence" ${othersOpen ? "open" : ""}><summary>Weitere Sätze zu diesem Partner (${others.length})</summary>${cards(others)}</details>` : ""}`;
}

function renderDetail() {
  const partner = state.partners.find((p) => p.id === partnerId);
  if (!partner) { $("radar-detail").innerHTML = '<p class="hint">Einen Punkt anklicken, um die Sätze dahinter zu sehen.</p>'; return; }
  const items = radar.items.map((item, i) => [item, i]).filter(([item]) => item.partner_id === partnerId && (!item.since || dayOf(item.since) <= shownDay()))
    .sort(([a], [b]) => (a.topic === null) - (b.topic === null) || (a.note_id === null) - (b.note_id === null));
  const events = history.events.filter((e) => e.partner === partnerId && e.day <= shownDay());
  $("radar-detail").innerHTML = `<h2>${esc(label(partnerId))}</h2>
    <p class="hint">${numberOf(partnerId)} ${tierHtml(history.tiers(shownDay()).get(partnerId))} <button class="link" type="button" data-show="${partnerId}">In der Tabelle zeigen</button></p>
    ${sentences(items)}
    <h3>Verlauf</h3>${events.length ? eventList(events, false) : '<p class="hint">Noch keine Veränderung erfasst.</p>'}
    ${items.some(([item]) => !item.since) ? '<p class="hint">Seit wann ältere Sätze gelten, ist nicht bekannt. Sie stehen von Anfang an im Radar.</p>' : ""}`;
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

function render(moving = false) {
  const inRadar = new Set(entries().map((e) => e.partner));
  $("radar-count").textContent = inRadar.size;
  $("radar-source-hint").hidden = radar.sources.length > 0;
  $("radar-empty").hidden = inRadar.size > 0 || day !== null;
  $("radar-body").hidden = !radar.items.length;
  if (topicId !== null && !radar.topics.some((t) => t.id === topicId)) topicId = null;
  renderTime();
  drawRadar(moving);
  renderDetail();
  renderEvents();
  renderCoverage();
}

function adopt(loaded) { radar = loaded; history = new History(loaded); }

async function run(action) {
  if (busy) return;
  busy = true;
  $("radar-msg").textContent = "";
  if (radar) renderDetail();
  try {
    adopt(await action());
  } catch (err) {
    $("radar-msg").innerHTML = errorHtml(err.message);
  }
  busy = false;
  if (radar) render();
}

export function openRadar() {
  stop();
  day = null;
  run(api.radar);
}

function select(id) {
  const [partner, topic] = id.split("-").map(Number);
  partnerId = partner;
  pointTopic = topic ?? null;
  othersOpen = false;
  drawRadar();
  renderDetail();
  $("radar").querySelector(`[data-dot="${id}"]`)?.focus({ preventScroll: true });
  if (matchMedia("(max-width: 900px)").matches) $("radar-detail").scrollIntoView({ block: "start" });
}

/** showPartner öffnet einen Partner in der Tabelle. */
export function initRadar(showPartner) {
  $("radar-search").addEventListener("input", () => drawRadar());
  for (const id of ["radar-source", "radar-compare"]) $(id).addEventListener("change", () => { allEvents = false; render(); });
  $("radar-day").addEventListener("input", (e) => { stop(); goTo(shiftDay(history.first, Number(e.target.value)), true); });
  $("radar-play").addEventListener("click", play);
  $("radar-events-all").addEventListener("click", () => { allEvents = true; renderEvents(); });
  $("radar-events").addEventListener("click", (e) => {
    const button = e.target.closest("[data-partner]");
    if (!button) return;
    select(button.dataset.partner);
    $("radar").scrollIntoView({ block: "center" });
  });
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
  detail.addEventListener("toggle", (e) => { othersOpen = e.target.open; }, true);  // bleibt beim Korrigieren offen
  detail.addEventListener("change", (e) => {
    const { topic, caveat } = e.target.dataset, item = radar.items[topic ?? caveat];
    const wanted = topic === undefined ? { topic: item.topic, caveat: e.target.checked } : { topic: Number(e.target.value) || null, caveat: item.caveat && e.target.value !== "" };
    run(() => api.correctRadar({ partner_id: item.partner_id, key: item.key, ...wanted }));
  });
  detail.addEventListener("click", (e) => {
    const { undo, show } = e.target.closest("button")?.dataset ?? {};
    if (undo !== undefined) { const { partner_id, key } = radar.items[undo]; run(() => api.undoRadar({ partner_id, key })); }
    if (show !== undefined) showPartner(Number(show));
  });
  $("topic-box").hidden = !state.me.admin;
  if (state.me.admin) initTopics(() => radar, (saved) => { adopt(saved); render(); });
  let width = 0;
  new ResizeObserver(() => { if ($("radar").clientWidth !== width) { width = $("radar").clientWidth; drawRadar(); } }).observe($("radar"));
}
