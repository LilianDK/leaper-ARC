"""Radar: Themen und Korrekturen. Die Zuordnung selbst wird bei jedem Abruf neu berechnet und nirgends gespeichert.

Korrekturen gelten für alle Nutzer. Sie hängen am Partner und an der Kennung des Satzes, der Text steht nicht darin. Ändert oder
löscht jemand den Satz, verschwindet auch seine Korrektur.
"""
import json
import re

import topics as analysis
from storage import attributes, notes, partners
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


def _sentences(con) -> list[dict]:
    """Alle Sätze, aus Textattributen mit „Beschreibung“ im Namen und aus Notizen. Doppelte eines Partners nur einmal, Notiz zuerst."""
    active = attributes.active(con)
    texts = [a for a in active if is_source(a)]
    people = [str(a["id"]) for a in active if a["type"] == "contacts"]
    found, names = {}, {}
    for n in notes.list_all(con):
        for s in analysis.sentences(n["text"]):
            found.setdefault((n["partner_id"], analysis.key(s)), {"sentence": s, "note_id": n["id"], "attribute": None})
    for partner_id, values in partner_values(con):
        names[partner_id] = _names(values, people)
        for a in texts:
            for s in analysis.sentences(values.get(str(a["id"])) or ""):
                found.setdefault((partner_id, analysis.key(s)), {"sentence": s, "note_id": None, "attribute": a["id"]})
    return [{"partner_id": p, "key": k, **s, "names": names[p]} for (p, k), s in found.items() if p in names]


def is_source(attribute: dict) -> bool:
    return attribute["type"] == "text" and "beschreibung" in attribute["name"].casefold()


def load(con) -> dict:
    topics = _topics(con)
    matcher = analysis.Matcher(topics)
    corrections = {(r["partner_id"], r["sentence"]): r for r in con.execute("SELECT * FROM radar_corrections")}
    items = []
    for s in _sentences(con):
        topic, unsure = matcher.match(s["sentence"], s.pop("names"))
        item = {**s, "topic": topic, "unsure": unsure, "caveat": topic is not None and analysis.has_caveat(s["sentence"]), "corrected": False}
        if c := corrections.pop((s["partner_id"], s["key"]), None):
            item |= {"topic": c["topic_id"], "unsure": False, "caveat": bool(c["caveat"]), "corrected": True}
        items.append(item)
    con.executemany("DELETE FROM radar_corrections WHERE partner_id = ? AND sentence = ?", list(corrections))  # Satz gibt es nicht mehr
    return {"revision": _revision(con), "topics": topics, "items": items,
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
    """topic = None: gehört nicht in den Radar."""
    with transaction() as con:
        _check_sentence(con, partner_id, key)
        if topic is not None and not con.execute("SELECT 1 FROM radar_topics WHERE id = ?", (topic,)).fetchone():
            raise NotFound("Dieses Thema gibt es nicht mehr. Bitte die Seite neu laden.")
        con.execute("INSERT OR REPLACE INTO radar_corrections VALUES (?, ?, ?, ?)", (partner_id, key, topic, caveat and topic is not None))
        return load(con)


def undo(partner_id: int, key: str) -> dict:
    with transaction() as con:
        con.execute("DELETE FROM radar_corrections WHERE partner_id = ? AND sentence = ?", (partner_id, key))
        return load(con)
