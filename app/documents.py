"""Dokumentenablage: Kooperationsverträge und Sonstiges als Datei im Datenordner, NDAs als Link.

Auf der Platte bekommt jede Datei einen zufälligen Namen, der ursprüngliche steht nur in der Datenbank.
Erlaubt sind PDF und Word (.docx), geprüft an Endung und Dateianfang.
"""
import secrets
from pathlib import Path, PurePath
from urllib.parse import unquote, urlsplit

import config
import storage
from value_types import is_web_link

DIRECTORY = Path(config.DATA_DIR) / "documents"
MAX_BYTES = config.MAX_UPLOAD_MB * 1024 * 1024
MEDIA_TYPES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


def _extension(filename: str, content: bytes) -> str:
    extension = PurePath(filename).suffix.lower()
    if extension == ".pdf" and b"%PDF-" in content[:1024]:
        return extension
    if extension == ".docx" and content.startswith(b"PK\x03\x04"):
        return extension
    raise storage.Invalid("Bitte eine PDF- oder Word-Datei (.docx) hochladen.")


def save(partner_id: int, kind: str, valid_until: str | None, filename: str, content: bytes, user: str) -> dict:
    filename = PurePath(filename.replace("\\", "/")).name[-200:]
    stored_as = secrets.token_hex(16) + _extension(filename, content)
    DIRECTORY.mkdir(parents=True, exist_ok=True)
    path = DIRECTORY / stored_as
    try:
        path.write_bytes(content)
        return storage.add_document(partner_id, kind, filename, stored_as, len(content), valid_until, user)
    except BaseException:
        path.unlink(missing_ok=True)  # keine Datei ohne Eintrag zurücklassen
        raise


def save_link(partner_id: int, kind: str, valid_until: str | None, url: str, user: str) -> dict:
    if not is_web_link(url):  # verhindert auch javascript:-Links
        raise storage.Invalid("Bitte einen vollständigen Link angeben (https://…).")
    parts = urlsplit(url)
    name = unquote(parts.path.rstrip("/").rsplit("/", 1)[-1]) or parts.netloc
    return storage.add_document(partner_id, kind, name[-200:], "", 0, valid_until, user, url)


def open_file(document_id: int) -> tuple[Path, str, str]:
    """(Pfad, ursprünglicher Dateiname, Medientyp)"""
    stored_as, filename = storage.document_file(document_id)
    if not stored_as:
        raise storage.NotFound("Dieses Dokument ist ein Link, keine Datei.")
    path = DIRECTORY / stored_as
    if not path.is_file():
        raise storage.NotFound("Die Datei fehlt im Datenspeicher.")
    return path, filename, MEDIA_TYPES[path.suffix]


def delete(document_id: int) -> None:
    if stored_as := storage.delete_document(document_id):  # leer bei Links
        (DIRECTORY / stored_as).unlink(missing_ok=True)
