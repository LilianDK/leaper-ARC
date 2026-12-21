// Graph: welche Unternehmen zu welcher Industrie gehören, dazu Konzernverbindungen und OPIDs.
// Unternehmen mit derselben OPID (gleiche Bezeichnung) hängen am selben Knoten.
import { $, esc, linkHtml } from "./dom.js";
import { state } from "./state.js";
import { daughters, label, mothers, percentText } from "./shares.js";

const NONE = "Ohne Angabe";
let groupBy = null;    // ID des Attributs, nach dem gruppiert wird
let nodes = [], edges = [];
let selected = null;   // Schlüssel des angeklickten Knotens
let view = { x: 0, y: 0, w: 800, h: 520 };

const short = (s) => (s.length > 26 ? `${s.slice(0, 25)}…` : s);
const byName = (a, b) => a.localeCompare(b, "de", { numeric: true });
const groupable = () => state.attributes.filter((a) => a.type === "multi" || a.type === "select");
const linkAttributes = () => state.attributes.filter((a) => a.type === "links");
const groupAttribute = () => groupable().find((a) => a.id === groupBy)
  ?? groupable().find((a) => /industrie|branche/i.test(a.name)) ?? groupable()[0];

// ---------- Daten: Knoten { key, kind: "group" | "partner" | "link", name } und Kanten { from, to, share? } ----------
function build(attribute) {
  const groups = new Map(), links = new Map(), partners = [];
  edges = [];
  const connect = (map, key, node, partner) => {
    if (!map.has(key)) map.set(key, { key, count: 0, ...node });
    map.get(key).count += 1;
    edges.push({ from: key, to: partner.key });
  };
  for (const p of state.partners) {
    const partner = { key: `p${p.id}`, kind: "partner", id: p.id, name: label(p.id) };
    partners.push(partner);
    if (attribute) for (const name of [p.values[attribute.id] ?? NONE].flat()) connect(groups, `g${name}`, { kind: "group", name }, partner);
    if ($("graph-links").checked) for (const a of linkAttributes()) for (const l of p.values[a.id] ?? []) {
      const key = `l${a.id}:${l.label.toLowerCase()}`;
      connect(links, key, { kind: "link", name: l.label, attribute: a.name, urls: new Map() }, partner);
      if (l.url) links.get(key).urls.set(l.url, l);
    }
  }
  if ($("graph-shares").checked) edges.push(...state.shares.map((s) => ({ from: `p${s.parent}`, to: `p${s.child}`, share: s })));
  nodes = [...groups.values(), ...partners, ...links.values()];
}

const neighbours = (key) => edges.filter((e) => !e.share && (e.from === key || e.to === key))
  .map((e) => nodes.find((n) => n.key === (e.from === key ? e.to : e.from)));

// ---------- Anordnung: Knoten stoßen sich ab, Kanten ziehen zusammen. Gleiche Daten ergeben dasselbe Bild. ----------
function layout() {
  const at = new Map(nodes.map((n) => [n.key, n]));
  const groups = nodes.filter((n) => n.kind === "group"), radius = 120 + groups.length * 45;
  groups.forEach((n, i) => { const a = (i / groups.length) * 2 * Math.PI; n.x = Math.cos(a) * radius * 1.4; n.y = Math.sin(a) * radius; });
  nodes.filter((n) => n.kind !== "group").forEach((n, i) => {
    const near = neighbours(n.key).filter((o) => o.x !== undefined), a = i * 2.4;  // goldener Winkel, verteilt gleichmäßig
    const mean = (k) => near.reduce((sum, o) => sum + o[k], 0) / (near.length || 1);
    n.x = mean("x") + Math.cos(a) * 90; n.y = mean("y") + Math.sin(a) * 90;
  });
  const steps = Math.round(Math.min(400, Math.max(40, 3e7 / (nodes.length ** 2 || 1))));
  for (let step = 0; step < steps; step++) {
    nodes.forEach((n) => { n.dx = -n.x * 0.012; n.dy = -n.y * 0.02; });
    for (let i = 0; i < nodes.length; i++) for (let j = i + 1; j < nodes.length; j++) {
      const a = nodes[i], b = nodes[j];
      const dx = (a.x - b.x) * 0.6 || 0.1, dy = a.y - b.y || 0.1;  // Beschriftungen sind breit, daher waagerecht mehr Platz
      const square = dx * dx + dy * dy, length = Math.sqrt(square);
      const force = (a.kind === "group" && b.kind === "group" ? 9000 : 4200) / Math.max(square, 200) / length;
      a.dx += dx * force; a.dy += dy * force; b.dx -= dx * force; b.dy -= dy * force;
    }
    for (const e of edges) {
      const a = at.get(e.from), b = at.get(e.to), dx = b.x - a.x, dy = b.y - a.y, length = Math.hypot(dx, dy) || 1;
      const pull = (length - 110) * (e.share ? 0.02 : 0.06) / length;
      a.dx += dx * pull; a.dy += dy * pull; b.dx -= dx * pull; b.dy -= dy * pull;
    }
    const limit = 24 * (1 - step / steps) + 1;
    for (const n of nodes) {
      const scale = Math.min(1, limit / (Math.hypot(n.dx, n.dy) || 1));
      n.x += n.dx * scale; n.y += n.dy * scale;
    }
  }
  separate();
}

