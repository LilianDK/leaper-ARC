// Radar zeichnen: Themen als Sektoren, Stufen als Ringe (innen Platin). Jeder Punkt ist ein Partner in einem Thema.
import { esc } from "./dom.js";

const RINGS = [0, 0.4, 0.61, 0.81, 1];  // Grenzen der Ringe, die inneren sind breiter, weil sie weniger Fläche haben
const RIM = 26;                          // Platz für die Namen der Themen am Rand
const at = (r, angle) => [r * Math.cos(angle), r * Math.sin(angle)];

/** Name, soweit er auf den Bogen passt: ganz, nur bis zum „&“ oder abgeschnitten. */
function shorten(name, length) {
  const most = Math.floor(length / 7.4);
  if (name.length <= most) return name;
  const first = name.split(/ (?:&|und) /)[0];
  return first.length <= most ? first : `${first.slice(0, Math.max(1, most - 1))}…`;
}

/** Punkte einer Zelle verteilen, bis sie sich nicht mehr berühren. dots bekommen x und y. */
function spread(dots, inner, outer, middle, width, r) {
  const least = inner ? inner + r + 2 : r * 3;
  dots.forEach((d, i) => [d.x, d.y] = at(inner + (outer - inner) * (i % 2 ? 0.72 : 0.32), middle + width * (0.7 * (i + 0.5) / dots.length - 0.35)));
  for (let round = 0; round < 200; round++) {
    let moved = false;
    for (let i = 1; i < dots.length; i++) for (let j = 0; j < i; j++) {
      const a = dots[i], b = dots[j], dx = a.x - b.x || 0.1, dy = a.y - b.y, far = Math.hypot(dx, dy), missing = 2 * r + 3 - far;
      if (missing <= 0.1) continue;
      const push = missing / 2 / far;
      a.x += dx * push; a.y += dy * push; b.x -= dx * push; b.y -= dy * push;
      moved = true;
    }
    for (const d of dots) {  // in der Zelle halten
      const far = Math.min(Math.max(Math.hypot(d.x, d.y), least), outer - r - 2);
      const turn = Math.atan2(d.y, d.x) - middle, off = Math.atan2(Math.sin(turn), Math.cos(turn));
      const most = Math.max(0, width / 2 - Math.asin(Math.min(0.95, (r + 2) / far)));
      [d.x, d.y] = at(far, middle + Math.min(Math.max(off, -most), most));
    }
    if (!moved) return;
  }
}

/** Halber Durchmesser, bei dem auch die vollste Zelle reicht. */
function radius(cells, R, width) {
  const fits = Object.values(cells).map((c) => {
    const area = width / 2 * R * R * (RINGS[c[0].ring + 1] ** 2 - RINGS[c[0].ring] ** 2);
    return Math.sqrt(area / c.length / 8);
  });
  return Math.max(3, Math.min(R > 230 ? 12 : 8.5, ...fits));
}

/** topics: Namen der Sektoren, rings: Namen der Ringe von innen, dots: [{ topic, ring, kind, number, label, dim, selected, id }] */
export function draw(svg, { topics, rings, dots }) {
  const size = svg.clientWidth;
  if (!size) return;
  const R = size / 2 - RIM, width = 2 * Math.PI / topics.length, start = -Math.PI / 2;
  const cells = Object.groupBy ? Object.groupBy(dots, (d) => `${d.ring}-${d.topic}`)
    : dots.reduce((all, d) => { (all[`${d.ring}-${d.topic}`] ??= []).push(d); return all; }, {});
  const r = radius(cells, R, width);
  for (const cell of Object.values(cells)) {
    const { ring, topic } = cell[0];
    spread(cell, RINGS[ring] * R, RINGS[ring + 1] * R, start + (topic + 0.5) * width, width, r);
  }

  const circles = rings.map((_, i) => `<circle class="ring ring-${i}" r="${RINGS[i + 1] * R}"/>`).reverse();
  const sectors = topics.map((name, i) => {
    const from = start + i * width, to = from + width, low = Math.sin(from + width / 2) > 0.05;  // unten läuft die Schrift andersherum
    const rim = R + (low ? 19 : 8), [a, b] = low ? [to, from] : [from, to];
    const [x, y] = at(R, from);
    return `<line x2="${x}" y2="${y}"/><path id="radar-arc-${i}" d="M${at(rim, a)}A${rim} ${rim} 0 ${width > Math.PI ? 1 : 0} ${low ? 0 : 1} ${at(rim, b)}"/>
      <text class="sector"><title>${esc(name)}</title><textPath href="#radar-arc-${i}" startOffset="50%">${esc(shorten(name, rim * width))}</textPath></text>`;
  });
  const points = dots.map((d) => `<g class="dot ${d.kind}${d.dim ? " dim" : ""}${d.selected ? " selected" : ""}" data-dot="${d.id}" role="button" tabindex="${d.dim ? -1 : 0}"
      aria-label="${esc(d.label)}" transform="translate(${d.x} ${d.y})"><title>${esc(d.label)}</title>
      <circle class="halo" r="${Math.max(r + 3, 8)}"/><circle class="mark" r="${r}"/>${r >= 7 ? `<text font-size="${d.number.length > 2 ? r * 0.85 : r}">${d.number}</text>` : ""}</g>`);
  const names = rings.map((name, i) => `<text class="ring-name" y="${-RINGS[i + 1] * R + 15}">${name}</text>`);
  svg.setAttribute("viewBox", `${-size / 2} ${-size / 2} ${size} ${size}`);
  svg.innerHTML = [...circles, ...sectors, ...points, ...names].join("");
}
