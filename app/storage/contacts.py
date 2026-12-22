"""Personen in Attributen vom Typ „contacts“: Wann hat zuletzt jemand geprüft, ob die Angaben noch stimmen?

checked_at und checked_by stehen beim Eintrag selbst und verschwinden deshalb mit ihm. Nur das Backend setzt sie.
Einträge aus der Zeit vor 1.9.0 haben beides nicht: Für sie gilt die letzte Änderung des Geschäftspartners.
"""
import json
import re

from storage import partners
from storage.attributes import active, list_all
from storage.base import NotFound, now, transaction

MONTHS = 12  # so lange gilt eine Prüfung, bis ein Admin etwas anderes einstellt


def _index(contacts: list[dict], label: str, email: str) -> int:
    for i, c in enumerate(contacts):
        if (c["label"], c["email"]) == (label, email):
            return i
    raise NotFound("Diese Person steht nicht mehr beim Geschäftspartner. Bitte die Seite neu laden.")


def with_check(contacts: list[dict], checked_at: str, checked_by: str) -> list[dict]:
    """Fehlende Prüfangaben ergänzen."""
    return [{"checked_at": checked_at, "checked_by": checked_by, **c} for c in contacts]


def stamp(attributes: list[dict], data: dict, before: dict, updated_at: str, updated_by: str, user: str) -> dict:
    """Vor dem Speichern: Unveränderte Personen behalten ihre letzte Prüfung, neue und geänderte gelten als gerade geprüft."""
    stamped = dict(data)
    for key in (str(a["id"]) for a in attributes if a["type"] == "contacts"):
        old = {(c["label"], c["email"]): c for c in with_check(before.get(key) or [], updated_at, updated_by)}
        if data.get(key):
            stamped[key] = [old.get((c["label"], c["email"])) or
                            {"label": c["label"], "email": c["email"], "checked_at": now(), "checked_by": user} for c in data[key]]
    return stamped


def _load(con, partner_id: int, attribute_id: int) -> tuple[dict, list[dict]]:
    row = partners.get(con, partner_id)
    if not any(a["id"] == attribute_id and a["type"] == "contacts" for a in active(con)):
        raise NotFound("Dieses Attribut gibt es nicht mehr. Bitte die Seite neu laden.")
    data = json.loads(row["data"])
    return data, data.get(str(attribute_id)) or []


def confirm(partner_id: int, attribute_id: int, label: str, email: str, user: str) -> dict:
    """„Noch aktuell“. Ändert keine Angaben, deshalb bleiben Version und letzte Änderung des Partners stehen."""
    with transaction() as con:
        data, contacts = _load(con, partner_id, attribute_id)
        i = _index(contacts, label, email)
        contacts[i] = {**contacts[i], "checked_at": now(), "checked_by": user}
        con.execute("UPDATE partners SET data = ? WHERE id = ?", (json.dumps(data, ensure_ascii=False), partner_id))
        return partners.load(con, partner_id)


def delete(partner_id: int, attribute_id: int, label: str, email: str, user: str) -> dict:
    """Person endgültig entfernen, auch aus den ausgeblendeten Attributen dieses Partners, etwa „Ansprechpartner (Text)“."""
    with transaction() as con:
        data, contacts = _load(con, partner_id, attribute_id)
        row = partners.get(con, partner_id)
        # Die anderen Personen behalten ihr bisheriges Datum, auch wenn der Partner gleich als geändert gilt
        data = stamp(list_all(con), data, data, row["updated_at"], row["updated_by"], user)
        contacts = data.get(str(attribute_id)) or []
        contacts.pop(_index(contacts, label, email))
        data[str(attribute_id)] = contacts or None
        for a in list_all(con):
            if not a["active"] and data.get(str(a["id"])):
                data[str(a["id"])] = _without(data[str(a["id"])], a["type"], label, email)
        con.execute("UPDATE partners SET data = ?, version = version + 1, updated_at = ?, updated_by = ? WHERE id = ?",
                    (json.dumps(data, ensure_ascii=False), now(), user, partner_id))
        return partners.load(con, partner_id)


def _without(value, kind: str, label: str, email: str):
    """Wert eines ausgeblendeten Attributs ohne diese Person. Texte, in denen sie vorkommt, fallen ganz weg.

    Einzelne Wörter wie „Einkauf“ sucht das nicht in Texten: Sie stehen dort oft, ohne dass die Person gemeint ist.
    """
    if kind == "contacts":
        return [c for c in value if c["label"].casefold() != label.casefold()] or None
    if kind == "text" and any(re.search(rf"(?<!\w){re.escape(t)}(?!\w)", value, re.I) for t in (label, email) if " " in t or "@" in t):
        return None
    return value


def review_months(con) -> int:
    row = con.execute("SELECT value FROM meta WHERE key = 'review_months'").fetchone()
    return row["value"] if row else MONTHS


def set_review_months(months: int) -> None:
    with transaction() as con:
        con.execute("INSERT INTO meta VALUES ('review_months', ?) ON CONFLICT (key) DO UPDATE SET value = excluded.value", (months,))
