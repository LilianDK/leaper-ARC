"""Datenbank anlegen und ältere Stände umstellen.

Jede Umstellung läuft genau einmal, gemerkt in der Tabelle meta. Danach entscheidet der Admin: Was er umbenennt oder
entfernt, kommt nicht zurück. Werte gehen dabei nie verloren, abgelöste Attribute bleiben ausgeblendet erhalten.
"""
import sqlite3
from pathlib import Path

from storage import attributes, base, radar
from storage.base import bump_revision, partner_values, store_values, transaction
from value_types import contacts_from_text, convert

# Je Version eine Datei <Version>.txt: erste Zeile das Datum (JJJJ-MM-TT), danach der Text
RELEASE_NOTES = Path(__file__).parent.parent / "release_notes"

DEFAULT_ATTRIBUTES = [
    ("Name", "text", True, []),
    ("Art", "select", False, ["Kunde", "Lieferant", "Partner"]),
    ("Ansprechpartner", "contacts", False, []),
    ("Telefon", "text", False, []),
    ("Ort", "text", False, []),
]
# Seit 1.1.0. Kommen auch in vorhandene Installationen, aber nur einmal: Danach entscheidet der Admin.
ATTRIBUTES_1_1 = [
    ("Industrie A", "boolean", False, []),  # Platzhalternamen, der Admin benennt beide um
    ("Industrie B", "boolean", False, []),
    ("OPID", "links", False, []),
]
# Bis 1.3.0 waren Industrie A und B Mehrfachauswahlen mit diesen Branchen
INDUSTRIES = ["Automobil", "Energie", "Finanzen", "Gesundheit", "Handel", "IT und Telekommunikation", "Logistik",
              "Maschinenbau", "Öffentlicher Sektor"]
# Seit 1.4.0. Sektoren nach § 4 Abs. 1 KRITIS-Dachgesetz, der Admin kann die Liste ändern
KRITIS = ("KRITIS-Sektoren", "multi", False, [
    "Energie", "Transport und Verkehr", "Finanzwesen", "Sozialversicherung und Grundsicherung", "Gesundheitswesen", "Wasser",
    "Ernährung", "Informationstechnik und Telekommunikation", "Weltraum", "Siedlungsabfallentsorgung"])

# Seit 1.10.0. Vorschläge für die Themen des Radars, der Admin ändert sie
RADAR_TOPICS = {
    "KI & Sprachmodelle": ["künstliche Intelligenz", "KI-Training", "Sprachmodell", "Chatbot", "neuronales Netz", "Bilderkennung",
        "Spracherkennung", "Modelle trainieren"],
    "Cloud & Betrieb": ["Cloud", "Server", "Rechenzentrum", "Kubernetes", "Cluster", "Hosting", "Netzwerk", "Software-Betrieb"],
    "IT-Sicherheit": ["Cybersicherheit", "Angriff", "Schwachstelle", "Penetrationstest", "Verschlüsselung", "Kryptografie",
        "Informationssicherheit"],
    "Daten & Prognosen": ["Datenanalyse", "Statistik", "Datenbank", "Prognose", "Auswertung", "Daten", "Bericht"],
    "Robotik & Sensorik": ["Roboter", "Drohne", "Sensor", "Kamera", "Radar", "Lidar", "Sonar", "autonomes Fahrzeug"],
    "Fertigung & Konstruktion": ["Bauteil", "Fräsen", "Schweißen", "Konstruktion", "Maschine", "Metall", "Werkstatt", "3D-Druck"],
    "Geodaten & Satelliten": ["Satellit", "Satellitenbild", "Karte", "Vermessung", "Gelände", "Luftbild", "Umwelt"],
    "Logistik & Wartung": ["Transport", "Lager", "Versand", "Spedition", "Lieferung", "Ersatzteil", "Wartung", "Instandhaltung"],
}


def init() -> None:
    """Läuft bei jedem Start."""
    base.DB_FILE.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(base.DB_FILE)
    con.executescript(base.SCHEMA)
    con.close()
    with transaction() as con:
        _add_column(con, "documents", "url", "TEXT")  # seit 1.3.0
        _add_column(con, "attributes", "depends_on", "INTEGER")  # seit 1.5.0
        if _once(con, "revision"):
            _add_defaults(con, DEFAULT_ATTRIBUTES)
        if _once(con, "attributes_1_1"):
            _add_defaults(con, ATTRIBUTES_1_1)
        if _once(con, "attributes_1_4"):
            _industries_to_boolean(con)
            if not any("kritis" in a["name"].casefold() for a in attributes.list_all(con)):  # auch kein selbst angelegtes
                _add_defaults(con, [KRITIS])
        if _once(con, "attributes_1_5"):
            _merge_contacts(con)
            _add_internal_contacts(con)
        if _once(con, "notes_1_6"):
            _texts_to_notes(con)
        if _once(con, "radar_revision"):  # zugleich der Stand der Themen
            for position, (name, words) in enumerate(RADAR_TOPICS.items()):
                radar.insert_topic(con, name, words, position)
        _add_release_notes(con)


def _once(con, key: str) -> bool:
    """True beim ersten Aufruf mit diesem Schlüssel, danach nie wieder."""
    return con.execute("INSERT OR IGNORE INTO meta VALUES (?, 1)", (key,)).rowcount > 0


def _add_column(con, table: str, column: str, kind: str) -> None:
    if column not in {r["name"] for r in con.execute(f"PRAGMA table_info({table})")}:
        con.execute(f"ALTER TABLE {table} ADD COLUMN {column} {kind}")


