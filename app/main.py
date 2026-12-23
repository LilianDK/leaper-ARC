"""leaper-ARC · API und Oberfläche für die Pflege von Geschäftspartnern.

Aufbau:
  routes/         Endpunkte je Bereich
  portal.py       Anmeldung und Rolle aus app-portal
  models.py       Eingaben der API prüfen
  storage/        Speichern in SQLite, je Bereich ein Modul, dazu Umstellungen älterer Stände
  value_types.py  Werte je Attributtyp prüfen
  documents.py    Links und Pfade der Dokumentenablage, dazu ältere Dateien
  tiers.py        Stufe je Geschäftspartner
  topics.py       Sätze den Themen des Radars zuordnen, mit den Wortvektoren aus vectors/
  excel.py        Excel-Dateien bauen
  yaml_export.py  YAML-Datei bauen
  tracing.py      optionales Langfuse-Tracing
  release_notes/  Release Notes, die mit der App kommen, je Version eine Datei
  static/         Oberfläche (Aussehen: static/css/theme.css)
"""
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

import config
import storage
import tracing
from portal import User, current_user
from routes import contacts, documents, export, notes, partners, radar, releases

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
STATUS = {storage.Invalid: 400, storage.Forbidden: 403, storage.NotFound: 404, storage.Conflict: 409}


async def storage_error(_request, exc):
    return JSONResponse({"detail": str(exc)}, STATUS[type(exc)])


for error in STATUS:
    app.add_exception_handler(error, storage_error)


@app.middleware("http")
async def guard(request: Request, call_next):
    """Schreibzugriffe von fremden Seiten abweisen; Oberflächen-Dateien nach einem Update immer neu prüfen."""
    if request.method not in ("GET", "HEAD") and request.headers.get("sec-fetch-site") == "cross-site":
        return JSONResponse({"detail": "Verboten"}, 403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store" if request.url.path.startswith("/api/") else "no-cache"
    return response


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
    return {"name": user.name, "admin": user.is_admin, "may_delete": user.may_delete}


for module in (partners, contacts, documents, notes, radar, releases, export):
    app.include_router(module.router, prefix="/api")


@app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "DELETE"], include_in_schema=False)
def unknown_api(path: str):
    raise HTTPException(404, "Unbekannter Endpunkt")


# ---------- Oberfläche ----------
app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True), name="static")
