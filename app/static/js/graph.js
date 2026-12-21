// Graph als Hierarchie: je Stufe eine durchscheinende Ebene, von oben nach unten Industrien, Mütter, Töchter,
// Enkel und weitere Stufen, OPIDs. Die Verbindungen laufen zwischen den Ebenen.
// Unternehmen mit derselben OPID (gleiche Bezeichnung) hängen am selben Knoten.
import { $, esc, linkHtml } from "./dom.js";
import { state } from "./state.js";
import { daughters, label, mothers, percentText } from "./shares.js";

const MANY_SHARES = 25;  // darüber stehen Anteile nur am angeklickten Knoten, sonst überdecken sie sich
const shown = new Map(); // Attribut-ID -> Ebene ein- oder ausgeblendet, sobald jemand umgeschaltet hat
let nodes = [], edges = [], layers = [];  // layers: { title, kind, nodes, y, height }, oberste zuerst
let selected = null;   // Schlüssel des angeklickten Knotens
let view = { x: 0, y: 0, w: 800, h: 520 };

const short = (s) => (s.length > 26 ? `${s.slice(0, 25)}…` : s);
const byName = (a, b) => a.localeCompare(b, "de", { numeric: true });
const groupable = () => state.attributes.filter((a) => a.type === "multi" || a.type === "select");
const linkAttributes = () => state.attributes.filter((a) => a.type === "links");
/** Mehrfachauswahl (z. B. Industrie) und Links sind anfangs sichtbar, einfache Auswahl (z. B. Art) nicht. */
const isShown = (a) => shown.get(a.id) ?? a.type !== "select";

// ---------- Daten: Knoten { key, kind: "group" | "partner" | "link", name } und Kanten { from, to, share? } ----------
function build() {
  const values = new Map(), partners = state.partners.map((p) => ({ key: `p${p.id}`, kind: "partner", id: p.id, name: label(p.id) }));
  edges = [];
  const connect = (a, kind, name, partner) => {
    const key = `a${a.id}:${name.toLowerCase()}`;
    if (!values.has(key)) values.set(key, { key, kind, name, attribute: a, count: 0, urls: new Map() });
    values.get(key).count += 1;
    edges.push({ from: key, to: partner.key });
    return values.get(key);
  };
  state.partners.forEach((p, i) => {
    for (const a of groupable().filter(isShown)) for (const name of [p.values[a.id] ?? []].flat()) connect(a, "group", name, partners[i]);
    for (const a of linkAttributes().filter(isShown)) for (const l of p.values[a.id] ?? []) {
      const node = connect(a, "link", l.label, partners[i]);
      if (l.url) node.urls.set(l.url, l);
    }
  });
  if ($("graph-shares").checked) edges.push(...state.shares.map((s) => ({ from: `p${s.parent}`, to: `p${s.child}`, share: s })));
  nodes = [...partners, ...values.values()];
}

const neighbours = (key) => edges.filter((e) => !e.share && (e.from === key || e.to === key))
  .map((e) => nodes.find((n) => n.key === (e.from === key ? e.to : e.from)));

// ---------- Ebenen ----------
const ROW = 52;                     // Platz je Knotenreihe auf einer Ebene
const HEAD = 34, FOOT = 26, GAP = 34;  // Rand oben (Titel) und unten, Abstand zwischen den Ebenen
const SLANT = 0.6;                  // Schräge der Ebenen
let width = 0;

/** Stufe im Konzern: 0 ohne Mutter, sonst eine unter der tiefsten Mutter. Kreise verhindert das Backend. */
function depths() {
  const known = new Map();
  const depth = (id) => {
    if (!known.has(id)) known.set(id, Math.max(-1, ...mothers(id).map((s) => depth(s.parent))) + 1);
    return known.get(id);
  };
  return depth;
}

function buildLayers() {
  const partners = nodes.filter((n) => n.kind === "partner"), grouped = $("graph-shares").checked && state.shares.length > 0;
  const depth = grouped ? depths() : () => 0;
  const levels = [];
  partners.forEach((n) => (levels[depth(n.id)] ??= []).push(n));
  const title = (i) => (!grouped ? "Unternehmen" : ["Mütter und eigenständige Unternehmen", "Töchter", "Enkel"][i] ?? `Stufe ${i + 1}`);
  layers = [
    ...groupable().map((a) => ({ title: a.name, kind: "group", nodes: nodes.filter((n) => n.attribute === a) })),
    ...levels.map((list, i) => ({ title: title(i), kind: "partner", nodes: list })),
    ...linkAttributes().map((a) => ({ title: a.name, kind: "link", nodes: nodes.filter((n) => n.attribute === a) })),
  ].filter((l) => l.nodes.length);
}

