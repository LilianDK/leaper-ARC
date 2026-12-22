import sqlite3

import pytest

import storage
from test_api import create, ids, save, table
from value_types import convert

LINKS = {"type": "links"}


def test_mehrfachauswahl(client):
    industry = str(ids(client)["Industrie A"])
    assert create(client, Name="A", **{"Industrie A": ["Logistik", "Energie"]}).json()["values"][industry] == ["Energie", "Logistik"]
    assert create(client, Name="B", **{"Industrie A": ["Raumfahrt"]}).status_code == 400
    assert create(client, Name="C", **{"Industrie A": []}).json()["values"][industry] is None
    attributes = table(client)["attributes"]
    a = next(x for x in attributes if x["name"] == "Industrie A")
    options = a["options"]
    a["type"] = "select"
    assert save(client, attributes).status_code == 409  # zwei Werte passen nicht in eine einfache Auswahl
    a["type"], a["options"] = "text", []
    assert save(client, attributes).status_code == 200
    assert table(client)["partners"][0]["values"][industry] == "Energie; Logistik"
    a["type"], a["options"] = "multi", options
    assert save(client, attributes).status_code == 200
    assert table(client)["partners"][0]["values"][industry] == ["Energie", "Logistik"]


def test_mehrere_opid_je_partner(client):
    links = [{"label": "OP-1", "url": "https://crm.example/op/1"}, {"label": "", "url": "https://crm.example/op/OP-2/"}]
    r = create(client, Name="A", OPID=links + [{"label": " ", "url": ""}])
    assert r.json()["values"][str(ids(client)["OPID"])] == [links[0], {"label": "OP-2", "url": links[1]["url"]}]
    attributes = table(client)["attributes"]
    next(a for a in attributes if a["name"] == "OPID")["type"] = "text"
    r = save(client, attributes)  # würde Links verlieren
    assert r.status_code == 409 and "OP-1 (https://crm.example/op/1)" in r.json()["detail"]


@pytest.mark.parametrize("url", ["javascript:alert(1)", "data:text/html,x", "crm.example/1", "https://", "https://a b", "https://[x"])
def test_nur_weblinks(url):
    with pytest.raises(ValueError):
        convert([{"label": "x", "url": url}], LINKS)


def test_links_doppelt_oder_kaputt():
    for bad in ([{"label": "a"}, {"label": "A"}], ["a"], [{"label": 1}]):
        with pytest.raises(ValueError):
            convert(bad, LINKS)
    assert convert("OP-1; https://x.example/OP-2", LINKS) == [
        {"label": "OP-1", "url": ""}, {"label": "OP-2", "url": "https://x.example/OP-2"}]


def test_vorhandene_installation_bekommt_neue_attribute_einmal(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_FILE", tmp_path / "alt.db")
    con = sqlite3.connect(storage.DB_FILE)  # Stand 1.0.0
    con.executescript("""
        CREATE TABLE attributes (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, type TEXT NOT NULL,
          required INTEGER NOT NULL, options TEXT NOT NULL, position INTEGER NOT NULL, active INTEGER NOT NULL DEFAULT 1);
        CREATE TABLE meta (key TEXT PRIMARY KEY, value INTEGER NOT NULL);
        INSERT INTO attributes (name, type, required, options, position) VALUES ('Firma', 'text', 1, '[]', 0);
        INSERT INTO meta VALUES ('revision', 7);""")
    con.close()
    storage.init()
    schema = storage.load_schema()
    assert [a["name"] for a in schema["attributes"]] == ["Firma", "Industrie A", "Industrie B", "OPID"]
    storage.save_attributes(schema["revision"], schema["attributes"][:1])
    storage.init()
    assert [a["name"] for a in storage.load_schema()["attributes"]] == ["Firma"]
