"""Verlauf im Radar: Was wusste die App wann?

Das meiste folgt aus vorhandenen Daten: Notizen tragen ihr Datum, Dokumente den Tag der Eintragung und das Ablaufdatum. Der Verlauf wird
daraus bei jedem Abruf mit den heutigen Themen gerechnet. Neue Stichwörter sehen deshalb nie wie eine Entwicklung aus.

Gespeichert wird nur, was sonst verloren ginge, seit 1.11.0 und ohne Texte:
  radar_since     seit wann ein Satz in der Beschreibung oder in einer geänderten Notiz steht (Prüfsumme und Zeitpunkt)
  radar_past      Thema und Zeitraum von Sätzen, die jemand aus der Beschreibung genommen hat
  documents_past  Art und Zeitraum gelöschter Dokumente
Gelöschte Notizen hinterlassen nichts, auch nicht im Verlauf.
"""
from storage import radar
from storage.base import now


def since(con) -> dict[tuple, str]:
    return {(r["partner_id"], r["origin"], r["sentence"]): r["since"] for r in con.execute("SELECT * FROM radar_since")}


def past(con) -> dict:
    return {"past": [dict(r) for r in con.execute("SELECT * FROM radar_past ORDER BY since, topic")],
            "past_documents": [dict(r) for r in con.execute("SELECT * FROM documents_past ORDER BY since")]}


def _forget(con, partner_id: int, origin: str, key: str) -> None:
    con.execute("DELETE FROM radar_since WHERE partner_id = ? AND origin = ? AND sentence = ?", (partner_id, origin, key))


def track(con, partner_id: int, origin: str, before: dict[str, str], after: dict[str, str]) -> None:
    """Nach dem Ändern: before und after sind die Sätze vorher und nachher, je Kennung der Text."""
    moment, known = now(), since(con)
    gone = {k: s for k, s in before.items() if k not in after}
    if gone and origin == "text":  # eine geänderte Notiz gilt als berichtigt, eine geänderte Beschreibung als neuer Stand
        for key, (topic, caveat) in radar.assign(con, partner_id, gone).items():
            start = known.get((partner_id, origin, key))
            if topic is not None and (start is None or start[:10] < moment[:10]):  # am selben Tag berichtigt zählt nicht
                con.execute("INSERT INTO radar_past VALUES (?, ?, ?, ?, ?)", (partner_id, topic, caveat, start, moment))
    for key in gone:
        _forget(con, partner_id, origin, key)
    con.executemany("INSERT OR IGNORE INTO radar_since VALUES (?, ?, ?, ?)",
                    [(partner_id, origin, key, moment) for key in after if key not in before])


def document_deleted(con, document: dict) -> None:
    """Damit eine frühere Stufe sichtbar bleibt, wenn jemand abgelaufene Verträge aufräumt."""
    today = now()[:10]
    until = min(document["valid_until"] or today, today)
    if document["kind"] != "other" and document["uploaded_at"][:10] < today:
        con.execute("INSERT INTO documents_past VALUES (?, ?, ?, ?)", (document["partner_id"], document["kind"], document["uploaded_at"], until))


def partner_deleted(con, partner_id: int) -> None:
    for table in ("radar_since", "radar_past", "documents_past"):
        con.execute(f"DELETE FROM {table} WHERE partner_id = ?", (partner_id,))
