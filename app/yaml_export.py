"""Geschäftspartner als YAML-Datei: alle Angaben je Partner samt Dokumenten und Notizen, dazu die Beteiligungen."""
from datetime import datetime

import yaml

from tiers import tiers
from value_types import DOCUMENT_KINDS, as_date

# Der C-Teil von PyYAML ist deutlich schneller, fehlt aber auf manchen Systemen
Dumper = getattr(yaml, "CSafeDumper", yaml.SafeDumper)


def _value(value, kind: str):
    if value is None:
        return None
    if kind == "date":
        return as_date(value)
    if kind == "links":
        return [{"bezeichnung": v["label"], "link": v["url"] or None} for v in value]
    if kind == "contacts":
        return [{"name": v["label"], "email": v["email"] or None} for v in value]
    return value


def _document(d: dict) -> dict:
    """Bis 1.3.0 hochgeladene Dateien haben keinen Link und keinen Pfad."""
    return {"art": DOCUMENT_KINDS[d["kind"]], "bezeichnung": d["filename"], "link_oder_pfad": d["url"],
            "gueltig_bis": as_date(d["valid_until"]) if d["valid_until"] else None}


def _note(n: dict) -> dict:
    """Aus einem früheren Textfeld übernommene Notizen haben weder Autor noch Datum."""
    return {"text": n["text"], "autor": n["author"] or None, "datum": datetime.fromisoformat(n["created_at"]) if n["created_at"] else None}


def build_yaml(attributes: list[dict], partners: list[dict], shares: list[dict], documents: list[dict], notes: list[dict]) -> bytes:
    tier, numbers = tiers(documents), {p["id"]: p["number"] for p in partners}
    own, noted = {p["id"]: [] for p in partners}, {p["id"]: [] for p in partners}
    for d in documents:
        own[d["partner_id"]].append(_document(d))
    for n in notes:
        noted[n["partner_id"]].append(_note(n))
    content = {
        "stand": datetime.now().replace(microsecond=0),
        "geschaeftspartner": [{
            "id": p["number"],
            "stufe": tier.get(p["id"], "Stein"),
            "attribute": {a["name"]: _value(p["values"][a["id"]], a["type"]) for a in attributes},
            "dokumente": own[p["id"]],
            "notizen": noted[p["id"]],
        } for p in partners],
        "beteiligungen": [{"mutter": numbers[s["parent"]], "tochter": numbers[s["child"]], "anteil_prozent": s["percent"]} for s in shares],
    }
    return yaml.dump(content, Dumper=Dumper, allow_unicode=True, sort_keys=False, width=1000).encode()
