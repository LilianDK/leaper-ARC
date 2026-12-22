// Graph als Hierarchie: je Stufe eine durchscheinende Ebene, von oben nach unten Industrien, KRITIS, Mütter, Töchter,
// Enkel und weitere Stufen, OPIDs. Die Verbindungen laufen zwischen den Ebenen.
// Die beiden ersten Ja/Nein-Attribute (Industrie A und B) sind gleichrangig: Sie stehen als zwei Säulen nebeneinander,
// Unternehmen aus beiden in der Mitte, wo sich die Säulen überschneiden.
// Unternehmen mit derselben OPID (gleiche Bezeichnung) hängen am selben Knoten.
import { $, esc, linkHtml } from "./dom.js";
import { state } from "./state.js";
import { chooseOnly, exportContacts, filteredPartners, initLinkFilter, isChosen, linkKey, renderLinkFilter } from "./link-filter.js";
import { daughters, label, mothers, numberOf, percentText } from "./shares.js";

const MANY_SHARES = 25;  // darüber stehen Anteile nur am angeklickten Knoten, sonst überdecken sie sich
const shown = new Map(); // Attribut-ID -> Ebene ein- oder ausgeblendet, sobald jemand umgeschaltet hat
let nodes = [], byKey = new Map(), edges = [], layers = [];  // layers: { title, kind, areas, y, height }, oberste zuerst
let pillars = null;    // die beiden Attribute der Säulen oder null
let selected = null;   // Schlüssel des angeklickten Knotens
let view = { x: 0, y: 0, w: 800, h: 520 };

const short = (s) => (s.length > 26 ? `${s.slice(0, 25)}…` : s);
const byName = (a, b) => a.localeCompare(b, "de", { numeric: true });
const groupable = () => state.attributes.filter((a) => a.type === "multi" || a.type === "select");
const linkAttributes = () => state.attributes.filter((a) => a.type === "links");
/** Mehrfachauswahl (z. B. KRITIS-Sektoren) und Links sind anfangs sichtbar, einfache Auswahl (z. B. Art) nicht. */
const isShown = (a) => shown.get(a.id) ?? a.type !== "select";
/** Die beiden Ja/Nein-Attribute für die Säulen. Sie lassen sich nur gemeinsam ausblenden (Schlüssel "pillars"). */
function pillarPair() {
  const two = state.attributes.filter((a) => a.type === "boolean").slice(0, 2);
  return two.length === 2 ? two : [];
}
const pillarsShown = () => shown.get("pillars") ?? true;

// ---------- Daten: Knoten { key, kind: "group" | "partner" | "link", name } und Kanten { from, to, share? } ----------
function build() {
  const values = new Map(), visible = filteredPartners(), partners = visible.map((p) => ({ key: `p${p.id}`, kind: "partner", id: p.id, name: label(p.id) }));
  edges = [];
  const connect = (a, kind, name, partner) => {
    const key = linkKey(a.id, name);
    if (!values.has(key)) values.set(key, { key, kind, name, attribute: a, count: 0, urls: new Map() });
    values.get(key).count += 1;
    edges.push({ from: key, to: partner.key });
    return values.get(key);
  };
  visible.forEach((p, i) => {
    if (pillarsShown()) for (const a of pillarPair()) if (p.values[a.id] === true) connect(a, "group", a.name, partners[i]);
    for (const a of groupable().filter(isShown)) for (const name of [p.values[a.id] ?? []].flat()) connect(a, "group", name, partners[i]);
    for (const a of linkAttributes().filter(isShown)) for (const l of (p.values[a.id] ?? []).filter((x) => isChosen(linkKey(a.id, x.label)))) {
      const node = connect(a, "link", l.label, partners[i]);
      if (l.url) node.urls.set(l.url, l);
    }
  });
  const ids = new Set(visible.map((p) => p.id));
  if ($("graph-shares").checked) edges.push(...state.shares.filter((s) => ids.has(s.parent) && ids.has(s.child)).map((s) => ({ from: `p${s.parent}`, to: `p${s.child}`, share: s })));
  nodes = [...partners, ...values.values()];
  byKey = new Map(nodes.map((n) => [n.key, n]));
}

const nodeOf = (key) => byKey.get(key);

const neighbours = (key) => edges.filter((e) => !e.share && (e.from === key || e.to === key))
  .map((e) => nodeOf(e.from === key ? e.to : e.from));

// ---------- Ebenen ----------
const ROW = 52;                     // Platz je Knotenreihe auf einer Ebene
const HEAD = 34, FOOT = 26, GAP = 48;  // Rand oben (Titel) und unten, Abstand zwischen den Ebenen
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

