// Anordnung des Graphen: Ebenen, Säulen und die Lage jedes Knotens. Gleiche Daten ergeben dasselbe Bild.
import { state } from "./state.js";
import { groupable } from "./graph-data.js";
import { linkAttributes } from "./link-filter.js";
import { mothers } from "./shares.js";

const ROW = 52;                        // Platz je Knotenreihe auf einer Ebene
const HEAD = 34, FOOT = 26, GAP = 48;  // Rand oben (Titel) und unten, Abstand zwischen den Ebenen
export const SLANT = 0.6;              // Schräge der Ebenen
const PAD = 20;                        // Rand links und rechts in einem Bereich
const MIN_PILLAR = 220;                // so breit ist eine Säule mindestens, auch wenn sie leer ist

const short = (s) => (s.length > 26 ? `${s.slice(0, 25)}…` : s);
/** Beschriftung eines Knotens. Von ihr hängt ab, wie viel Platz er braucht. */
export const nodeText = (n) => (n.kind === "group" ? `${short(n.name)} · ${n.count}` : short(n.name));
export const pillWidth = (n) => nodeText(n).length * 7.2 + 24;

// ---------- Ebenen ----------
/** Stufe im Konzern: 0 ohne Mutter, sonst eine unter der tiefsten Mutter. Kreise verhindert das Backend. */
function depths() {
  const known = new Map();
  const depth = (id) => {
    if (!known.has(id)) known.set(id, Math.max(-1, ...mothers(id).map((s) => depth(s.parent))) + 1);
    return known.get(id);
  };
  return depth;
}

// Zonen von links nach rechts: 0 nur linke Säule, 1 beide, 2 nur rechte Säule, 3 keine von beiden.
const ZONES = 4;

/** Ein Bereich einer Ebene reicht von Zone `from` bis Zone `to`; seine Knoten bleiben darin. */
const area = (list, from = 0, to = ZONES) => ({ nodes: list, from, to });

function partnerAreas(list, { edges, pillars, nodeOf }) {
  if (!pillars) return [area(list)];
  const member = pillars.map((a) => new Set(edges.filter((e) => !e.share && nodeOf(e.from).attribute === a).map((e) => e.to)));
  const zone = (n) => {
    const [left, right] = member.map((m) => m.has(n.key));
    if (left && right) return 1;
    return left ? 0 : right ? 2 : 3;
  };
  return Array.from({ length: ZONES }, (_, i) => area(list.filter((n) => zone(n) === i), i, i + 1));
}

/** Ebenen { title, kind, areas }, oberste zuerst. grouped: Unternehmen nach ihrer Stufe im Konzern trennen */
function buildLayers(graph, grouped) {
  const { nodes, pillars } = graph, partners = nodes.filter((n) => n.kind === "partner");
  const depth = grouped ? depths() : () => 0;
  const levels = [], of = (a) => nodes.filter((n) => n.attribute === a);
  partners.forEach((n) => (levels[depth(n.id)] ??= []).push(n));
  const title = (i) => (!grouped ? "Unternehmen" : ["Mütter und eigenständige Unternehmen", "Töchter", "Enkel"][i] ?? `Stufe ${i + 1}`);
  return [
    ...(pillars ? [{ kind: "pillars", areas: [area(of(pillars[0]), 0, 1.5), area(of(pillars[1]), 1.5, 3)] }] : []),
    ...groupable().map((a) => ({ title: a.name, kind: "group", areas: [area(of(a))] })),
    ...[...levels.entries()].filter(([, list]) => list)  // Stufen können durch den Filter leer sein
      .map(([i, list]) => ({ title: title(i), kind: "partner", areas: partnerAreas(list, graph) })),
    ...linkAttributes().map((a) => ({ title: a.name, kind: "link", areas: [area(of(a))] })),
  ].filter((l) => l.areas.some((r) => r.nodes.length));
}

// ---------- Anordnung: verbundene Knoten stehen möglichst übereinander ----------
/** Waagerechte Lage einer Zonengrenze; 1.5 ist die Mitte der Zone 1 und damit die Grenze zwischen den Säulen. */
export const edgeAt = (zones, z) => zones.reduce((sum, w, i) => sum + w * Math.min(1, Math.max(0, z - i)), 0);

/** Breite je Zone, so dass jeder Bereich seine Knoten in wenigen Reihen fasst. */
function zoneWidths(layers, pillars) {
  const need = (l, r, most) => (r.nodes.length ? Math.max(Math.min(r.nodes.length, most), Math.ceil(Math.sqrt(r.nodes.length * 2))) * l.cell + 2 * PAD : 0);
  const all = (from, to, most) => Math.max(0, ...layers.flatMap((l) => l.areas.filter((r) => r.from === from && r.to === to).map((r) => need(l, r, most))));
  if (!pillars) return [all(0, ZONES, 6), 0, 0, 0];
  const zones = [0, 1, 2, 3].map((i) => all(i, i + 1, 2));
  zones[0] = Math.max(zones[0], MIN_PILLAR, all(0, 1.5, 3) - zones[1] / 2);
  zones[2] = Math.max(zones[2], MIN_PILLAR, all(1.5, 3, 3) - zones[1] / 2);
  const missing = all(0, ZONES, 6) - edgeAt(zones, ZONES);
  if (missing > 0) { zones[0] += missing / 2; zones[2] += missing / 2; }
  return zones;
}

/** Jeder Knoten rückt mehrmals zur Mitte seiner Nachbarn, abwechselnd von oben nach unten und zurück. */
function placeNodes(layers, nodes, edges, nodeOf) {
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

/** Jedem Knoten x und y geben, jeder Ebene y und height. Ergibt { layers, zones, width, height }. */
export function layout(graph, withShares) {
  const { nodes, edges, pillars, nodeOf } = graph, layers = buildLayers(graph, withShares && state.shares.length > 0);
  const cell = (n) => (n.kind === "partner" ? nodeText(n).length * 6.6 : pillWidth(n)) + 18;
  for (const l of layers) l.cell = Math.max(130, ...l.areas.flatMap((r) => r.nodes.map(cell)));
  const zones = zoneWidths(layers, pillars);
  let y = 0;
  for (const l of layers) {
    for (const r of l.areas) {
      r.x = edgeAt(zones, r.from);
      r.width = edgeAt(zones, r.to) - r.x;
      r.rows = Math.ceil(r.nodes.length / Math.max(1, Math.floor((r.width - 2 * PAD + 0.5) / l.cell)));
    }
    l.height = HEAD + Math.max(...l.areas.map((r) => r.rows)) * ROW + FOOT;
    l.y = y;
    y += l.height + GAP;
  }
  placeNodes(layers, nodes, edges, nodeOf);
  return { layers, zones, width: edgeAt(zones, ZONES), height: y - GAP };
}
