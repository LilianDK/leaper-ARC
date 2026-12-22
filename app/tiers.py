"""Stufe eines Geschäftspartners. Sie folgt allein aus seinen Dokumenten und wird nirgends gespeichert.

Dieselbe Regel steht für die Oberfläche in static/js/tiers.js.
"""
from collections import Counter
from datetime import date

LOWEST = "Stein"


def tiers(documents: list[dict], today: date | None = None) -> dict[int, str]:
    """Stufe je Partner-ID. Wer kein gültiges NDA und keinen gültigen Kooperationsvertrag hat, fehlt darin und ist LOWEST."""
    now = (today or date.today()).isoformat()
    valid = [d for d in documents if not d["valid_until"] or d["valid_until"] >= now]  # am Ablauftag gilt der Vertrag noch
    cooperations = {d["partner_id"] for d in valid if d["kind"] == "cooperation"}
    ndas = Counter(d["partner_id"] for d in valid if d["kind"] == "nda")
    return {p: "Gold" if n >= 3 else "Silber" for p, n in ndas.items()} | dict.fromkeys(cooperations, "Platin")
