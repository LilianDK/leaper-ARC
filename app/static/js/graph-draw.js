// Zeichnen des Graphen als SVG
import { esc } from "./dom.js";
import { state } from "./state.js";
import { edgeAt, nodeText, pillWidth, SLANT } from "./graph-layout.js";
import { percentText } from "./shares.js";

const MANY_SHARES = 25;  // darüber stehen Anteile nur am angeklickten Knoten, sonst überdecken sie sich
const SPLIT = 5;         // halber Spalt zwischen den Säulen auf der Industrie-Ebene

const pill = (n) => { const w = pillWidth(n); return `<rect x="${-w / 2}" y="-14" width="${w}" height="28" rx="${n.kind === "group" ? 14 : 4}"/><text y="4">${esc(nodeText(n))}</text>`; };
const SHAPES = {
  group: pill,
  link: pill,
  partner: (n) => `<circle r="7"/><text y="21">${esc(nodeText(n))}</text>`,
};

/** Inhalt des SVG. picture: Ergebnis von layout(), selected: Schlüssel des angeklickten Knotens oder null */
export function graphSvg({ edges, pillars, nodeOf }, { layers, zones, width }, selected) {
  const edge = (z) => edgeAt(zones, z);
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
  const share = (e) => {
    if (!e.share || e.share.percent === null || (state.shares.length > MANY_SHARES && !touches(e))) return "";
    const a = nodeOf(e.from), b = nodeOf(e.to);
    return `<text class="share-label${dim(touches(e))}" x="${a.x * 0.4 + b.x * 0.6}" y="${a.y * 0.4 + b.y * 0.6 + 4}">${percentText(e.share.percent)}</text>`;
  };
  const node = (n) => `<g class="${n.kind}${["", " first", " second"][(pillars?.indexOf(n.attribute) ?? -1) + 1]}${n.key === selected ? " selected" : ""}${dim(near.has(n.key))}" transform="translate(${n.x} ${n.y})"
    data-key="${esc(n.key)}" tabindex="0" role="button" aria-label="${esc(n.name)}"><title>${esc(n.name)}</title>${SHAPES[n.kind](n)}</g>`;
  const sheet = (l, kind, from, to) => {
    const s = l.height * SLANT;
    return `<path class="plane ${kind}-plane" d="M${from + s} ${l.y} H${to + s} L${to} ${l.y + l.height} H${from} Z"/>`;
  };
  const heading = (l, text, x) => `<text class="plane-title" x="${x + (l.height - 12) * SLANT + 6}" y="${l.y + 20}">${esc(text)}</text>`;
  const plane = (l) => {
    if (l.kind === "pillars") {
      const middle = edge(1.5);
      return sheet(l, "pillar-a", 0, middle - SPLIT) + sheet(l, "pillar-b", middle + SPLIT, edge(3));
    }
    const base = l.kind === "partner" && pillars  // Säulen laufen durch und überschneiden sich in der Mitte
      ? sheet(l, "pillar-a", 0, edge(2)) + sheet(l, "pillar-b", edge(1), edge(3)) + (zones[3] ? sheet(l, "partner", edge(3), width) : "")
      : sheet(l, l.kind, 0, width);
    return base + heading(l, l.title, 0);
  };
  // Beschriftung der Zonen über der obersten Unternehmensebene
  const zoneTitles = () => {
    const l = layers.find((x) => x.kind === "partner");
    if (!pillars) return "";
    return [[1, "in beiden"], [3, "ohne Zuordnung"]].filter(([i]) => zones[i]).map(([i, text]) =>
      `<text class="zone-title" x="${edge(i + 0.5) + l.height * SLANT}" y="${l.y - 8}">${text}</text>`).join("");
  };
  // Von unten nach oben zeichnen: Verbindungen liegen über ihrer unteren Ebene und scheinen durch die oberen hindurch
  const level = new Map(layers.flatMap((l, i) => l.areas.flatMap((r) => r.nodes.map((n) => [n.key, i]))));
  const drawn = layers.map((l, i) => {
    const own = edges.filter((e) => Math.max(level.get(e.from), level.get(e.to)) === i);
    return plane(l) + own.map(line).join("") + l.areas.flatMap((r) => r.nodes).map(node).join("");
  });
  return `<defs><marker id="arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="8" markerHeight="8" markerUnits="userSpaceOnUse" orient="auto"><path d="M0 0L8 4L0 8z"/></marker></defs>
    ${drawn.reverse().join("")}${edges.map(share).join("")}${zoneTitles()}`;
}
