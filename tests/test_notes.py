import io
import sqlite3

import pytest
import yaml
from openpyxl import load_workbook

import storage
from test_api import ADMIN, DELETER, USER, create, ids, save, table


@pytest.fixture
def partner(client):
    return create(client, Name="A").json()["id"]


def add(c, partner, text="Bitte zurückrufen", who=USER):
    return c.post("/api/notes", json={"partner_id": partner, "text": text}, headers=who)


def test_autor_und_datum_kommen_vom_backend(client, partner):
    r = client.post("/api/notes", json={"partner_id": partner, "text": " Hallo ", "author": "chefin", "created_at": "2000-01-01"}, headers=USER)
    n = r.json()
    assert (r.status_code, n["text"], n["author"], n["updated_at"]) == (201, "Hallo", "test", None)
    assert n["created_at"][:4] != "2000" and table(client, USER)["notes"] == [n]
    assert add(client, partner, "  ").status_code == 422
    assert add(client, 99).status_code == 404
    assert add(client, partner, who={}).status_code == 401


def test_nur_eigene_aendern_admin_alle(client, partner):
    own, other = add(client, partner).json(), add(client, partner, who=ADMIN).json()
    url = f"/api/notes/{other['id']}"
    assert client.put(url, json={"revision": 1, "text": "x"}, headers=USER).status_code == 403
    assert client.delete(url + "?revision=1", headers=USER).status_code == 403
    url = f"/api/notes/{own['id']}"
    assert client.put(url, json={"revision": 1, "text": "neu"}, headers=USER).json()["text"] == "neu"
    assert client.put(url, json={"revision": 1, "text": "alt"}, headers=USER).status_code == 409
    n = client.put(url, json={"revision": 2, "text": "von Admin"}, headers=ADMIN).json()
    assert (n["author"], n["updated_by"]) == ("test", "chefin")
    assert client.delete(url + "?revision=3", headers=USER).status_code == 204
    assert client.delete(url + "?revision=3", headers=USER).status_code == 404


def test_partner_loeschen_loescht_notizen(client, partner):
    add(client, partner)
    assert client.delete(f"/api/partners/{partner}?version=1", headers=DELETER).status_code == 204
    assert table(client)["notes"] == []


def test_export(client, partner):
    add(client, partner, "=1+1")
    n = yaml.safe_load(client.get("/api/export?format=yaml", headers=USER).content)["geschaeftspartner"][0]["notizen"][0]
    assert (n["text"], n["autor"]) == ("=1+1", "test") and n["datum"].year >= 2026
    ws = load_workbook(io.BytesIO(client.get("/api/export", headers=USER).content))["Notizen"]
    assert [c.value for c in ws[2]][:4] == ["leaper-001", "A", "=1+1", "test"] and ws["C2"].data_type == "s"


def test_vorhandene_notizen_werden_zettel(client):
    new = {"id": None, "name": "Interne Notizen", "type": "text", "required": True, "options": []}
    save(client, table(client)["attributes"] + [new])
    long = "Zeile 1\nZeile 2 " + "x" * 1900
    create(client, Name="A", **{"Interne Notizen": long}), create(client, Name="B", **{"Interne Notizen": "kurz"})
    con = sqlite3.connect(storage.base.DB_FILE)  # Stand vor 1.6.0
    con.executescript("DROP TABLE notes; DELETE FROM meta WHERE key = 'notes_1_6';")
    con.close()
    storage.init(), storage.init()
    t = table(client)
    assert [(n["partner_id"], n["text"], n["author"], n["created_at"]) for n in t["notes"]] == [(1, long, "", None), (2, "kurz", "", None)]
    assert "Interne Notizen" not in ids(client) and [a["name"] for a in t["removed"]] == ["Interne Notizen"]
    assert client.delete("/api/notes/1?revision=1", headers=USER).status_code == 403
    assert client.get("/api/export?format=yaml", headers=USER).status_code == client.get("/api/export", headers=USER).status_code == 200
