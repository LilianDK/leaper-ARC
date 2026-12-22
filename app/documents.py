"""Dokumentenablage: Links oder Pfade zu NDAs, Kooperationsverträgen und Sonstigem.

Bis 1.3.0 wurden Dateien hochgeladen. Sie liegen weiter im Datenordner und bleiben abrufbar, neue kommen nicht dazu.
"""
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

import config
import storage
from value_types import is_web_link

DIRECTORY = Path(config.DATA_DIR) / "documents"
MEDIA_TYPES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}
# \\server\ordner\datei, P:\ordner\datei oder /ordner/datei
PATH = re.compile(r"(\\\\[^\\/]+[\\/]|[A-Za-z]:[\\/]|/)[^\x00-\x1f]+")


def add(partner_id: int, kind: str, valid_until: str | None, target: str, user: str) -> dict:
    """target: Link (http, https) oder Pfad, z. B. auf ein Netzlaufwerk."""
    target = target.strip().strip('"').strip()  # Windows setzt beim „Als Pfad kopieren“ Anführungszeichen
    if is_web_link(target):
        parts = urlsplit(target)
        name = unquote(parts.path.rstrip("/").rsplit("/", 1)[-1]) or parts.netloc
    elif PATH.fullmatch(target):
        name = re.split(r"[\\/]", target.rstrip("\\/"))[-1] or target
    else:  # lehnt auch javascript:-Links ab
        raise storage.Invalid(r"Bitte einen Link (https://…) oder einen Pfad (\\server\ordner\… oder P:\…) angeben.")
    return storage.documents.add(partner_id, kind, name[-200:], valid_until, user, target)


def open_file(document_id: int) -> tuple[Path, str, str]:
    """(Pfad, ursprünglicher Dateiname, Medientyp)"""
    stored_as, filename = storage.documents.stored_file(document_id)
    if not stored_as:
        raise storage.NotFound("Zu diesem Dokument ist ein Link oder Pfad hinterlegt, keine Datei.")
    path = DIRECTORY / stored_as
    if not path.is_file():
        raise storage.NotFound("Die Datei fehlt im Datenspeicher.")
    return path, filename, MEDIA_TYPES[path.suffix]


def delete(document_id: int) -> None:
    if stored_as := storage.documents.delete(document_id):  # leer bei Links und Pfaden
        (DIRECTORY / stored_as).unlink(missing_ok=True)
