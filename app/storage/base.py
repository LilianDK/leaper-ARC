"""SQLite-Datei im Datenordner: Schema, Transaktion, Fehler und was mehrere Bereiche brauchen."""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

import config

DB_FILE = Path(config.DATA_DIR) / "leaper.db"
SCHEMA = """
CREATE TABLE IF NOT EXISTS attributes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,  -- Kennung des Attributs
  name TEXT NOT NULL,  -- Name des Attributs
  type TEXT NOT NULL,  -- Art des Werts, z. B. Text oder Auswahl
  required INTEGER NOT NULL,  -- 1 = Pflichtfeld
  options TEXT NOT NULL,  -- Werte zur Auswahl (JSON)
  position INTEGER NOT NULL,  -- Platz in der Reihenfolge
  active INTEGER NOT NULL DEFAULT 1,  -- 0 = ausgeblendet, Werte bleiben erhalten
  depends_on INTEGER  -- Ja/Nein-Attribut, von dem dieses abhängt
);
CREATE TABLE IF NOT EXISTS partners (
  id INTEGER PRIMARY KEY AUTOINCREMENT,  -- Kennung des Partners
  data TEXT NOT NULL,  -- Werte je Attribut-Kennung (JSON)
  version INTEGER NOT NULL DEFAULT 1,  -- Stand, zählt bei jeder Änderung hoch
  updated_at TEXT NOT NULL,  -- Zeitpunkt der letzten Änderung
  updated_by TEXT NOT NULL  -- wer zuletzt geändert hat
);
CREATE TABLE IF NOT EXISTS shares (
  parent INTEGER NOT NULL,  -- Muttergesellschaft
  child INTEGER NOT NULL,  -- Tochtergesellschaft
  percent REAL,  -- Anteil in Prozent, NULL = unbekannt
  PRIMARY KEY (parent, child)
);
CREATE TABLE IF NOT EXISTS documents (
  id INTEGER PRIMARY KEY AUTOINCREMENT,  -- Kennung des Dokuments
  partner_id INTEGER NOT NULL,  -- Partner, zu dem der Eintrag gehört
  kind TEXT NOT NULL,  -- Art des Dokuments
  filename TEXT NOT NULL,  -- Name des Dokuments
  stored_as TEXT NOT NULL,  -- Name der gespeicherten Datei, nur bei Dateien bis Version 1.3.0
  size INTEGER NOT NULL,  -- Größe der Datei in Byte, nur bei Dateien bis Version 1.3.0
  valid_until TEXT,  -- gültig bis, NULL = unbefristet
  uploaded_at TEXT NOT NULL,  -- Zeitpunkt, zu dem es eingetragen wurde
  uploaded_by TEXT NOT NULL,  -- wer es eingetragen hat
  url TEXT  -- Link oder Pfad zum Dokument
);
CREATE TABLE IF NOT EXISTS notes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,  -- Kennung der Notiz
  partner_id INTEGER NOT NULL,  -- Partner, zu dem der Eintrag gehört
  text TEXT NOT NULL,  -- Text der Notiz
  author TEXT NOT NULL,  -- wer sie geschrieben hat
  created_at TEXT,  -- Zeitpunkt, zu dem sie geschrieben wurde
  updated_at TEXT,  -- Zeitpunkt der letzten Änderung
  updated_by TEXT,  -- wer sie zuletzt geändert hat
  revision INTEGER NOT NULL DEFAULT 1  -- Stand, zählt bei jeder Änderung hoch
);
CREATE TABLE IF NOT EXISTS releases (
  id INTEGER PRIMARY KEY AUTOINCREMENT,  -- Kennung der Release Note
  title TEXT NOT NULL,  -- Titel der Release Note
  released_on TEXT NOT NULL,  -- Datum der Veröffentlichung
  text TEXT NOT NULL,  -- Text der Release Note
  revision INTEGER NOT NULL DEFAULT 1  -- Stand, zählt bei jeder Änderung hoch
);
CREATE TABLE IF NOT EXISTS radar_topics (
  id INTEGER PRIMARY KEY AUTOINCREMENT,  -- Kennung des Themas
  name TEXT NOT NULL,  -- Name des Themas
  words TEXT NOT NULL,  -- Wörter, an denen das Thema erkannt wird (JSON)
  position INTEGER NOT NULL  -- Platz in der Reihenfolge
);
CREATE TABLE IF NOT EXISTS radar_corrections (
  partner_id INTEGER NOT NULL,  -- Partner, zu dem der Eintrag gehört
  sentence TEXT NOT NULL,  -- Prüfsumme des Satzes
  topic_id INTEGER,  -- richtiges Thema, NULL = gehört nicht in den Radar
  caveat INTEGER NOT NULL,  -- 1 = mit Vorbehalt
  PRIMARY KEY (partner_id, sentence)
);
CREATE TABLE IF NOT EXISTS radar_since (
  partner_id INTEGER NOT NULL,  -- Partner, zu dem der Eintrag gehört
  origin TEXT NOT NULL,  -- woher der Satz stammt: text = Beschreibung, note = Notiz
  sentence TEXT NOT NULL,  -- Prüfsumme des Satzes
  since TEXT NOT NULL,  -- Zeitpunkt, seit dem der Satz dort steht
  PRIMARY KEY (partner_id, origin, sentence)
);
CREATE TABLE IF NOT EXISTS radar_past (
  partner_id INTEGER NOT NULL,  -- Partner, zu dem der Eintrag gehört
  topic INTEGER NOT NULL,  -- Thema, zu dem der Satz gehörte
  caveat INTEGER NOT NULL,  -- 1 = mit Vorbehalt
  since TEXT,  -- Zeitpunkt, seit dem der Satz dort stand, NULL = unbekannt
  until TEXT NOT NULL  -- Zeitpunkt, zu dem er entfernt wurde
);
CREATE TABLE IF NOT EXISTS documents_past (
  partner_id INTEGER NOT NULL,  -- Partner, zu dem der Eintrag gehört
  kind TEXT NOT NULL,  -- Art des Dokuments
  since TEXT NOT NULL,  -- Zeitpunkt, zu dem es eingetragen wurde
  until TEXT NOT NULL  -- Zeitpunkt, bis zu dem es galt
);
CREATE TABLE IF NOT EXISTS meta (
  key TEXT PRIMARY KEY,  -- Name des Werts, z. B. revision oder review_months
  value INTEGER NOT NULL  -- Wert, z. B. ein Zähler oder eine Zahl von Monaten
);
"""