/** Platzbedarf eines Knotens samt Beschriftung, relativ zu seinem Mittelpunkt. */
function box(n) {
  if (n.kind === "partner") return { w: Math.max(20, short(n.name).length * 3.4 + 8), top: 14, bottom: 32 };
  return { w: pillText(n).length * 3.6 + 18, top: 20, bottom: 20 };
}

/** Überlappende Knoten auseinanderschieben, jeweils in die Richtung mit dem kürzeren Weg. */
function separate() {
  const boxes = nodes.map(box);
  for (let round = 0; round < 60; round++) {
    let moved = false;
    for (let i = 0; i < nodes.length; i++) for (let j = i + 1; j < nodes.length; j++) {
      const a = nodes[i], b = nodes[j], p = boxes[i], q = boxes[j];
      const overX = p.w + q.w - Math.abs(a.x - b.x);
      const overY = a.y < b.y ? a.y + p.bottom - (b.y - q.top) : b.y + q.bottom - (a.y - p.top);
      if (overX <= 0 || overY <= 0) continue;
      moved = true;
      const axis = overX < overY ? "x" : "y", push = (axis === "x" ? overX : overY) / 2 + 0.5, sign = a[axis] < b[axis] ? -1 : 1;
      a[axis] += sign * push; b[axis] -= sign * push;
    }
    if (!moved) return;
  }
}

function fit() {
  if (!nodes.length) return;
  const xs = nodes.map((n) => n.x), ys = nodes.map((n) => n.y);
  const x = Math.min(...xs) - 110, y = Math.min(...ys) - 40;
  view = { x, y, w: Math.max(...xs) + 110 - x, h: Math.max(...ys) + 45 - y };
  const least = 640;  // wenige Knoten nicht riesig zeigen
  if (view.w < least) { view.x -= (least - view.w) / 2; view.w = least; }
  applyView();
}

const applyView = () => $("graph").setAttribute("viewBox", `${view.x} ${view.y} ${view.w} ${view.h}`);

function zoom(factor) {
  view = { x: view.x + view.w * (1 - factor) / 2, y: view.y + view.h * (1 - factor) / 2, w: view.w * factor, h: view.h * factor };
  applyView();
}

// ---------- Zeichnen ----------
const pillText = (n) => (n.kind === "group" ? `${short(n.name)} · ${n.count}` : short(n.name));
const pill = (n) => { const text = pillText(n), w = text.length * 7.2 + 24; return `<rect x="${-w / 2}" y="-14" width="${w}" height="28" rx="${n.kind === "group" ? 14 : 4}"/><text y="4">${esc(text)}</text>`; };
const SHAPES = {
  group: pill,
  link: pill,
  partner: (n) => `<circle r="8"/><text y="23">${esc(short(n.name))}</text>`,
};

