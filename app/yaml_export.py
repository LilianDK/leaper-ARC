"""Geschäftspartner als YAML-Datei: alle Angaben je Partner samt Dokumenten und Notizen, dazu die Beteiligungen."""
from collections import defaultdict
from datetime import datetime

import yaml

from tiers import LOWEST, tiers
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
            "gueltig_bis": as_date(d["valid_until"])}


def _note(n: dict) -> dict:
    """Aus einem früheren Textfeld übernommene Notizen haben weder Autor noch Datum."""
    return {"text": n["text"], "autor": n["author"] or None,
            "datum": datetime.fromisoformat(n["created_at"]) if n["created_at"] else None}


def _by_partner(items: list[dict], convert) -> dict[int, list[dict]]:
    grouped = defaultdict(list)
    for item in items:
        grouped[item["partner_id"]].append(convert(item))
    return grouped


def build_yaml(table: dict) -> bytes:
    """table: alles aus storage.table.load()"""
    partners, tier = table["partners"], tiers(table["documents"])
    documents, notes = _by_partner(table["documents"], _document), _by_partner(table["notes"], _note)
    numbers = {p["id"]: p["number"] for p in partners}
    content = {
        "stand": datetime.now().replace(microsecond=0),
        "geschaeftspartner": [{
            "id": p["number"],
            "stufe": tier.get(p["id"], LOWEST),
            "attribute": {a["name"]: _value(p["values"][a["id"]], a["type"]) for a in table["attributes"]},
            "dokumente": documents.get(p["id"], []),
            "notizen": notes.get(p["id"], []),
        } for p in partners],
        "beteiligungen": [{"mutter": numbers[s["parent"]], "tochter": numbers[s["child"]], "anteil_prozent": s["percent"]}
                          for s in table["shares"]],
    }
    return yaml.dump(content, Dumper=Dumper, allow_unicode=True, sort_keys=False, width=1000).encode()