class Conflict(Exception):
    """Der Stand hat sich inzwischen geändert, oder vorhandene Werte passen nicht zur Änderung."""


class Invalid(Exception):
    """Eingaben passen nicht zu den Attributen."""


class NotFound(Exception):
    pass


class Forbidden(Exception):
    """Angemeldet, aber ohne Recht an diesem Eintrag."""


@contextmanager
def transaction():
    """Eine Transaktion. BEGIN IMMEDIATE, damit Prüfen und Schreiben nicht von anderen unterbrochen werden."""
    con = sqlite3.connect(DB_FILE, timeout=10, isolation_level=None)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA secure_delete = ON")  # Gelöschtes auch in der Datei überschreiben, es sind Personendaten
    try:
        con.execute("BEGIN IMMEDIATE")
        yield con
        con.execute("COMMIT")
    except BaseException:
        if con.in_transaction:
            con.execute("ROLLBACK")
        raise
    finally:
        con.close()


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def bump_revision(con) -> None:
    """Neuer Stand der Attribute: Wer sie gerade bearbeitet, muss neu laden."""
    con.execute("UPDATE meta SET value = value + 1 WHERE key = 'revision'")


def partner_values(con) -> list[tuple[int, dict]]:
    """(Partner-ID, Werte) aller Partner. Schlüssel der Werte ist die Attribut-ID als Text."""
    return [(r["id"], json.loads(r["data"])) for r in con.execute("SELECT id, data FROM partners ORDER BY id").fetchall()]


def store_values(con, partner_id: int, values: dict) -> None:
    """Werte ersetzen, ohne den Eintrag einem Nutzer zuzuschreiben, etwa bei Umstellungen."""
    con.execute("UPDATE partners SET data = ?, version = version + 1 WHERE id = ?",
                (json.dumps(values, ensure_ascii=False), partner_id))
