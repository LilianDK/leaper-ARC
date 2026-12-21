import asyncio

import httpx
import pytest
from fastapi import HTTPException, Request

import portal


def check(monkeypatch, answer, cookie="a=b; portal_session=tok; c=d"):
    seen = []

    def handler(request):
        seen.append(request)
        if isinstance(answer, Exception):
            raise answer
        return answer

    real = httpx.AsyncClient
    monkeypatch.setattr(portal.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    request = Request({"type": "http", "headers": [(b"cookie", cookie.encode())]})
    return asyncio.run(portal.current_user(request)), seen


def test_rolle_kommt_aus_dem_portal(monkeypatch):
    user, seen = check(monkeypatch, httpx.Response(200, json={"name": "chefin", "role": "admin"}))
    assert user.is_admin and user.name == "chefin"
    assert seen[0].headers["cookie"] == "portal_session=tok"  # fremde Cookies gehen nicht ans Portal


@pytest.mark.parametrize("answer,status", [
    (httpx.Response(401), 401), (httpx.Response(500), 503), (httpx.Response(200, text="<html>"), 503),
    (httpx.Response(200, json=[]), 503), (httpx.ConnectError("weg"), 503)])
def test_im_zweifel_kein_zugang(monkeypatch, answer, status):
    with pytest.raises(HTTPException) as exc:
        check(monkeypatch, answer)
    assert exc.value.status_code == status


def test_ohne_cookie(monkeypatch):
    with pytest.raises(HTTPException) as exc:
        check(monkeypatch, httpx.Response(200), cookie="x=y")
    assert exc.value.status_code == 401
