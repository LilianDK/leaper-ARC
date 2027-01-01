"""Radar: Themen und Korrekturen. Die Zuordnung selbst wird bei jedem Abruf neu berechnet.
Was für den Verlauf gespeichert wird, steht in history.py.

Korrekturen gelten für alle Nutzer. Sie hängen am Partner und an der Kennung des Satzes, der Text steht nicht darin. Ändert oder
löscht jemand den Satz, verschwindet auch seine Korrektur.
"""
import json
import re

import topics as analysis
from storage import attributes, history, notes, partners
from storage.base import Conflict, Invalid, NotFound, partner_values, transaction


def _topics(con) -> list[dict]:
    return [{"id": r["id"], "name": r["name"], "words": json.loads(r["words"])}
            for r in con.execute("SELECT * FROM radar_topics ORDER BY position, id")]


def _revision(con) -> int:
    return con.execute("SELECT value FROM meta WHERE key = 'radar_revision'").fetchone()["value"]


def insert_topic(con, name: str, words: list[str], position: int) -> None:
    con.execute("INSERT INTO radar_topics (name, words, position) VALUES (?, ?, ?)",
                (name, json.dumps(words, ensure_ascii=False), position))


def _names(values: dict, people: list[str]) -> frozenset[str]:
    """Wörter aus den Namen der Personen beim Partner."""
    return frozenset(w for key in people for c in values.get(key) or [] for w in re.findall(r"\w+", c["label"].lower()))


def is_source(attribute: dict) -> bool:
    return attribute["type"] == "text" and "beschreibung" in attribute["name"].casefold()


def text_sentences(active: list[dict], values: dict) -> dict[str, str]:
    """Kennung -> Satz aus den Textattributen mit „Beschreibung“ im Namen."""
    return {analysis.key(s): s for a in active if is_source(a) for s in analysis.sentences(values.get(str(a["id"])) or "")}


def note_sentences(con, partner_id: int) -> dict[str, str]:
    rows = con.execute("SELECT text FROM notes WHERE partner_id = ?", (partner_id,))
    return {analysis.key(s): s for r in rows for s in analysis.sentences(r["text"])}


def _sentences(con) -> list[dict]:
    """Alle Sätze aus Notizen und Beschreibungen, je Partner und Herkunft einmal. since = None: Beginn unbekannt."""
    active = attributes.active(con)
    people = [str(a["id"]) for a in active if a["type"] == "contacts"]
    known, found, names = history.since(con), {}, {}
    for n in notes.list_all(con):
        for s in analysis.sentences(n["text"]):
            place = (n["partner_id"], "note", analysis.key(s))
            found.setdefault(place, {"sentence": s, "note_id": n["id"], "attribute": None, "since": known.get(place, n["created_at"])})
    for partner_id, values in partner_values(con):
        names[partner_id] = _names(values, people)
        for a in active:
            if is_source(a):
                for key, s in text_sentences([a], values).items():
                    place = (partner_id, "text", key)
                    found.setdefault(place, {"sentence": s, "note_id": None, "attribute": a["id"], "since": known.get(place)})
    return [{"partner_id": p, "key": k, **s, "names": names[p]} for (p, _, k), s in found.items() if p in names]


def _corrections(con) -> dict[tuple, dict]:
    return {(r["partner_id"], r["sentence"]): {"topic": r["topic_id"], "unsure": False, "caveat": bool(r["caveat"]), "corrected": True}
            for r in con.execute("SELECT * FROM radar_corrections")}


def _match(matcher: analysis.Matcher, sentence: str, names: frozenset[str], is_note: bool) -> dict:
    """caveat ohne Thema gibt es nur bei Notizen: Kritik, die den Partner insgesamt betrifft."""
    topic, unsure = matcher.match(sentence, names, analysis.LEAST_NOTE if is_note else analysis.LEAST)
    caveat = analysis.is_critical(sentence) if is_note else topic is not None and analysis.has_caveat(sentence)
    return {"topic": topic, "unsure": unsure, "caveat": caveat, "corrected": False}