// ---------- Anordnung: verbundene Knoten stehen möglichst übereinander. Gleiche Daten ergeben dasselbe Bild. ----------
function layout() {
  const most = Math.max(...layers.map((l) => l.nodes.length));
  const columns = Math.max(Math.min(most, 6), Math.ceil(Math.sqrt(most * 2)));
  const cell = (n) => (n.kind === "partner" ? short(n.name).length * 6.6 : pillWidth(n)) + 18;
  for (const l of layers) l.cell = Math.max(130, ...l.nodes.map(cell));
  width = Math.max(...layers.map((l) => Math.min(columns, l.nodes.length) * l.cell)) + 40;
  let y = 0;
  for (const l of layers) {
    l.rows = Math.ceil(l.nodes.length / columns);
    l.height = HEAD + l.rows * ROW + FOOT;
    l.y = y;
    y += l.height + GAP;
  }
  const at = new Map(nodes.map((n) => [n.key, n]));
  const linked = new Map(nodes.map((n) => [n.key, []]));
  for (const e of edges) { linked.get(e.from).push(at.get(e.to)); linked.get(e.to).push(at.get(e.from)); }
  const place = (l) => {
    const used = Math.ceil(l.nodes.length / l.rows), start = (width - used * l.cell) / 2;
    l.nodes.forEach((n, i) => {
      const row = i % l.rows, down = HEAD + (row + 0.35) * ROW;
      n.u = start + (Math.floor(i / l.rows) + 0.5) * l.cell;  // Lage auf der Ebene, ohne Schräge
      n.x = n.u + (l.height - down) * SLANT;
      n.y = l.y + down;
    });
  };
  layers.forEach(place);
  for (let round = 0; round < 12; round++) {
    for (const l of round % 2 ? [...layers].reverse() : layers) {
      for (const n of l.nodes) {
        const near = linked.get(n.key);
        n.want = near.length ? near.reduce((sum, o) => sum + o.u, 0) / near.length : n.u;
      }
      l.nodes.sort((a, b) => a.want - b.want);
      place(l);
    }
  }
}

function fit() {
  if (!layers.length) return;
  const last = layers.at(-1), slant = Math.max(...layers.map((l) => l.height)) * SLANT;
  view = { x: -16, y: -16, w: width + slant + 32, h: last.y + last.height + 32 };
  applyView();
}

const applyView = () => $("graph").setAttribute("viewBox", `${view.x} ${view.y} ${view.w} ${view.h}`);

function zoom(factor) {
  view = { x: view.x + view.w * (1 - factor) / 2, y: view.y + view.h * (1 - factor) / 2, w: view.w * factor, h: view.h * factor };
  applyView();
}

// ---------- Zeichnen ----------
const pillText = (n) => (n.kind === "group" ? `${short(n.name)} · ${n.count}` : short(n.name));
const pillWidth = (n) => pillText(n).length * 7.2 + 24;
const pill = (n) => { const text = pillText(n), w = pillWidth(n); return `<rect x="${-w / 2}" y="-14" width="${w}" height="28" rx="${n.kind === "group" ? 14 : 4}"/><text y="4">${esc(text)}</text>`; };
const SHAPES = {
  group: pill,
  link: pill,
  partner: (n) => `<circle r="7"/><text y="21">${esc(short(n.name))}</text>`,
};

function draw() {
  const at = new Map(nodes.map((n) => [n.key, n]));
  const touches = (e) => e.from === selected || e.to === selected;
  const near = new Set([selected, ...edges.filter(touches).flatMap((e) => [e.from, e.to])]);
  const dim = (on) => (selected && !on ? " dim" : "");
  const line = (e) => {
    const a = at.get(e.from), b = at.get(e.to), off = dim(touches(e));
    if (!e.share) return `<line class="member${off}" x1="${a.x}" y1="${a.y}" x2="${b.x}" y2="${b.y}"/>`;
    const cut = 12 / (Math.hypot(b.x - a.x, b.y - a.y) || 1);  // Pfeilspitze vor dem Kreis enden lassen
    return `<line class="share-line${off}" x1="${a.x}" y1="${a.y}" x2="${b.x - (b.x - a.x) * cut}" y2="${b.y - (b.y - a.y) * cut}" marker-end="url(#arrow)"/>`;
  };
  // Anteile zuletzt zeichnen und näher an der Tochter, dort verdeckt sie kein Name der Mutter
  const share = (e) => (!e.share || e.share.percent === null || (state.shares.length > MANY_SHARES && !touches(e)) ? "" : `<text class="share-label${dim(touches(e))}" x="${at.get(e.from).x * 0.4 + at.get(e.to).x * 0.6}" y="${at.get(e.from).y * 0.4 + at.get(e.to).y * 0.6 + 4}">${percentText(e.share.percent)}</text>`);
  const node = (n) => `<g class="${n.kind}${n.key === selected ? " selected" : ""}${dim(near.has(n.key))}" transform="translate(${n.x} ${n.y})"
    data-key="${esc(n.key)}" tabindex="0" role="button" aria-label="${esc(n.name)}"><title>${esc(n.name)}</title>${SHAPES[n.kind](n)}</g>`;
  const plane = (l) => {
    const s = l.height * SLANT;
    return `<path class="plane ${l.kind}-plane" d="M${s} ${l.y} H${width + s} L${width} ${l.y + l.height} H0 Z"/>
      <text class="plane-title" x="${s - 12 * SLANT + 6}" y="${l.y + 20}">${esc(l.title)}</text>`;
  };
  // Von unten nach oben zeichnen: Verbindungen liegen über ihrer unteren Ebene und scheinen durch die oberen hindurch
  const level = new Map(layers.flatMap((l, i) => l.nodes.map((n) => [n.key, i])));
  const drawn = layers.map((l, i) => {
    const own = edges.filter((e) => Math.max(level.get(e.from), level.get(e.to)) === i);
    return plane(l) + own.map(line).join("") + l.nodes.map(node).join("");
  });
  $("graph").innerHTML = `<defs><marker id="arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="8" markerHeight="8" markerUnits="userSpaceOnUse" orient="auto"><path d="M0 0L8 4L0 8z"/></marker></defs>
    ${drawn.reverse().join("")}${edges.map(share).join("")}`;
  drawInfo();
}