/** Zwei Säulen gibt es, solange sie eingeblendet sind und mindestens ein Unternehmen zu einer gehört. */
function findPillars() {
  const two = pillarPair();
  return nodes.some((n) => two.includes(n.attribute)) ? two : null;
}

// Zonen von links nach rechts: 0 nur linke Säule, 1 beide, 2 nur rechte Säule, 3 keine von beiden.
const ZONES = 4;
/** Ein Bereich einer Ebene reicht von Zone `from` bis Zone `to`; seine Knoten bleiben darin. */
const area = (list, from = 0, to = ZONES) => ({ nodes: list, from, to });

function partnerAreas(list) {
  if (!pillars) return [area(list)];
  const member = pillars.map((a) => new Set(edges.filter((e) => !e.share && nodeOf(e.from).attribute === a).map((e) => e.to)));
  const zone = (n) => { const [left, right] = member.map((m) => m.has(n.key)); return left && right ? 1 : left ? 0 : right ? 2 : 3; };
  return Array.from({ length: ZONES }, (_, i) => area(list.filter((n) => zone(n) === i), i, i + 1));
}

function buildLayers() {
  const partners = nodes.filter((n) => n.kind === "partner"), grouped = $("graph-shares").checked && state.shares.length > 0;
  const depth = grouped ? depths() : () => 0;
  const levels = [], of = (a) => nodes.filter((n) => n.attribute === a);
  pillars = findPillars();
  partners.forEach((n) => (levels[depth(n.id)] ??= []).push(n));
  const title = (i) => (!grouped ? "Unternehmen" : ["Mütter und eigenständige Unternehmen", "Töchter", "Enkel"][i] ?? `Stufe ${i + 1}`);
  layers = [
    ...(pillars ? [{ kind: "pillars", areas: [area(of(pillars[0]), 0, 1.5), area(of(pillars[1]), 1.5, 3)] }] : []),
    ...groupable().map((a) => ({ title: a.name, kind: "group", areas: [area(of(a))] })),
    ...[...levels.entries()].filter(([, list]) => list)  // Stufen können durch den Filter leer sein
      .map(([i, list]) => ({ title: title(i), kind: "partner", areas: partnerAreas(list) })),
    ...linkAttributes().map((a) => ({ title: a.name, kind: "link", areas: [area(of(a))] })),
  ].filter((l) => l.areas.some((r) => r.nodes.length));
}

// ---------- Anordnung: verbundene Knoten stehen möglichst übereinander. Gleiche Daten ergeben dasselbe Bild. ----------
const PAD = 20;          // Rand links und rechts in einem Bereich
const MIN_PILLAR = 220;  // so breit ist eine Säule mindestens, auch wenn sie leer ist
let zones = [];          // Breite je Zone

/** Waagerechte Lage einer Zonengrenze; 1.5 ist die Mitte der Zone 1 und damit die Grenze zwischen den Säulen. */
const edgeAt = (z) => zones.reduce((sum, w, i) => sum + w * Math.min(1, Math.max(0, z - i)), 0);

/** Zonen so breit machen, dass jeder Bereich seine Knoten in wenigen Reihen fasst. */
function sizeZones() {
  const need = (l, r, most) => (r.nodes.length ? Math.max(Math.min(r.nodes.length, most), Math.ceil(Math.sqrt(r.nodes.length * 2))) * l.cell + 2 * PAD : 0);
  const all = (from, to, most) => Math.max(0, ...layers.flatMap((l) => l.areas.filter((r) => r.from === from && r.to === to).map((r) => need(l, r, most))));
  if (!pillars) { zones = [all(0, ZONES, 6), 0, 0, 0]; return; }
  zones = [0, 1, 2, 3].map((i) => all(i, i + 1, 2));
  zones[0] = Math.max(zones[0], MIN_PILLAR, all(0, 1.5, 3) - zones[1] / 2);
  zones[2] = Math.max(zones[2], MIN_PILLAR, all(1.5, 3, 3) - zones[1] / 2);
  const missing = all(0, ZONES, 6) - edgeAt(ZONES);
  if (missing > 0) { zones[0] += missing / 2; zones[2] += missing / 2; }
}

