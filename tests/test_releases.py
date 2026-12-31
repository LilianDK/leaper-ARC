from test_api import ADMIN, USER

NOTE = {"title": "1.2.0", "released_on": "2026-12-22", "text": "Neu: eindeutige ID"}


def test_alle_lesen_nur_admin_pflegt(client):
    assert client.get("/api/releases").status_code == 401
    assert client.post("/api/releases", json=NOTE).status_code == 401
    assert client.post("/api/releases", json=NOTE, headers=USER).status_code == 403
    r = client.post("/api/releases", json=NOTE, headers=ADMIN).json()
    url = f"/api/releases/{r['id']}"
    assert client.put(url, json={**NOTE, "revision": 1}, headers=USER).status_code == 403
    assert client.delete(url + "?revision=1", headers=USER).status_code == 403
    assert client.get("/api/releases", headers=USER).json() == [{**NOTE, "id": r["id"], "revision": 1, "text_en": None}]


def test_aendern_und_loeschen(client):
    url = f"/api/releases/{client.post('/api/releases', json=NOTE, headers=ADMIN).json()['id']}"
    r = client.put(url, json={**NOTE, "text": "Neuer Text", "revision": 1}, headers=ADMIN).json()
    assert (r["text"], r["revision"]) == ("Neuer Text", 2)
    assert client.put(url, json={**NOTE, "revision": 1}, headers=ADMIN).status_code == 409  # veralteter Stand
    assert client.delete(url + "?revision=1", headers=ADMIN).status_code == 409
    assert client.delete(url + "?revision=2", headers=ADMIN).status_code == 204
    assert client.delete(url + "?revision=2", headers=ADMIN).status_code == 404


def test_neueste_zuerst_und_leere_abgelehnt(client):
    for title, day in [("1.1.0", "2026-12-21"), ("1.2.0", "2026-12-22"), ("1.0.0", "2026-12-20")]:
        client.post("/api/releases", json={**NOTE, "title": title, "released_on": day}, headers=ADMIN)
    assert [r["title"] for r in client.get("/api/releases", headers=USER).json()] == ["1.2.0", "1.1.0", "1.0.0"]
    assert client.post("/api/releases", json={**NOTE, "text": "  "}, headers=ADMIN).status_code == 422
