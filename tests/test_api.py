import io

import pytest
from openpyxl import load_workbook

import storage

ADMIN, USER = {"x-test-role": "admin"}, {"x-test-role": "user"}
DELETER = {**ADMIN, "x-test-name": "admin"}


def table(c, who=ADMIN):
    return c.get("/api/table", headers=who).json()


def ids(c):
    return {a["name"]: a["id"] for a in table(c)["attributes"]}


def save(c, attributes, revision=None, who=ADMIN):
    revision = table(c)["revision"] if revision is None else revision
    return c.put("/api/attributes", json={"revision": revision, "attributes": attributes}, headers=who)


def create(c, **values):
    known = ids(c)
    return c.post("/api/partners", json={"values": {known[k]: v for k, v in values.items()}}, headers=USER)


def test_ohne_anmeldung_kein_zugriff(client):
    assert client.get("/api/table").status_code == 401
    assert client.get("/api/export").status_code == 401
    assert client.post("/api/partners", json={"values": {}}).status_code == 401
    assert client.delete("/api/partners/1?version=1").status_code == 401


def test_nur_admin_aendert_attribute(client):
    attributes = table(client)["attributes"]
    assert save(client, attributes[:1], who=USER).status_code == 403
    assert save(client, attributes[:1], who={"x-test-role": "Admin "}).status_code == 403
    assert len(table(client)["attributes"]) == len(attributes)
    assert "removed" not in table(client, USER)


def test_partner_pflegen_als_normaler_nutzer(client):
    p = create(client, Name="Muster GmbH", Art="Kunde").json()
    name = ids(client)["Name"]
    url = f"/api/partners/{p['id']}"
    r = client.put(url, json={"version": p["version"], "values": {name: "Muster AG"}}, headers=USER)
    assert r.json()["values"][str(name)] == "Muster AG"
    assert r.json()["values"][str(ids(client)["Art"])] == "Kunde"
    assert r.json()["updated_by"] == "test"
    # veralteter Stand
    assert client.put(url, json={"version": 1, "values": {name: "x"}}, headers=USER).status_code == 409
    assert client.delete(url + "?version=1", headers=DELETER).status_code == 409
    assert client.delete(url + "?version=2", headers=DELETER).status_code == 204
    assert client.delete(url + "?version=2", headers=DELETER).status_code == 404
    assert table(client)["partners"] == []


def test_nur_nutzer_admin_loescht_partner(client):
    url = f"/api/partners/{create(client, Name='A').json()['id']}?version=1"
    for who in (USER, ADMIN, {**USER, "x-test-name": "admin"}, {**ADMIN, "x-test-name": "Admin"}):
        assert client.get("/api/me", headers=who).json()["may_delete_partners"] is False
        assert client.delete(url, headers=who).status_code == 403
    assert len(table(client)["partners"]) == 1
    assert client.get("/api/me", headers=DELETER).json()["may_delete_partners"] is True
    assert client.delete(url, headers=DELETER).status_code == 204


def test_id_eindeutig_und_nie_wieder_vergeben(client):
    first, second = create(client, Name="A").json(), create(client, Name="A").json()
    assert (first["number"], second["number"]) == ("leaper-001", "leaper-002")
    assert create(client, Art="gibt es nicht").status_code == 400  # abgelehnt: verbraucht keine Nummer
    client.delete(f"/api/partners/{second['id']}?version=1", headers=DELETER)
    assert create(client, Name="B").json()["number"] == "leaper-003"
    storage.init()  # Neustart
    assert create(client, Name="C").json()["number"] == "leaper-004"
    assert [p["number"] for p in table(client)["partners"]] == ["leaper-001", "leaper-003", "leaper-004"]


def test_pflichtfeld_und_auswahl(client):
    r = create(client, Ort="Berlin", Art="Freund")
    assert r.status_code == 400
    assert "Name: Pflichtfeld" in r.json()["detail"] and "Freund" in r.json()["detail"]


