"""Speicher der App: eine SQLite-Datei im Datenordner, je Bereich ein Modul.

  base.py        Schema, Transaktion, Fehler
  migrations.py  anlegen und ältere Stände umstellen
  attributes.py, partners.py, shares.py, documents.py, notes.py, radar.py, history.py, releases.py
  table.py       alles zusammen für Tabelle und Export
"""
from storage import attributes, contacts, documents, history, notes, partners, radar, releases, shares, table
from storage.base import Conflict, Forbidden, Invalid, NotFound
from storage.migrations import init
