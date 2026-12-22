"""leaper-ARC · API und Oberfläche für die Pflege von Geschäftspartnern.

Aufbau:
  portal.py       Anmeldung und Rolle aus app-portal
  storage.py      Attribute, Geschäftspartner, Beteiligungen, Notizen und Release Notes speichern (SQLite)
  value_types.py  Werte je Attributtyp prüfen
  documents.py    Links und Pfade der Dokumentenablage, dazu ältere Dateien
  tiers.py        Stufe je Geschäftspartner
  excel.py        Excel-Datei bauen
  yaml_export.py  YAML-Datei bauen
  tracing.py      optionales Langfuse-Tracing
  static/         Oberfläche (Aussehen: static/css/theme.css)
"""
import os
from contextlib import asynccontextmanager, contextmanager
from datetime import datetime
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

import config
import documents
import storage
import tracing
from excel import build_contacts, build_workbook
from models import AttributesIn, ContactsExport, DocumentIn, DocumentNew, NoteNew, NoteUpdate, PartnerIn, PartnerUpdate, ReleaseIn, ReleaseUpdate, ShareIn
from portal import User, admin_user, current_user
from yaml_export import build_yaml

# Versionsnummer steht in app/VERSION (bei jeder Änderung hochzählen), dazu im Cluster der Image-Tag (sha-…)
VERSION = (Path(__file__).parent / "VERSION").read_text(encoding="utf-8").strip()
BUILD = os.getenv("APP_BUILD", "").strip()


@asynccontextmanager
async def lifespan(_app):
    storage.init()
    yield
    tracing.flush()


app = FastAPI(title="leaper-ARC", version=VERSION, lifespan=lifespan)


# ---------- Fehler ----------
@app.exception_handler(storage.Conflict)
@app.exception_handler(storage.Invalid)
@app.exception_handler(storage.NotFound)
@app.exception_handler(storage.Forbidden)
async def storage_error(_request, exc):
    status = {storage.Conflict: 409, storage.Invalid: 400, storage.NotFound: 404, storage.Forbidden: 403}[type(exc)]
    return JSONResponse({"detail": str(exc)}, status)