function draw() {
  const at = new Map(nodes.map((n) => [n.key, n]));
  const touches = (e) => e.from === selected || e.to === selected;
  const near = new Set([selected, ...edges.filter(touches).flatMap((e) => [e.from, e.to])]);
  const dim = (on) => (selected && !on ? " dim" : "");
  const line = (e) => {
    const a = at.get(e.from), b = at.get(e.to), off = dim(touches(e));
    if (!e.share) return `<line class="member${off}" x1="${a.x}" y1="${a.y}" x2="${b.x}" y2="${b.y}"/>`;
    const cut = 13 / (Math.hypot(b.x - a.x, b.y - a.y) || 1);  // Pfeilspitze vor dem Kreis enden lassen
    return `<line class="share-line${off}" x1="${a.x}" y1="${a.y}" x2="${b.x - (b.x - a.x) * cut}" y2="${b.y - (b.y - a.y) * cut}" marker-end="url(#arrow)"/>`;
  };
  // Anteile zuletzt zeichnen und näher an der Tochter, dort verdeckt sie kein Name der Mutter
  const share = (e) => (!e.share || e.share.percent === null ? "" : `<text class="share-label${dim(touches(e))}" x="${at.get(e.from).x * 0.4 + at.get(e.to).x * 0.6}" y="${at.get(e.from).y * 0.4 + at.get(e.to).y * 0.6 + 4}">${percentText(e.share.percent)}</text>`);
  const node = (n) => `<g class="${n.kind}${n.key === selected ? " selected" : ""}${dim(near.has(n.key))}" transform="translate(${n.x} ${n.y})"
    data-key="${esc(n.key)}" tabindex="0" role="button" aria-label="${esc(n.name)}"><title>${esc(n.name)}</title>${SHAPES[n.kind](n)}</g>`;
  $("graph").innerHTML = `<defs><marker id="arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="8" markerHeight="8" markerUnits="userSpaceOnUse" orient="auto"><path d="M0 0L8 4L0 8z"/></marker></defs>
    ${edges.map(line).join("")}${nodes.map(node).join("")}${edges.map(share).join("")}`;
  drawInfo();
}

function drawInfo() {
  const n = nodes.find((x) => x.key === selected);
  if (!n) { $("graph-info").textContent = "Auf einen Knoten klicken, um seine Verbindungen hervorzuheben."; return; }
  const near = neighbours(n.key), parts = [];
  if (n.kind === "partner") {
    parts.push(near.filter((o) => o.kind === "group").map((o) => esc(o.name)).join(", "),
      ...mothers(n.id).map((s) => `Tochter von ${esc(label(s.parent))} (${percentText(s.percent)})`),
      ...daughters(n.id).map((s) => `Mutter von ${esc(label(s.child))} (${percentText(s.percent)})`),
      ...linkAttributes().map((a) => {
        const own = state.partners.find((p) => p.id === n.id).values[a.id];
        return own && `${esc(a.name)}: ${own.map(linkHtml).join(", ")}`;
      }),
      `<button class="link" type="button" data-open="${n.id}">In der Tabelle öffnen</button>`);
  } else {
    if (n.kind === "link") parts.push(esc(n.attribute), ...[...n.urls.values()].map((l) => linkHtml({ label: "Link öffnen", url: l.url })));
    parts.push(near.map((o) => esc(o.name)).sort(byName).join(", "));
  }
  $("graph-info").innerHTML = `<strong>${esc(n.name)}</strong> · ${parts.filter(Boolean).join(" · ")}`;
}

export function renderGraph() {
  const attribute = groupAttribute(), links = linkAttributes();
  $("graph-group").innerHTML = groupable().map((a) => `<option value="${a.id}" ${a === attribute ? "selected" : ""}>${esc(a.name)}</option>`).join("");
  $("graph-hint").hidden = Boolean(attribute);
  $("graph-links").parentElement.hidden = !links.length;
  $("graph-links-name").textContent = links.map((a) => a.name).join(", ");
  build(attribute);
  if (!nodes.some((n) => n.key === selected)) selected = null;
  $("graph-empty").hidden = state.partners.length > 0;
  $("graph-box").hidden = !state.partners.length;
  layout();
  fit();
  draw();
}

// ---------- Bedienung ----------
function select(key) { selected = selected === key ? null : key; draw(); }

function initPointer(svg) {
  let drag = null;  // { key, node, x, y, moved }
  svg.addEventListener("pointerdown", (e) => {
    const key = e.target.closest("[data-key]")?.dataset.key;
    drag = { key, node: nodes.find((n) => n.key === key), x: e.clientX, y: e.clientY, moved: false };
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
    if (drag.node) { drag.node.x += dx * scale; drag.node.y += dy * scale; draw(); }
    else { view.x -= dx * scale; view.y -= dy * scale; applyView(); }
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
  $("graph-group").addEventListener("change", (e) => { groupBy = Number(e.target.value); selected = null; renderGraph(); });
  $("graph-shares").addEventListener("change", renderGraph);
  $("graph-links").addEventListener("change", renderGraph);
  $("graph-in").addEventListener("click", () => zoom(0.8));
  $("graph-out").addEventListener("click", () => zoom(1.25));
  $("graph-fit").addEventListener("click", fit);
  $("graph-info").addEventListener("click", (e) => { if (e.target.dataset.open) open(Number(e.target.dataset.open)); });
}