def assign(con, partner_id: int, sentences: dict[str, str]) -> dict[str, tuple[int | None, bool]]:
    """Kennung -> (Thema, Vorbehalt) für Sätze aus der Beschreibung eines Partners, Korrekturen eingerechnet."""
    matcher, corrections = analysis.Matcher(_topics(con)), _corrections(con)
    people = [str(a["id"]) for a in attributes.active(con) if a["type"] == "contacts"]
    names = _names(json.loads(partners.get(con, partner_id)["data"]), people)
    results = {k: corrections.get((partner_id, k)) or _match(matcher, s, names, False) for k, s in sentences.items()}
    return {k: (r["topic"], r["caveat"]) for k, r in results.items()}


def load(con) -> dict:
    topics = _topics(con)
    matcher, corrections, items = analysis.Matcher(topics), _corrections(con), []
    for s in _sentences(con):
        names = s.pop("names")
        items.append({**s, **(corrections.get((s["partner_id"], s["key"])) or _match(matcher, s["sentence"], names, s["note_id"] is not None))})
    orphans = corrections.keys() - {(i["partner_id"], i["key"]) for i in items}  # Satz gibt es nicht mehr
    con.executemany("DELETE FROM radar_corrections WHERE partner_id = ? AND sentence = ?", list(orphans))
    return {"revision": _revision(con), "topics": topics, "items": items, **history.past(con),
            "sources": [a["name"] for a in attributes.active(con) if is_source(a)]}


def read() -> dict:
    with transaction() as con:
        return load(con)


def save_topics(revision: int, wanted: list[dict]) -> dict:
    """Die ganze Liste speichern. Mit einem Thema verschwinden auch die Korrekturen, die darauf zeigen."""
    names = [t["name"].casefold() for t in wanted]
    if len(names) != len(set(names)):
        raise Invalid("Namen der Themen müssen eindeutig sein.")
    with transaction() as con:
        if _revision(con) != revision:
            raise Conflict("Die Themen wurden inzwischen geändert. Bitte die Seite neu laden.")
        existing = {t["id"] for t in _topics(con)}
        kept = [t["id"] for t in wanted if t["id"] is not None]
        if len(kept) != len(set(kept)) or set(kept) - existing:
            raise Invalid("Unbekanntes oder doppeltes Thema.")
        for topic_id in existing - set(kept):
            con.execute("DELETE FROM radar_topics WHERE id = ?", (topic_id,))
            con.execute("DELETE FROM radar_corrections WHERE topic_id = ?", (topic_id,))
            con.execute("DELETE FROM radar_past WHERE topic = ?", (topic_id,))
        for position, t in enumerate(wanted):
            if t["id"] is None:
                insert_topic(con, t["name"], t["words"], position)
            else:
                con.execute("UPDATE radar_topics SET name = ?, words = ?, position = ? WHERE id = ?",
                            (t["name"], json.dumps(t["words"], ensure_ascii=False), position, t["id"]))
        con.execute("UPDATE meta SET value = value + 1 WHERE key = 'radar_revision'")
        return load(con)


def _check_sentence(con, partner_id: int, key: str) -> None:
    partners.get(con, partner_id)
    if not any((s["partner_id"], s["key"]) == (partner_id, key) for s in _sentences(con)):
        raise NotFound("Diesen Satz gibt es nicht mehr. Bitte die Seite neu laden.")


def correct(partner_id: int, key: str, topic: int | None, caveat: bool) -> dict:
    """topic = None: sagt nichts über Kompetenzen. Zusammen mit caveat: Kritik am Partner insgesamt."""
    with transaction() as con:
        _check_sentence(con, partner_id, key)
        if topic is not None and not con.execute("SELECT 1 FROM radar_topics WHERE id = ?", (topic,)).fetchone():
            raise NotFound("Dieses Thema gibt es nicht mehr. Bitte die Seite neu laden.")
        con.execute("INSERT OR REPLACE INTO radar_corrections VALUES (?, ?, ?, ?)", (partner_id, key, topic, caveat))
        return load(con)


def undo(partner_id: int, key: str) -> dict:
    with transaction() as con:
        con.execute("DELETE FROM radar_corrections WHERE partner_id = ? AND sentence = ?", (partner_id, key))
        return load(con)