@app.middleware("http")
async def guard(request: Request, call_next):
    """Schreibzugriffe von fremden Seiten abweisen; Oberflächen-Dateien nach einem Update immer neu prüfen."""
    if request.method not in ("GET", "HEAD") and request.headers.get("sec-fetch-site") == "cross-site":
        return JSONResponse({"detail": "Verboten"}, 403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store" if request.url.path.startswith("/api/") else "no-cache"
    return response


@contextmanager
def traced(name: str, user: User, **metadata):
    """Ein Trace je Aktion: wer, was, wie lange, Fehler. Werte nur mit LANGFUSE_LOG_CONTENT=true."""
    content = metadata.pop("content", None)
    with (tracing.as_user(user.name),
          tracing.observe(name, input=tracing.content(content) if content is not None else None,
                          metadata={"role": user.role, **metadata}) as span):
        yield span


# ---------- Status ----------
@app.get("/healthz")
def healthz():
    return {"status": "ok"}


@app.get("/api/info")
def info():
    """Ohne Anmeldung erreichbar: nur, was die Seite für Kopfzeile und Portal-Link braucht."""
    return {"version": VERSION, "build": BUILD, "portal_url": config.PORTAL_PUBLIC_URL, "tracing": tracing.enabled()}


@app.get("/api/me")
def me(user: User = Depends(current_user)):
    return {"name": user.name, "admin": user.is_admin}


# ---------- Attribute (nur Admin) ----------
@app.put("/api/attributes")
def put_attributes(body: AttributesIn, user: User = Depends(admin_user)):
    wanted = [a.model_dump() for a in body.attributes]
    # Attributnamen sind Struktur, keine Partnerdaten, und stehen deshalb immer im Trace
    with traced("update-attributes", user, attributes=[f"{a['name']} ({a['type']})" for a in wanted]):
        return storage.save_attributes(body.revision, wanted)


# ---------- Geschäftspartner (alle angemeldeten Nutzer) ----------
@app.get("/api/table")
def get_table(user: User = Depends(current_user)):
    table = storage.load_table()
    if not user.is_admin:
        table.pop("removed")
    return table


@app.post("/api/partners", status_code=201)
def post_partner(body: PartnerIn, user: User = Depends(current_user)):
    with traced("create-partner", user, content=body.values) as span:
        partner = storage.create_partner(body.values, user.name)
        span.update(output={"id": partner["id"]})
        return partner


@app.put("/api/partners/{partner_id}")
def put_partner(partner_id: int, body: PartnerUpdate, user: User = Depends(current_user)):
    with traced("update-partner", user, content=body.values, partner_id=partner_id):
        return storage.update_partner(partner_id, body.version, body.values, user.name)


@app.delete("/api/partners/{partner_id}", status_code=204)
def delete_partner(partner_id: int, version: int, user: User = Depends(current_user)):
    with traced("delete-partner", user, partner_id=partner_id):
        storage.delete_partner(partner_id, version)


# ---------- Beteiligungen (alle angemeldeten Nutzer) ----------
@app.put("/api/shares/{parent}/{child}")
def put_share(parent: int, child: int, body: ShareIn, user: User = Depends(current_user)):
    with traced("save-share", user, content=body.model_dump(), parent_id=parent, child_id=child):
        return storage.save_share(parent, child, body.percent)


@app.delete("/api/shares/{parent}/{child}")
def delete_share(parent: int, child: int, user: User = Depends(current_user)):
    with traced("delete-share", user, parent_id=parent, child_id=child):
        return storage.delete_share(parent, child)


# ---------- Dokumente (alle angemeldeten Nutzer) ----------
@app.post("/api/documents", status_code=201)
def post_document(body: DocumentNew, user: User = Depends(current_user)):
    with traced("add-document", user, content={"url": body.url}, partner_id=body.partner_id, kind=body.kind):
        return documents.add(body.partner_id, body.kind, body.valid_until and body.valid_until.isoformat(), body.url, user.name)


@app.put("/api/documents/{document_id}")
def put_document(document_id: int, body: DocumentIn, user: User = Depends(current_user)):
    with traced("update-document", user, document_id=document_id, kind=body.kind):
        return storage.update_document(document_id, body.kind, body.valid_until and body.valid_until.isoformat())


@app.get("/api/documents/{document_id}/file")
def get_document_file(document_id: int, user: User = Depends(current_user)):
    with traced("open-document", user, document_id=document_id):
        path, filename, media_type = documents.open_file(document_id)
    return FileResponse(path, media_type=media_type, filename=filename,
                        content_disposition_type="inline" if media_type == "application/pdf" else "attachment",
                        headers={"X-Content-Type-Options": "nosniff"})


@app.delete("/api/documents/{document_id}", status_code=204)
def delete_document(document_id: int, user: User = Depends(current_user)):
    with traced("delete-document", user, document_id=document_id):
        documents.delete(document_id)


# ---------- Notizen (alle angemeldeten Nutzer, ändern und löschen nur eigene, Admin alle) ----------
@app.post("/api/notes", status_code=201)
def post_note(body: NoteNew, user: User = Depends(current_user)):
    with traced("create-note", user, content={"text": body.text}, partner_id=body.partner_id):
        return storage.create_note(body.partner_id, body.text, user.name)


@app.put("/api/notes/{note_id}")
def put_note(note_id: int, body: NoteUpdate, user: User = Depends(current_user)):
    with traced("update-note", user, content={"text": body.text}, note_id=note_id):
        return storage.update_note(note_id, body.revision, body.text, user.name, user.is_admin)


@app.delete("/api/notes/{note_id}", status_code=204)
def delete_note(note_id: int, revision: int, user: User = Depends(current_user)):
    with traced("delete-note", user, note_id=note_id):
        storage.delete_note(note_id, revision, user.name, user.is_admin)


# ---------- Release Notes (lesen alle angemeldeten Nutzer, pflegen nur Admin) ----------
@app.get("/api/releases")
def get_releases(_user: User = Depends(current_user)):
    return storage.load_releases()


@app.post("/api/releases", status_code=201)
def post_release(body: ReleaseIn, user: User = Depends(admin_user)):
    with traced("create-release", user, content=body.model_dump(mode="json")):
        return storage.create_release(body.title, body.released_on.isoformat(), body.text)


@app.put("/api/releases/{release_id}")
def put_release(release_id: int, body: ReleaseUpdate, user: User = Depends(admin_user)):
    with traced("update-release", user, content=body.model_dump(mode="json"), release_id=release_id):
        return storage.update_release(release_id, body.revision, body.title, body.released_on.isoformat(), body.text)


@app.delete("/api/releases/{release_id}", status_code=204)
def delete_release(release_id: int, revision: int, user: User = Depends(admin_user)):
    with traced("delete-release", user, release_id=release_id):
        storage.delete_release(release_id, revision)


# ---------- Export ----------
EXPORTS = {
    "xlsx": (build_workbook, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    "yaml": (build_yaml, "application/yaml"),
}


def download(content: bytes, name: str, format: str) -> Response:
    filename = f"{name}_{datetime.now():%Y%m%d_%H%M%S}.{format}"
    return Response(content, media_type=EXPORTS[format][1], headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@app.get("/api/export")
def export(format: Literal["xlsx", "yaml"] = "xlsx", user: User = Depends(current_user)):
    build, _ = EXPORTS[format]
    with traced("export-yaml" if format == "yaml" else "export-excel", user) as span:
        table = storage.load_table()
        content = build(table["attributes"], table["partners"], table["shares"], table["documents"], table["notes"])
        span.update(output={"partners": len(table["partners"])})
    return download(content, "geschaeftspartner", format)


@app.post("/api/export/contacts")
def export_contacts(body: ContactsExport, user: User = Depends(current_user)):
    """Kontakte aller Geschäftspartner, die an einer der gewählten OPIDs hängen."""
    with traced("export-contacts", user, content=body.model_dump(), links=len(body.links)):
        table = storage.load_table()
        content = build_contacts(table["attributes"], table["partners"], [(link.attribute, link.label) for link in body.links])
    return download(content, "kontakte", "xlsx")


@app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "DELETE"], include_in_schema=False)
def unknown_api(path: str):
    raise HTTPException(404, "Unbekannter Endpunkt")


# ---------- Oberfläche ----------
app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True), name="static")
