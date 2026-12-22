// Graph als Hierarchie: je Stufe eine durchscheinende Ebene, von oben nach unten Industrien, KRITIS, Mütter, Töchter,
// Enkel und weitere Stufen, OPIDs. Die Verbindungen laufen zwischen den Ebenen.
// Die beiden ersten Ja/Nein-Attribute (Industrie A und B) sind gleichrangig: Sie stehen als zwei Säulen nebeneinander,
// Unternehmen aus beiden in der Mitte, wo sich die Säulen überschneiden.
// Unternehmen mit derselben OPID (gleiche Bezeichnung) hängen am selben Knoten.
import { $, esc, linkHtml } from "./dom.js";
import { state } from "./state.js";
import { buildGraph, groupable, isShown, neighbours, pillarPair, pillarsShown, showLayer } from "./graph-data.js";
import { layout, SLANT } from "./graph-layout.js";
import { graphSvg } from "./graph-draw.js";
import { chooseOnly, exportContacts, initLinkFilter, linkAttributes, renderLinkFilter } from "./link-filter.js";
import { daughters, label, mothers, numberOf, percentText } from "./shares.js";

let graph = null;      // Knoten und Kanten aus graph-data.js
let picture = null;    // ihre Anordnung aus graph-layout.js
let selected = null;   // Schlüssel des angeklickten Knotens
let view = { x: 0, y: 0, w: 800, h: 520 };

const byName = (a, b) => a.localeCompare(b, "de", { numeric: true });

// ---------- Ausschnitt ----------
function fit() {
  const { layers, width, height } = picture;
  if (!layers.length) return;
  const slant = Math.max(...layers.map((l) => l.height)) * SLANT;
  view = { x: -16, y: -16, w: width + slant + 32, h: height + 32 };
  applyView();
}

const applyView = () => $("graph").setAttribute("viewBox", `${view.x} ${view.y} ${view.w} ${view.h}`);

function zoom(factor) {
  view = { x: view.x + view.w * (1 - factor) / 2, y: view.y + view.h * (1 - factor) / 2, w: view.w * factor, h: view.h * factor };
  applyView();
}

// ---------- Anzeige ----------
function draw() {
  $("graph").innerHTML = graphSvg(graph, picture, selected);
  drawInfo();
}

function drawInfo() {
  const n = graph.nodeOf(selected);
  if (!n) { $("graph-info").textContent = "Auf einen Knoten klicken, um seine Verbindungen hervorzuheben."; return; }
  const near = neighbours(graph, n.key), { pillars } = graph, parts = [];
  if (n.kind === "partner") {
    if (n.name !== numberOf(n.id)) parts.push(numberOf(n.id));
    parts.push(...near.filter((o) => pillars?.includes(o.attribute)).map((o) => esc(o.name)));
    parts.push(
      ...groupable().map((a) => {
        const own = near.filter((o) => o.attribute === a);
        return own.length && `${esc(a.name)}: ${own.map((o) => esc(o.name)).join(", ")}`;
      }),
      ...mothers(n.id).map((s) => `Tochter von ${esc(label(s.parent))} (${percentText(s.percent)})`),
      ...daughters(n.id).map((s) => `Mutter von ${esc(label(s.child))} (${percentText(s.percent)})`),
      ...linkAttributes().map((a) => {
        const own = state.partners.find((p) => p.id === n.id).values[a.id];
        return own && `${esc(a.name)}: ${own.map(linkHtml).join(", ")}`;
      }),
      `<button class="link" type="button" data-open="${n.id}">In der Tabelle öffnen</button>`,
    );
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
  const withShares = $("graph-shares").checked;
  graph = buildGraph(withShares);
  picture = layout(graph, withShares);
  if (!graph.nodeOf(selected)) selected = null;
  $("graph-empty").hidden = state.partners.length > 0;
  $("graph-box").hidden = !state.partners.length;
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
    showLayer(layer === "pillars" ? layer : Number(layer), e.target.checked);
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
