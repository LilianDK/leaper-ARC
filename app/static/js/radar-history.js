// Verlauf im Radar: Zustand an einem früheren Tag und Veränderungen zwischen zwei Tagen. Alles gerechnet mit den heutigen Themen,
// damit neue Stichwörter nicht wie eine Entwicklung aussehen. Woher die Zeiträume kommen, steht in storage/history.py.
import { dayOf, shiftDay, today } from "./format.js";
import { state } from "./state.js";
import { TIERS, tiersOf } from "./tiers.js";

const NEVER = "9999-12-31";
const LOWEST = TIERS.length - 1;

/** Zeiträume mit Tagen als Text: ab since (null = unbekannt, gilt von Anfang an) bis vor until. */
function build(radar) {
  const span = (x, partner, more) => ({ partner, since: x.since && dayOf(x.since), until: x.until ? dayOf(x.until) : NEVER, ...more });
  return {
    topics: [
      ...radar.items.filter((i) => i.topic !== null).map((i) => span(i, i.partner_id, { topic: i.topic, note: i.note_id !== null, caveat: i.caveat, sentence: i.sentence })),
      ...radar.past.map((x) => span(x, x.partner_id, { topic: x.topic, note: false, caveat: Boolean(x.caveat), sentence: "" })),
    ],
    documents: [
      ...state.documents.map((d) => ({ partner_id: d.partner_id, kind: d.kind, since: dayOf(d.uploaded_at), until: d.valid_until ? shiftDay(d.valid_until, 1) : NEVER })),
      ...radar.past_documents.map((d) => ({ partner_id: d.partner_id, kind: d.kind, since: dayOf(d.since), until: d.until })),
    ].filter((d) => d.kind !== "other"),
  };
}

const active = (day) => (x) => (x.since === null || x.since <= day) && day < x.until;

/** Ein Eintrag je Partner und Thema. critical: Eine Notiz dazu ist negativ. Ein Vorbehalt geht vor, danach zählt eine Notiz mehr als die Beschreibung. */
function group(spans) {
  const found = new Map();
  for (const s of spans) {
    const id = `${s.partner}-${s.topic}`, e = found.get(id) ?? { id, partner: s.partner, topic: s.topic, kind: "claimed", critical: false, text: "" };
    if (s.caveat && s.note) e.critical = true;
    if (s.caveat) e.kind = "caveat";
    else if (s.note && e.kind === "claimed") e.kind = "proven";
    e.text += ` ${s.sentence}`;
    found.set(id, e);
  }
  return found;
}

export class History {
  constructor(radar) {
    Object.assign(this, build(radar));
    this.names = new Map(radar.topics.map((t) => [t.id, t.name]));
    const now = today();
    /** Tage, an denen sich etwas geändert haben kann */
    this.days = [...new Set([...this.topics, ...this.documents].flatMap((x) => [x.since, x.until]))].filter((d) => d && d <= now).sort();
    this.first = this.days[0] ?? now;
    this.events = this.collect();
  }

  /** source: "", "note" oder "text" */
  entries(day, source = "") {
    return group(this.topics.filter(active(day)).filter((s) => !source || (source === "note") === s.note));
  }

  tiers(day) { return tiersOf(this.documents.filter(active(day))); }

  /** Was sich bei den Einträgen seit dem früheren Tag geändert hat: ID -> { mark, from }. from: Ring vorher */
  changes(from, day, source) {
    const before = this.entries(from, source), after = this.entries(day, source), oldTiers = this.tiers(from), newTiers = this.tiers(day), found = new Map();
    for (const [id, e] of after) {
      const old = before.get(id), a = oldTiers.get(e.partner)?.rank, b = newTiers.get(e.partner)?.rank;
      if (!old) found.set(id, { mark: "new" });
      else if (a !== b) found.set(id, { mark: b < a ? "up" : "down", from: a });
      else if (old.kind !== e.kind) found.set(id, { mark: e.kind });
    }
    return { found, gone: [...before.values()].filter((e) => !after.has(e.id)) };
  }

  /** Alle Veränderungen als Sätze, neueste zuerst: [{ day, partner, text }] */
  collect() {
    const own = new Map();
    const add = (partner, key, x) => { if (!own.has(partner)) own.set(partner, { topics: [], documents: [] }); own.get(partner)[key].push(x); };
    this.topics.forEach((x) => add(x.partner, "topics", x));
    this.documents.forEach((x) => add(x.partner_id, "documents", x));
    const known = new Set(state.partners.map((p) => p.id)), events = [], now = today();
    for (const [partner, { topics, documents }] of own) {
      if (!known.has(partner)) continue;
      const days = [...new Set([...topics, ...documents].flatMap((x) => [x.since, x.until]))].filter((d) => d && d <= now).sort();
      let before = group(topics.filter((x) => x.since === null)), rank = LOWEST;
      for (const day of days) {
        const after = group(topics.filter(active(day))), tier = tiersOf(documents.filter(active(day))).get(partner).rank;
        const say = (text) => events.push({ day, partner, text });
        if (tier !== rank) say(`Stufe ${TIERS[rank]} → ${TIERS[tier]}`);
        for (const [id, e] of after) {
          const old = before.get(id), name = this.names.get(e.topic);
          if (!old) say(`Neu: ${name}${{ proven: ", durch Notiz belegt", claimed: ", laut Beschreibung", caveat: ", mit Vorbehalt" }[e.kind]}`);
          else if (old.kind !== e.kind) say(`${name}: ${{ proven: old.kind === "caveat" ? "kein Vorbehalt mehr" : "jetzt durch Notiz belegt", claimed: "nur noch laut Beschreibung", caveat: "jetzt mit Vorbehalt" }[e.kind]}`);
        }
        for (const [id, e] of before) if (!after.has(id)) say(`Weggefallen: ${this.names.get(e.topic)}`);
        before = after;
        rank = tier;
      }
    }
    return events.sort((a, b) => b.day.localeCompare(a.day));
  }
}