def _position(con, attribute_id: int) -> int:
    return con.execute("SELECT position FROM attributes WHERE id = ?", (attribute_id,)).fetchone()["position"]


def _retire(con, attribute_id: int, name: str) -> None:
    """Attribut ausblenden. Der Admin kann es unter diesem Namen wiederherstellen."""
    con.execute("UPDATE attributes SET name = ?, active = 0 WHERE id = ?", (name, attribute_id))


def _add_defaults(con, defaults: list[tuple]) -> None:
    existing = attributes.list_all(con)
    names = {a["name"].casefold() for a in existing}
    for position, (name, kind, required, options) in enumerate(defaults, len(existing)):
        if name.casefold() not in names:
            attributes.insert(con, {"name": name, "type": kind, "required": required, "options": options}, position)
    bump_revision(con)


def _industries_to_boolean(con) -> None:
    """Industrie A und B sind ab 1.4.0 Ja/Nein. Wer dort Branchen eingetragen hatte, bekommt „Ja“.

    Die Branchen selbst bleiben in einem ausgeblendeten Attribut erhalten, das der Admin wiederherstellen kann.
    """
    old = [a for a in attributes.active(con) if a["type"] == "multi" and "kritis" not in a["name"].casefold()
           and (a["name"].casefold() in ("industrie a", "industrie b") or a["options"] == INDUSTRIES)][:2]
    for a in old:
        used = [(partner_id, data) for partner_id, data in partner_values(con) if data.get(str(a["id"]))]
        if not used:
            con.execute("UPDATE attributes SET type = 'boolean', options = '[]' WHERE id = ?", (a["id"],))
            continue
        position = _position(con, a["id"])
        _retire(con, a["id"], f"{a['name']} (Branchen)")
        new = attributes.insert(con, {**a, "type": "boolean", "options": []}, position)
        for partner_id, data in used:
            data[str(new)] = True
            store_values(con, partner_id, data)
    if old:
        bump_revision(con)


def _merge_contacts(con) -> None:
    """Seit 1.5.0 hat ein Partner mehrere Ansprechpartner mit E-Mail. Die Textfelder „Ansprechpartner“ und „E-Mail“ werden
    dafür zusammengeführt. Die alten Felder bleiben ausgeblendet erhalten, sofern etwas darin stand."""
    texts = {a["name"].casefold(): a for a in attributes.active(con) if a["type"] == "text"}
    names, emails = texts.get("ansprechpartner"), texts.get("e-mail") or texts.get("email")
    if names is None:
        return
    old = [a for a in (names, emails) if a]
    rows = partner_values(con)
    position = _position(con, names["id"])
    for a in old:
        if any(data.get(str(a["id"])) for _, data in rows):
            _retire(con, a["id"], f"{a['name']} (Text)")
        else:
            con.execute("DELETE FROM attributes WHERE id = ?", (a["id"],))
    new = attributes.insert(con, {**names, "type": "contacts"}, position)
    for partner_id, data in rows:
        texts = [data.get(str(a["id"])) if a else None for a in (names, emails)]
        if any(texts):
            data[str(new)] = convert(contacts_from_text(*texts), {"type": "contacts"})
            store_values(con, partner_id, data)
    bump_revision(con)


def _add_internal_contacts(con) -> None:
    """„Interne Kontakte“ direkt hinter den Ansprechpartnern, sonst am Ende. Gibt es den Namen schon, passiert nichts."""
    existing = attributes.list_all(con)
    if any(a["name"].casefold() == "interne kontakte" for a in existing):
        return
    after = next((a["id"] for a in existing if a["active"] and a["type"] == "contacts"), None)
    position = _position(con, after) + 1 if after else len(existing)
    con.execute("UPDATE attributes SET position = position + 1 WHERE position >= ?", (position,))
    attributes.insert(con, {"name": "Interne Kontakte", "type": "contacts", "required": False, "options": []}, position)
    bump_revision(con)


def _texts_to_notes(con) -> None:
    """Seit 1.6.0 gibt es Notizen als Zettel. Bisherige Textfelder mit „Notiz“ im Namen werden je Partner zum ersten Zettel,
    ohne Autor und Datum, weil beides nicht bekannt ist. Die Felder selbst bleiben als entfernte Attribute erhalten."""
    old = [a for a in attributes.active(con) if a["type"] == "text" and "notiz" in a["name"].casefold()]
    rows = partner_values(con)
    for a in old:
        _retire(con, a["id"], a["name"])
        for partner_id, data in rows:
            if text := data.get(str(a["id"])):
                con.execute("INSERT INTO notes (partner_id, text, author) VALUES (?, ?, '')", (partner_id, text))
    if old:
        bump_revision(con)


def _add_release_notes(con) -> None:
    """Mitgelieferte Release Notes eintragen, jede nur einmal. Danach gehören sie dem Admin: Was er ändert oder löscht, bleibt
    so. Gibt es unter dem Titel schon einen eigenen Eintrag, hat der Vorrang."""
    for file in sorted(RELEASE_NOTES.glob("*.txt")):
        if not _once(con, f"release_{file.stem}"):
            continue
        released_on, text = file.read_text(encoding="utf-8").split("\n", 1)
        if not con.execute("SELECT 1 FROM releases WHERE title = ?", (file.stem,)).fetchone():
            con.execute("INSERT INTO releases (title, released_on, text) VALUES (?, ?, ?)", (file.stem, released_on, text.strip()))
