"""Personendaten auf Aktualität prüfen."""
import json
import sqlite3

import storage
from test_api import ADMIN, DELETER, USER, create, ids, save, table

ANNA, TOM = {"label": "Anna Beck", "email": "anna@a.example"}, {"label": "Tom Kurz", "email": ""}
OLD = "2020-01-02T03:04:05+00:00"


def people(client, name="Ansprechpartner") -> list[dict]:
    return table(client)["partners"][0]["values"][str(ids(client)[name])]


def age(partner_id: int, stamped: bool = True) -> None:
    """Personen altern lassen. stamped = False: Stand vor 1.9.0, ohne Prüfangaben."""
    with sqlite3.connect(storage.base.DB_FILE) as con:
        data = json.loads(con.execute("SELECT data FROM partners WHERE id = ?", (partner_id,)).fetchone()[0])
        for c in (c for v in data.values() if isinstance(v, list) for c in v if "email" in c):
            c.pop("checked_at"), c.pop("checked_by")
            if stamped:
                c.update(checked_at=OLD, checked_by="früher")
        con.execute("UPDATE partners SET data = ?, updated_at = ?, updated_by = 'alt' WHERE id = ?", (json.dumps(data), OLD, partner_id))


def ref(client, partner: dict, person: dict) -> dict:
    return {"partner_id": partner["id"], "attribute": ids(client)["Ansprechpartner"], **person}


def test_pruefdatum_folgt_den_angaben(client):
    p = create(client, Name="A", Ansprechpartner=[ANNA, TOM]).json()
    assert {c["checked_by"] for c in people(client)} == {"test"} and people(client)[0]["checked_at"] > OLD
    url, known = f"/api/partners/{p['id']}", ids(client)
    for stamped, by in ((True, "früher"), (False, "alt")):
        age(p["id"], stamped)
        assert [(c["checked_at"], c["checked_by"]) for c in people(client)] == [(OLD, by)] * 2
        # Eine andere Spalte ändern prüft niemanden, auch nicht mit erfundenen Prüfangaben
        version = table(client)["partners"][0]["version"]
        fake = [{**ANNA, "checked_at": "2099-01-01", "checked_by": "x"}, TOM]
        r = client.put(url, json={"version": version, "values": {known["Ort"]: "Berlin", known["Ansprechpartner"]: fake}}, headers=USER)
        assert r.status_code == 200 and [c["checked_at"] for c in people(client)] == [OLD, OLD]
        client.put(url, json={"version": version + 1, "values": {known["Ort"]: "Bonn"}}, headers=USER)
        assert [c["checked_by"] for c in people(client)] == [by] * 2
    changed = [{**ANNA, "email": "neu@a.example"}, TOM]
    client.put(url, json={"version": version + 2, "values": {known["Ansprechpartner"]: changed}}, headers=USER)
    assert [c["checked_by"] for c in people(client)] == ["test", "alt"]


def test_bestaetigen(client):
    p = create(client, Name="A", Ansprechpartner=[ANNA, TOM]).json()
    age(p["id"])
    r = client.post("/api/contacts/confirm", json=ref(client, p, ANNA), headers=USER)
    assert r.status_code == 200 and r.json()["version"] == p["version"] and r.json()["updated_by"] == "alt"
    assert [c["checked_by"] for c in people(client)] == ["test", "früher"]
    assert client.post("/api/contacts/confirm", json=ref(client, p, {**ANNA, "email": "x@y.z"}), headers=USER).status_code == 404
    assert client.post("/api/contacts/confirm", json={**ref(client, p, ANNA), "attribute": ids(client)["Ort"]}, headers=USER).status_code == 404
    assert client.post("/api/contacts/confirm", json=ref(client, p, ANNA)).status_code == 401


def test_loeschen_nur_nutzer_admin_und_auch_aus_entfernten_attributen(client):
    p = create(client, Name="A", Ansprechpartner=[ANNA, TOM], Telefon="0123 (Anna  Beck)", Ort="Anna Beck, 2. Stock",
               **{"Interne Kontakte": [ANNA, TOM]}).json()
    before = ids(client)
    keep = [a for a in table(client)["attributes"] if a["name"] not in ("Ort", "Telefon", "Interne Kontakte")]
    assert save(client, keep).status_code == 200
    age(p["id"], stamped=False)
    for who in (USER, ADMIN):
        assert client.post("/api/contacts/delete", json=ref(client, p, ANNA), headers=who).status_code == 403
    r = client.post("/api/contacts/delete", json=ref(client, p, ANNA), headers=DELETER)
    assert r.status_code == 200 and r.json()["updated_by"] == "admin" and r.json()["version"] == p["version"] + 1
    assert [(c["label"], c["checked_at"]) for c in people(client)] == [("Tom Kurz", OLD)]
    with sqlite3.connect(storage.base.DB_FILE) as con:
        data = json.loads(con.execute("SELECT data FROM partners").fetchone()[0])
    assert data[str(before["Ort"])] is None and data[str(before["Telefon"])] == "0123 (Anna  Beck)"  # andere Schreibweise bleibt
    assert [c["label"] for c in data[str(before["Interne Kontakte"])]] == ["Tom Kurz"]
    assert client.post("/api/contacts/delete", json=ref(client, p, ANNA), headers=DELETER).status_code == 404
    client.post("/api/contacts/delete", json=ref(client, p, TOM), headers=DELETER)
    assert people(client) is None


def test_einzelne_woerter_loeschen_keine_entfernten_texte(client):
    team = {"label": "Einkauf", "email": ""}
    p = create(client, Name="A", Ansprechpartner=[team], Ort="Haus 2, Einkauf").json()
    ort = str(ids(client)["Ort"])
    save(client, [a for a in table(client)["attributes"] if a["name"] != "Ort"])
    assert client.post("/api/contacts/delete", json=ref(client, p, team), headers=DELETER).status_code == 200
    with sqlite3.connect(storage.base.DB_FILE) as con:
        assert json.loads(con.execute("SELECT data FROM partners").fetchone()[0])[ort] == "Haus 2, Einkauf"


def test_geloeschtes_steht_nicht_mehr_in_der_datei(client):
    p = create(client, Name="A", Ansprechpartner=[{"label": "Zyxwvut", "email": ""}]).json()
    assert b"Zyxwvut" in storage.base.DB_FILE.read_bytes()
    client.post("/api/contacts/delete", json=ref(client, p, {"label": "Zyxwvut", "email": ""}), headers=DELETER)
    assert b"Zyxwvut" not in storage.base.DB_FILE.read_bytes()


def test_frist_nur_admin(client):
    assert table(client)["review_months"] == 12
    assert client.put("/api/review", json={"months": 6}, headers=USER).status_code == 403
    assert client.put("/api/review", json={"months": 0}, headers=ADMIN).status_code == 422
    assert client.put("/api/review", json={"months": 6}, headers=ADMIN).status_code == 204
    assert table(client, USER)["review_months"] == 6