function drawInfo() {
  const n = nodes.find((x) => x.key === selected);
  if (!n) { $("graph-info").textContent = "Auf einen Knoten klicken, um seine Verbindungen hervorzuheben."; return; }
  const near = neighbours(n.key), parts = [];
  if (n.kind === "partner") {
    parts.push(...groupable().map((a) => { const own = near.filter((o) => o.kind === "group" && o.attribute === a); return own.length && `${esc(a.name)}: ${own.map((o) => esc(o.name)).join(", ")}`; }),
      ...mothers(n.id).map((s) => `Tochter von ${esc(label(s.parent))} (${percentText(s.percent)})`),
      ...daughters(n.id).map((s) => `Mutter von ${esc(label(s.child))} (${percentText(s.percent)})`),
      ...linkAttributes().map((a) => {
        const own = state.partners.find((p) => p.id === n.id).values[a.id];
        return own && `${esc(a.name)}: ${own.map(linkHtml).join(", ")}`;
      }),
      `<button class="link" type="button" data-open="${n.id}">In der Tabelle öffnen</button>`);
  } else {
    parts.push(esc(n.attribute.name), ...[...n.urls.values()].map((l) => linkHtml({ label: "Link öffnen", url: l.url })));
    parts.push(near.map((o) => esc(o.name)).sort(byName).join(", "));
  }
  $("graph-info").innerHTML = `<strong>${esc(n.name)}</strong> · ${parts.filter(Boolean).join(" · ")}`;
}

export function renderGraph() {
  $("graph-attributes").innerHTML = [...groupable(), ...linkAttributes()].map((a) =>
    `<label class="graph-option"><input type="checkbox" data-layer="${a.id}" ${isShown(a) ? "checked" : ""}> ${esc(a.name)}</label>`).join("");
  $("graph-hint").hidden = groupable().length > 0;
  build();
  buildLayers();
  if (!nodes.some((n) => n.key === selected)) selected = null;
  $("graph-empty").hidden = state.partners.length > 0;
  $("graph-box").hidden = !state.partners.length;
  if (layers.length) layout();
  fit();
  draw();
}

// ---------- Bedienung ----------
function select(key) { selected = selected === key ? null : key; draw(); }

function initPointer(svg) {
  let drag = null;  // { key, x, y, moved }
  svg.addEventListener("pointerdown", (e) => {
    drag = { key: e.target.closest("[data-key]")?.dataset.key, x: e.clientX, y: e.clientY, moved: false };
  });
  svg.addEventListener("pointermove", (e) => {
    if (!drag) return;
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
    if (!drag.moved) {
      if (Math.hypot(dx, dy) < 4) return;
      drag.moved = true;
      svg.setPointerCapture(e.pointerId);
    }
    const scale = 1 / svg.getScreenCTM().a;
    view.x -= dx * scale; view.y -= dy * scale;
    applyView();
    drag.x = e.clientX; drag.y = e.clientY;
  });
  svg.addEventListener("pointerup", () => {
    if (drag && !drag.moved) select(drag.key ?? selected);
    drag = null;
  });
  svg.addEventListener("pointercancel", () => { drag = null; });
  svg.addEventListener("keydown", (e) => {
    const key = e.target.closest("[data-key]")?.dataset.key;
    if (!key || (e.key !== "Enter" && e.key !== " ")) return;
    e.preventDefault();
    select(key);
    [...svg.querySelectorAll("[data-key]")].find((g) => g.dataset.key === key).focus();
  });
}

/** open(id) zeigt einen Geschäftspartner in der Tabelle. */
export function initGraph(open) {
  initPointer($("graph"));
  $("graph-attributes").addEventListener("change", (e) => {
    shown.set(Number(e.target.dataset.layer), e.target.checked);
    renderGraph();
    $("graph-attributes").querySelector(`[data-layer="${e.target.dataset.layer}"]`).focus();
  });
  $("graph-shares").addEventListener("change", renderGraph);
  $("graph-in").addEventListener("click", () => zoom(0.8));
  $("graph-out").addEventListener("click", () => zoom(1.25));
  $("graph-fit").addEventListener("click", fit);
  $("graph-info").addEventListener("click", (e) => { if (e.target.dataset.open) open(Number(e.target.dataset.open)); });
}