function layout() {
  const cell = (n) => (n.kind === "partner" ? short(n.name).length * 6.6 : pillWidth(n)) + 18;
  for (const l of layers) l.cell = Math.max(130, ...l.areas.flatMap((r) => r.nodes.map(cell)));
  sizeZones();
  width = edgeAt(ZONES);
  let y = 0;
  for (const l of layers) {
    for (const r of l.areas) {
      r.x = edgeAt(r.from);
      r.width = edgeAt(r.to) - r.x;
      r.rows = Math.ceil(r.nodes.length / Math.max(1, Math.floor((r.width - 2 * PAD + 0.5) / l.cell)));
    }
    l.height = HEAD + Math.max(...l.areas.map((r) => r.rows)) * ROW + FOOT;
    l.y = y;
    y += l.height + GAP;
  }
  const linked = new Map(nodes.map((n) => [n.key, []]));
  for (const e of edges) { linked.get(e.from).push(nodeOf(e.to)); linked.get(e.to).push(nodeOf(e.from)); }
  const place = (l, r) => {
    const used = Math.ceil(r.nodes.length / r.rows), start = r.x + (r.width - used * l.cell) / 2;
    r.nodes.forEach((n, i) => {
      const row = i % r.rows, down = HEAD + (row + 0.35) * ROW;
      n.u = start + (Math.floor(i / r.rows) + 0.5) * l.cell;  // Lage auf der Ebene, ohne Schräge
      n.x = n.u + (l.height - down) * SLANT;
      n.y = l.y + down;
    });
  };
  for (const l of layers) for (const r of l.areas) place(l, r);
  for (let round = 0; round < 12; round++) {
    for (const l of round % 2 ? [...layers].reverse() : layers) for (const r of l.areas) {
      for (const n of r.nodes) {
        const near = linked.get(n.key);
        n.want = near.length ? near.reduce((sum, o) => sum + o.u, 0) / near.length : n.u;
      }
      r.nodes.sort((a, b) => a.want - b.want);
      place(l, r);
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
  const touches = (e) => e.from === selected || e.to === selected;
  const near = new Set([selected, ...edges.filter(touches).flatMap((e) => [e.from, e.to])]);
  const dim = (on) => (selected && !on ? " dim" : "");
  const line = (e) => {
    const a = nodeOf(e.from), b = nodeOf(e.to), off = dim(touches(e));
    if (!e.share) return `<line class="member${off}" x1="${a.x}" y1="${a.y}" x2="${b.x}" y2="${b.y}"/>`;
    const cut = 12 / (Math.hypot(b.x - a.x, b.y - a.y) || 1);  // Pfeilspitze vor dem Kreis enden lassen
    return `<line class="share-line${off}" x1="${a.x}" y1="${a.y}" x2="${b.x - (b.x - a.x) * cut}" y2="${b.y - (b.y - a.y) * cut}" marker-end="url(#arrow)"/>`;
  };
  // Anteile zuletzt zeichnen und näher an der Tochter, dort verdeckt sie kein Name der Mutter
  const share = (e) => (!e.share || e.share.percent === null || (state.shares.length > MANY_SHARES && !touches(e)) ? "" : `<text class="share-label${dim(touches(e))}" x="${nodeOf(e.from).x * 0.4 + nodeOf(e.to).x * 0.6}" y="${nodeOf(e.from).y * 0.4 + nodeOf(e.to).y * 0.6 + 4}">${percentText(e.share.percent)}</text>`);
  const node = (n) => `<g class="${n.kind}${["", " first", " second"][(pillars?.indexOf(n.attribute) ?? -1) + 1]}${n.key === selected ? " selected" : ""}${dim(near.has(n.key))}" transform="translate(${n.x} ${n.y})"
    data-key="${esc(n.key)}" tabindex="0" role="button" aria-label="${esc(n.name)}"><title>${esc(n.name)}</title>${SHAPES[n.kind](n)}</g>`;
  const sheet = (l, kind, from, to) => {
    const s = l.height * SLANT;
    return `<path class="plane ${kind}-plane" d="M${from + s} ${l.y} H${to + s} L${to} ${l.y + l.height} H${from} Z"/>`;
  };
  const heading = (l, text, x) => `<text class="plane-title" x="${x + (l.height - 12) * SLANT + 6}" y="${l.y + 20}">${esc(text)}</text>`;
  const SPLIT = 5;  // halber Spalt zwischen den Säulen auf der Industrie-Ebene
  const plane = (l) => {
    if (l.kind === "pillars") {
      const middle = edgeAt(1.5);
      return sheet(l, "pillar-a", 0, middle - SPLIT) + sheet(l, "pillar-b", middle + SPLIT, edgeAt(3));
    }
    const base = l.kind === "partner" && pillars  // Säulen laufen durch und überschneiden sich in der Mitte
      ? sheet(l, "pillar-a", 0, edgeAt(2)) + sheet(l, "pillar-b", edgeAt(1), edgeAt(3)) + (zones[3] ? sheet(l, "partner", edgeAt(3), width) : "")
      : sheet(l, l.kind, 0, width);
    return base + heading(l, l.title, 0);
  };
  // Beschriftung der Zonen über der obersten Unternehmensebene
  const zoneTitles = () => {
    const l = layers.find((x) => x.kind === "partner");
    if (!pillars) return "";
    return [[1, "in beiden"], [3, "ohne Zuordnung"]].filter(([i]) => zones[i]).map(([i, text]) =>
      `<text class="zone-title" x="${edgeAt(i + 0.5) + l.height * SLANT}" y="${l.y - 8}">${text}</text>`).join("");
  };
  // Von unten nach oben zeichnen: Verbindungen liegen über ihrer unteren Ebene und scheinen durch die oberen hindurch
  const level = new Map(layers.flatMap((l, i) => l.areas.flatMap((r) => r.nodes.map((n) => [n.key, i]))));
  const drawn = layers.map((l, i) => {
    const own = edges.filter((e) => Math.max(level.get(e.from), level.get(e.to)) === i);
    return plane(l) + own.map(line).join("") + l.areas.flatMap((r) => r.nodes).map(node).join("");
  });
  $("graph").innerHTML = `<defs><marker id="arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="8" markerHeight="8" markerUnits="userSpaceOnUse" orient="auto"><path d="M0 0L8 4L0 8z"/></marker></defs>
    ${drawn.reverse().join("")}${edges.map(share).join("")}${zoneTitles()}`;
  drawInfo();
}

function drawInfo() {
  const n = nodes.find((x) => x.key === selected);
  if (!n) { $("graph-info").textContent = "Auf einen Knoten klicken, um seine Verbindungen hervorzuheben."; return; }
  const near = neighbours(n.key), parts = [];
  if (n.kind === "partner") {
    if (n.name !== numberOf(n.id)) parts.push(numberOf(n.id));
    parts.push(...near.filter((o) => pillars?.includes(o.attribute)).map((o) => esc(o.name)));
    parts.push(...groupable().map((a) => { const own = near.filter((o) => o.kind === "group" && o.attribute === a); return own.length && `${esc(a.name)}: ${own.map((o) => esc(o.name)).join(", ")}`; }),
      ...mothers(n.id).map((s) => `Tochter von ${esc(label(s.parent))} (${percentText(s.percent)})`),
      ...daughters(n.id).map((s) => `Mutter von ${esc(label(s.child))} (${percentText(s.percent)})`),
      ...linkAttributes().map((a) => {
        const own = state.partners.find((p) => p.id === n.id).values[a.id];
        return own && `${esc(a.name)}: ${own.map(linkHtml).join(", ")}`;
      }),
      `<button class="link" type="button" data-open="${n.id}">In der Tabelle öffnen</button>`);
  } else {
    if (n.attribute.name !== n.name) parts.push(esc(n.attribute.name));
    parts.push(...[...n.urls.values()].map((l) => linkHtml({ label: "Link öffnen", url: l.url })));
    parts.push(near.map((o) => esc(o.name)).sort(byName).join(", "));
    if (n.kind === "link") parts.push('<button class="link" type="button" data-only>Danach filtern</button>', '<button class="link" type="button" data-contacts>Kontakte als Excel</button>');
  }
  $("graph-info").innerHTML = `<strong>${esc(n.name)}</strong> · ${parts.filter(Boolean).join(" · ")}`;
}

export function renderGraph() {
  const pair = pillarPair();
  const option = (key, name, on) => `<label class="graph-option"><input type="checkbox" data-layer="${key}" ${on ? "checked" : ""}> ${esc(name)}</label>`;
  $("graph-attributes").innerHTML = (pair.length ? option("pillars", pair.map((a) => a.name).join(" / "), pillarsShown()) : "")
    + [...groupable(), ...linkAttributes()].map((a) => option(a.id, a.name, isShown(a))).join("");
  $("graph-hint").hidden = pair.length > 0 || groupable().length > 0;
  renderLinkFilter();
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
  initLinkFilter(renderGraph);
  initPointer($("graph"));
  $("graph-attributes").addEventListener("change", (e) => {
    const { layer } = e.target.dataset;
    shown.set(layer === "pillars" ? layer : Number(layer), e.target.checked);
    renderGraph();
    $("graph-attributes").querySelector(`[data-layer="${e.target.dataset.layer}"]`).focus();
  });
  $("graph-shares").addEventListener("change", renderGraph);
  $("graph-in").addEventListener("click", () => zoom(0.8));
  $("graph-out").addEventListener("click", () => zoom(1.25));
  $("graph-fit").addEventListener("click", fit);
  $("graph-info").addEventListener("click", (e) => {
    const { open: id, only, contacts } = e.target.dataset;
    if (id) open(Number(id));
    if (only !== undefined) { chooseOnly(selected); renderGraph(); }
    if (contacts !== undefined) exportContacts([selected]);
  });
}