def test_attribut_umbenennen_entfernen_wiederherstellen(client):
    create(client, Name="Muster GmbH", Ort="Berlin")
    attributes = table(client)["attributes"]
    ort = next(a for a in attributes if a["name"] == "Ort")
    ort["name"] = "Standort"
    assert save(client, attributes).status_code == 200
    assert table(client)["partners"][0]["values"][str(ort["id"])] == "Berlin"
    assert save(client, [a for a in attributes if a is not ort]).status_code == 200
    t = table(client)
    assert str(ort["id"]) not in t["partners"][0]["values"]
    assert [a["name"] for a in t["removed"]] == ["Standort"]
    # Bearbeiten in der Zwischenzeit verliert den ausgeblendeten Wert nicht
    p = t["partners"][0]
    name = ids(client)["Name"]
    client.put(f"/api/partners/{p['id']}", json={"version": p["version"], "values": {name: "Neu"}}, headers=USER)
    assert save(client, attributes).status_code == 200
    assert table(client)["partners"][0]["values"][str(ort["id"])] == "Berlin"


def test_typwechsel_nur_wenn_alle_werte_passen(client):
    create(client, Name="A", Ort="12,5")
    create(client, Name="B", Ort="Berlin")
    attributes = table(client)["attributes"]
    ort = next(a for a in attributes if a["name"] == "Ort")
    ort["type"] = "number"
    r = save(client, attributes)
    assert r.status_code == 409 and "Berlin" in r.json()["detail"]
    assert next(a for a in table(client)["attributes"] if a["name"] == "Ort")["type"] == "text"
    b = table(client)["partners"][1]
    client.put(f"/api/partners/{b['id']}", json={"version": b["version"], "values": {ort["id"]: "1,234"}}, headers=USER)
    assert save(client, attributes).status_code == 200
    assert [p["values"][str(ort["id"])] for p in table(client)["partners"]] == [12.5, 1.234]
    ort["type"] = "text"
    assert save(client, attributes).status_code == 200
    ort["type"] = "number"
    assert save(client, attributes).status_code == 200
    assert [p["values"][str(ort["id"])] for p in table(client)["partners"]] == [12.5, 1.234]


def test_attribute_pruefen(client):
    t = table(client)
    new = {"id": None, "name": "Name", "type": "text"}
    assert save(client, t["attributes"] + [new]).status_code == 400
    assert save(client, [{"id": None, "name": "X", "type": "select", "options": [" "]}]).status_code == 422
    assert save(client, [{"id": 999, "name": "X"}]).status_code == 400
    assert save(client, t["attributes"], revision=t["revision"] - 1).status_code == 409


def test_veraltete_attribute_beim_speichern(client):
    ort = ids(client)["Ort"]
    assert save(client, [a for a in table(client)["attributes"] if a["id"] != ort]).status_code == 200
    r = client.post("/api/partners", json={"values": {ort: "Berlin"}}, headers=USER)
    assert r.status_code == 409


def test_excel_ohne_formeln(client):
    create(client, Name="=1+1", Ort="Köln")
    r = client.get("/api/export", headers=USER)
    ws = load_workbook(io.BytesIO(r.content)).active
    assert [c.value for c in ws[1]][:3] == ["ID", "Stufe", "Name"]
    assert ws["A2"].value == "leaper-001"
    assert ws["C2"].value == "=1+1" and ws["C2"].data_type == "s"


def test_fremde_seiten_duerfen_nicht_schreiben(client):
    r = client.post("/api/partners", json={"values": {}}, headers={**USER, "sec-fetch-site": "cross-site"})
    assert r.status_code == 403


@pytest.mark.parametrize("text,expected", [("1.234,56", 1234.56), ("1234.56", 1234.56), ("10.023", 10023), ("-5", -5)])
def test_zahlen(text, expected):
    from value_types import convert
    assert convert(text, {"type": "number"}) == expected


def test_datum():
    from value_types import convert
    assert convert("24.12.2026", {"type": "date"}) == "2026-12-24"
    with pytest.raises(ValueError):
        convert("31.02.2026", {"type": "date"})
