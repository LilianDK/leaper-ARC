"""Werte prüfen und in die gespeicherte Form bringen."""
import math
import re
from datetime import date, datetime
from decimal import Decimal

MAX_TEXT = 2000


def convert(value, attribute: dict):
    """Wert passend zum Typ des Attributs. None = leer. ValueError, wenn er nicht passt."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if isinstance(value, (list, dict)):
        raise ValueError("ungültiger Wert")
    kind = attribute["type"]
    if kind == "boolean":
        return _boolean(value)
    text = _as_text(value)
    if kind == "number":
        return _number(text)
    if kind == "date":
        return _date(text)
    if kind == "select":
        if text not in attribute["options"]:
            raise ValueError(f"„{text}“ steht nicht zur Auswahl")
        return text
    if len(text) > MAX_TEXT:
        raise ValueError(f"höchstens {MAX_TEXT} Zeichen")
    return text


def _as_text(value) -> str:
    if isinstance(value, bool):
        return "Ja" if value else "Nein"
    if isinstance(value, float) and math.isfinite(value):
        return format(Decimal(repr(value)), "f").replace(".", ",")  # Komma, sonst würde 1.234 als 1234 gelesen
    return str(value).strip()


def _boolean(value) -> bool:
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in ("ja", "true"):
        return True
    if text in ("nein", "false"):
        return False
    raise ValueError("bitte Ja oder Nein angeben")


def _number(text: str) -> int | float:
    """Deutsche Schreibweise (1.234,56) und einfache Dezimalzahlen (1234.56)."""
    t = text.replace(" ", "")
    if "," in t or re.fullmatch(r"-?\d{1,3}(\.\d{3})+", t):
        t = t.replace(".", "").replace(",", ".")
    if not re.fullmatch(r"-?\d+(\.\d+)?", t):
        raise ValueError(f"„{text}“ ist keine Zahl")
    number = float(t) if "." in t else int(t)
    if not math.isfinite(number) or abs(number) >= 10**15:
        raise ValueError("Zahl ist zu groß")
    return number


def _date(text: str) -> str:
    for fmt in ("%Y-%m-%d", "%d.%m.%Y"):
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue
    raise ValueError(f"„{text}“ ist kein Datum (TT.MM.JJJJ)")


def as_date(value) -> date | None:
    return date.fromisoformat(value) if value else None
