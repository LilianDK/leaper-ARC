"""Werte prüfen und in die gespeicherte Form bringen."""
import math
import re
from datetime import date, datetime
from decimal import Decimal
from urllib.parse import urlsplit

MAX_TEXT = 2000
MAX_LINKS = 50


def convert(value, attribute: dict):
    """Wert passend zum Typ des Attributs. None = leer. ValueError, wenn er nicht passt."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if attribute["type"] == "links":
        return _links(value)
    if attribute["type"] == "multi":
        return _multi(value, attribute["options"])
    if isinstance(value, list) and all(isinstance(v, str) for v in value):
        value = "; ".join(value)  # Mehrfachauswahl wird auf einen anderen Typ umgestellt
        if not value:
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


def _multi(value, options: list[str]) -> list[str] | None:
    if not isinstance(value, list):
        value = _as_text(value).split(";")
    if not all(isinstance(v, str) for v in value):
        raise ValueError("ungültiger Wert")
    chosen = {v.strip() for v in value if v.strip()}
    if unknown := chosen - set(options):
        raise ValueError(f"„{min(unknown)}“ steht nicht zur Auswahl")
    return [o for o in options if o in chosen] or None


def _links(value) -> list[dict] | None:
    """Liste aus {label, url}. Die Bezeichnung ist je Partner eindeutig; fehlt sie, dient das Ende des Links als Name."""
    if not isinstance(value, list):  # Umstellung von Text: mit Semikolon getrennte Links oder Bezeichnungen
        parts = [p.strip() for p in _as_text(value).split(";")]
        value = [{"url": p} if re.match(r"https?://", p, re.I) else {"label": p} for p in parts]
    links = {}
    for item in value:
        if not isinstance(item, dict) or not all(isinstance(item.get(k) or "", str) for k in ("label", "url")):
            raise ValueError("ungültiger Wert")
        label, url = (item.get("label") or "").strip(), (item.get("url") or "").strip()
        if not label and not url:
            continue
        if url and not _is_web_link(url):  # verhindert auch javascript:-Links
            raise ValueError(f"„{url[:60]}“ ist kein Link (https://…)")
        label = label or urlsplit(url).path.rstrip("/").rsplit("/", 1)[-1] or urlsplit(url).netloc
        if len(label) > 100 or len(url) > MAX_TEXT:
            raise ValueError("Bezeichnung oder Link ist zu lang")
        if label.casefold() in links:
            raise ValueError(f"„{label}“ kommt doppelt vor")
        links[label.casefold()] = {"label": label, "url": url}
    if len(links) > MAX_LINKS:
        raise ValueError(f"höchstens {MAX_LINKS} Einträge")
    return list(links.values()) or None


def _is_web_link(url: str) -> bool:
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    return parts.scheme in ("http", "https") and bool(parts.netloc) and not re.search(r"\s", url)


def display(value) -> str:
    """Wert als lesbarer Text, für Excel und Fehlermeldungen."""
    if isinstance(value, list):
        return "; ".join(v if isinstance(v, str) else v["label"] + (f" ({v['url']})" if v["url"] else "") for v in value)
    return str(value)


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
