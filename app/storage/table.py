"""Alles, was Tabelle und Export brauchen."""
from storage import attributes, contacts, documents, notes, partners, shares
from storage.base import transaction


def load() -> dict:
    """In einer Transaktion gelesen, damit Spalten und Werte immer zusammenpassen."""
    with transaction() as con:
        schema = attributes.schema(con)
        return {**schema, "partners": partners.list_all(con, schema["attributes"]), "shares": shares.list_all(con),
                "documents": documents.list_all(con), "notes": notes.list_all(con),
                "review_months": contacts.review_months(con)}
