"""Anmeldung und Rollen aus app-portal.

Das Portal setzt nach der Anmeldung das Cookie `portal_session`. Diese App reicht genau dieses Cookie an
`/api/me` des Portals weiter und bekommt Name und Rolle zurück. Eigene Nutzer oder Passwörter gibt es hier nicht.
Ist das Portal nicht erreichbar, wird niemand eingelassen.
"""
from dataclasses import dataclass

import httpx
from fastapi import Depends, HTTPException, Request

import config

COOKIE = "portal_session"
DELETER = "admin"  # nur dieser Benutzername darf Geschäftspartner und geprüfte Personen löschen


@dataclass(frozen=True)
class User:
    name: str  # Benutzername aus app-portal
    role: str  # "admin" oder "user"; alles außer "admin" hat nur die Rechte eines normalen Nutzers

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    @property
    def may_delete(self) -> bool:
        return self.is_admin and self.name == DELETER


def session_token(cookie_header: str) -> str | None:
    """Wie im Portal selbst zerlegen: Fremde Cookies auf derselben Domain können SimpleCookie stören."""
    for part in cookie_header.split(";"):
        name, _, value = part.strip().partition("=")
        if name == COOKIE and value:
            return value.strip('"')
    return None


async def current_user(request: Request) -> User:
    token = session_token(request.headers.get("cookie", ""))
    if not token:
        raise HTTPException(401, "Bitte zuerst im Portal anmelden.")
    try:
        async with httpx.AsyncClient(timeout=config.PORTAL_TIMEOUT) as client:
            r = await client.get(f"{config.PORTAL_URL}/api/me", headers={"Cookie": f"{COOKIE}={token}"})
        if r.status_code == 401:
            raise HTTPException(401, "Die Anmeldung ist abgelaufen. Bitte im Portal neu anmelden.")
        r.raise_for_status()
        me = r.json()
        return User(str(me["name"]), str(me["role"]))
    except (httpx.HTTPError, httpx.InvalidURL, ValueError, KeyError, TypeError):
        raise HTTPException(503, "Das Portal ist nicht erreichbar, die Anmeldung kann nicht geprüft werden.")


async def admin_user(user: User = Depends(current_user)) -> User:
    if not user.is_admin:
        raise HTTPException(403, "Das darf nur ein Admin ändern.")
    return user


async def deleter(user: User = Depends(current_user)) -> User:
    if not user.may_delete:
        raise HTTPException(403, f"Das darf nur der Nutzer „{DELETER}“ löschen.")
    return user
