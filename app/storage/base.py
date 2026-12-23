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
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, type TEXT NOT NULL, required INTEGER NOT NULL,
  options TEXT NOT NULL, position INTEGER NOT NULL, active INTEGER NOT NULL DEFAULT 1, depends_on INTEGER);
CREATE TABLE IF NOT EXISTS partners (
  id INTEGER PRIMARY KEY AUTOINCREMENT, data TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1,
  updated_at TEXT NOT NULL, updated_by TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS shares (
  parent INTEGER NOT NULL, child INTEGER NOT NULL, percent REAL, PRIMARY KEY (parent, child));
CREATE TABLE IF NOT EXISTS documents (
  id INTEGER PRIMARY KEY AUTOINCREMENT, partner_id INTEGER NOT NULL, kind TEXT NOT NULL, filename TEXT NOT NULL,
  stored_as TEXT NOT NULL, size INTEGER NOT NULL, valid_until TEXT, uploaded_at TEXT NOT NULL, uploaded_by TEXT NOT NULL,
  url TEXT);
CREATE TABLE IF NOT EXISTS notes (
  id INTEGER PRIMARY KEY AUTOINCREMENT, partner_id INTEGER NOT NULL, text TEXT NOT NULL, author TEXT NOT NULL,
  created_at TEXT, updated_at TEXT, updated_by TEXT, revision INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS releases (
  id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, released_on TEXT NOT NULL, text TEXT NOT NULL,
  revision INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS radar_topics (
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, words TEXT NOT NULL, position INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS radar_corrections (
  partner_id INTEGER NOT NULL, sentence TEXT NOT NULL, topic_id INTEGER, caveat INTEGER NOT NULL, PRIMARY KEY (partner_id, sentence));
CREATE TABLE IF NOT EXISTS radar_since (
  partner_id INTEGER NOT NULL, origin TEXT NOT NULL, sentence TEXT NOT NULL, since TEXT NOT NULL,
  PRIMARY KEY (partner_id, origin, sentence));
CREATE TABLE IF NOT EXISTS radar_past (
  partner_id INTEGER NOT NULL, topic INTEGER NOT NULL, caveat INTEGER NOT NULL, since TEXT, until TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS documents_past (
  partner_id INTEGER NOT NULL, kind TEXT NOT NULL, since TEXT NOT NULL, until TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value INTEGER NOT NULL);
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
