// Daten des Graphen: welche Ebenen gezeigt werden, Knoten und Kanten
import { state } from "./state.js";
import { filteredPartners, isChosen, linkAttributes, linkKey } from "./link-filter.js";
import { label } from "./shares.js";

const shown = new Map();  // Attribut-ID -> Ebene ein- oder ausgeblendet, sobald jemand umgeschaltet hat

export const groupable = () => state.attributes.filter((a) => a.type === "multi" || a.type === "select");
/** Mehrfachauswahl (z. B. KRITIS-Sektoren) und Links sind anfangs sichtbar, einfache Auswahl (z. B. Art) nicht. */
export const isShown = (a) => shown.get(a.id) ?? a.type !== "select";
/** Die beiden Ja/Nein-Attribute für die Säulen. Sie lassen sich nur gemeinsam ausblenden (Schlüssel "pillars"). */
export function pillarPair() {
  const two = state.attributes.filter((a) => a.type === "boolean").slice(0, 2);
  return two.length === 2 ? two : [];
}
export const pillarsShown = () => shown.get("pillars") ?? true;

/** Ebene ein- oder ausblenden. key: Attribut-ID oder "pillars" */
export const showLayer = (key, on) => shown.set(key, on);

/** Zwei Säulen gibt es, solange sie eingeblendet sind und mindestens ein Unternehmen zu einer gehört. */
function findPillars(nodes) {
  const two = pillarPair();
  return nodes.some((n) => two.includes(n.attribute)) ? two : null;
}

/** Knoten { key, kind: "group" | "partner" | "link", name } und Kanten { from, to, share? }, dazu die beiden Attribute der
 *  Säulen oder null. withShares: Beteiligungen als Kanten zwischen Unternehmen */
export function buildGraph(withShares) {
  const values = new Map(), visible = filteredPartners();
  const partners = visible.map((p) => ({ key: `p${p.id}`, kind: "partner", id: p.id, name: label(p.id) }));
  const edges = [];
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
  if (withShares) edges.push(...state.shares.filter((s) => ids.has(s.parent) && ids.has(s.child))
    .map((s) => ({ from: `p${s.parent}`, to: `p${s.child}`, share: s })));
  const nodes = [...partners, ...values.values()], byKey = new Map(nodes.map((n) => [n.key, n]));
  return { nodes, edges, pillars: findPillars(nodes), nodeOf: (key) => byKey.get(key) };
}

/** Knoten, die ohne Beteiligungen mit diesem verbunden sind. */
export const neighbours = ({ edges, nodeOf }, key) => edges.filter((e) => !e.share && (e.from === key || e.to === key))
  .map((e) => nodeOf(e.from === key ? e.to : e.from));
