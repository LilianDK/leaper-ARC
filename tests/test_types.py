import json
import sqlite3

import pytest

import storage
from test_api import USER, create, ids, save, table
from value_types import contacts_from_text, convert

LINKS = {"type": "links"}


def test_mehrfachauswahl(client):
    sector = str(ids(client)["KRITIS-Sektoren"])
    assert create(client, Name="A", **{"KRITIS-Sektoren": ["Wasser", "Energie"]}).json()["values"][sector] == ["Energie", "Wasser"]
    assert create(client, Name="B", **{"KRITIS-Sektoren": ["Raumschiffe"]}).status_code == 400
    assert create(client, Name="C", **{"KRITIS-Sektoren": []}).json()["values"][sector] is None
    attributes = table(client)["attributes"]
    a = next(x for x in attributes if x["name"] == "KRITIS-Sektoren")
    options = a["options"]
    a["type"] = "select"
    assert save(client, attributes).status_code == 409  # zwei Werte passen nicht in eine einfache Auswahl
    a["type"], a["options"] = "text", []
    assert save(client, attributes).status_code == 200
    assert table(client)["partners"][0]["values"][sector] == "Energie; Wasser"
    a["type"], a["options"] = "multi", options
    assert save(client, attributes).status_code == 200
    assert table(client)["partners"][0]["values"][sector] == ["Energie", "Wasser"]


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
    monkeypatch.setattr(storage.base, "DB_FILE", tmp_path / "alt.db")
    con = sqlite3.connect(storage.base.DB_FILE)  # Stand 1.0.0
    con.executescript("""
        CREATE TABLE attributes (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, type TEXT NOT NULL,
          required INTEGER NOT NULL, options TEXT NOT NULL, position INTEGER NOT NULL, active INTEGER NOT NULL DEFAULT 1);
        CREATE TABLE meta (key TEXT PRIMARY KEY, value INTEGER NOT NULL);
        INSERT INTO attributes (name, type, required, options, position) VALUES ('Firma', 'text', 1, '[]', 0);
        INSERT INTO meta VALUES ('revision', 7);""")
    con.close()
    storage.init()
    schema = storage.attributes.load()
    assert [a["name"] for a in schema["attributes"]] == ["Firma", "Industrie A", "Industrie B", "OPID", "KRITIS-Sektoren", "Interne Kontakte"]
    storage.attributes.save(schema["revision"], schema["attributes"][:1])
    storage.init()
    assert [a["name"] for a in storage.attributes.load()["attributes"]] == ["Firma"]


def stand_1_3(client, *extra):
    """Datenbank auf den Stand von 1.3.0 bringen: Industrie A und B als Mehrfachauswahl, dazu eigene Attribute."""
    con = sqlite3.connect(storage.base.DB_FILE)
    con.execute("UPDATE attributes SET type = 'multi', options = ? WHERE name LIKE 'Industrie _'", (json.dumps(storage.migrations.INDUSTRIES),))
    con.execute("DELETE FROM attributes WHERE name = 'KRITIS-Sektoren'")
    con.execute("DELETE FROM meta WHERE key = 'attributes_1_4'")
    for name in extra:
        con.execute("INSERT INTO attributes (name, type, required, options, position) VALUES (?, 'multi', 0, '[\"Wasser\"]', 99)", (name,))
    con.commit()
    con.close()


def test_industrien_werden_ja_nein_und_branchen_bleiben(client):
    stand_1_3(client)
    old = ids(client)["Industrie A"]
    create(client, Name="Mit", **{"Industrie A": ["Logistik"]}), create(client, Name="Ohne")
    storage.init()
    t, new = table(client), ids(client)
    types = [(a["name"], a["type"]) for a in t["attributes"]]
    assert types[6:] == [("Industrie A", "boolean"), ("Industrie B", "boolean"), ("OPID", "links"), ("KRITIS-Sektoren", "multi")]
    assert [p["values"][str(new["Industrie A"])] for p in t["partners"]] == [True, None]
    assert [(a["id"], a["name"]) for a in t["removed"]] == [(old, "Industrie A (Branchen)")]
    assert save(client, t["attributes"] + t["removed"]).status_code == 200  # wiederherstellen
    assert table(client)["partners"][0]["values"][str(old)] == ["Logistik"]
    storage.init()
    assert len(table(client)["attributes"]) == 11


def test_eigenes_kritis_attribut_bleibt_allein(client):
    stand_1_3(client, "Kritis Sektoren")
    create(client, Name="A", **{"Kritis Sektoren": ["Wasser"]})
    storage.init()
    t = table(client)
    assert [a["name"] for a in t["attributes"] if "kritis" in a["name"].lower()] == ["Kritis Sektoren"]
    assert t["partners"][0]["values"][str(ids(client)["Kritis Sektoren"])] == ["Wasser"]


def test_nur_ausfuellbar_bei_ja(client):
    old = create(client, Name="Alt", **{"KRITIS-Sektoren": ["Wasser"]}).json()  # vor der Regel eingetragen
    i, attributes = ids(client), table(client)["attributes"]
    sectors = next(a for a in attributes if a["name"] == "KRITIS-Sektoren")
    sectors.update(depends_on=i["Industrie A"], required=True)
    assert save(client, attributes).status_code == 200

    r = create(client, Name="A", **{"KRITIS-Sektoren": ["Wasser"]})
    assert r.status_code == 400 and "„Industrie A“ auf Ja" in r.json()["detail"]
    assert create(client, Name="A", **{"Industrie A": "Nein", "KRITIS-Sektoren": ["Wasser"]}).status_code == 400
    assert create(client, Name="A").status_code == 201  # Pflichtfeld gilt nur bei Ja
    assert create(client, Name="A", **{"Industrie A": "Ja"}).status_code == 400
    p = create(client, Name="A", **{"Industrie A": "Ja", "KRITIS-Sektoren": ["Wasser"]}).json()

    def put(partner, **values):
        body = {"version": partner["version"], "values": {i[k]: v for k, v in values.items()}}
        return client.put(f"/api/partners/{partner['id']}", json=body, headers=USER)
    assert put(p, **{"Industrie A": "Nein"}).status_code == 400  # Sektoren gehen nie still verloren
    assert put(p, **{"Industrie A": "Nein", "KRITIS-Sektoren": []}).status_code == 200

    r = put(old, Name="Alt 2", **{"KRITIS-Sektoren": ["Wasser"]})  # alter Wert darf bleiben, aber nicht wachsen
    assert r.json()["values"][str(i["KRITIS-Sektoren"])] == ["Wasser"]
    assert put(r.json(), **{"KRITIS-Sektoren": ["Wasser", "Energie"]}).status_code == 400


def test_abhaengigkeit_nur_von_ja_nein(client):
    i = ids(client)
    for name, target in [("KRITIS-Sektoren", i["Ort"]), ("KRITIS-Sektoren", 999), ("Industrie B", i["Industrie A"])]:
        attributes = table(client)["attributes"]
        next(a for a in attributes if a["name"] == name)["depends_on"] = target
        assert save(client, attributes).status_code == 400
    attributes = table(client)["attributes"]
    next(a for a in attributes if a["name"] == "KRITIS-Sektoren")["depends_on"] = i["Industrie A"]
    assert save(client, [a for a in attributes if a["name"] != "Industrie A"]).status_code == 400


def plain(people):
    """Personen ohne die Prüfangaben, siehe test_contacts.py"""
    return people and [{"label": c["label"], "email": c["email"]} for c in people]


def test_mehrere_ansprechpartner(client):
    contacts = [{"label": "Anna Beck", "email": "anna@a.example"}, {"label": "", "email": "info@a.example"}, {"label": " ", "email": ""}]
    r = create(client, Name="A", Ansprechpartner=contacts)
    assert plain(r.json()["values"][str(ids(client)["Ansprechpartner"])]) == [contacts[0], {"label": "info@a.example", "email": "info@a.example"}]
    for bad in ("anna", "a b@c.example", "a@b?cc=x@y.example", "<a@b.example>"):
        assert create(client, Name="B", Ansprechpartner=[{"label": "x", "email": bad}]).status_code == 400


@pytest.mark.parametrize("names,emails,expected", [
    ("Anna Beck", "a@x.example", [("Anna Beck", "a@x.example")]),
    ("Anna; Tom", "a@x.example, t@x.example", [("Anna", "a@x.example"), ("Tom", "t@x.example")]),
    ("Anna", "a@x.example b@x.example", [("Anna", "a@x.example"), ("Anna", "b@x.example")]),
    ("Anna; Tom", "info@x.example", [("Anna", ""), ("Tom", ""), ("", "info@x.example")]),
    ("Anna <a@x.example>; Tom (t@x.example)", None, [("Anna", "a@x.example"), ("Tom", "t@x.example")]),
    ("Anna", "siehe Webseite", [("Anna", ""), ("siehe Webseite", "")]),
    (None, "a@x.example", [("", "a@x.example")]), ("Anna", None, [("Anna", "")]), (None, None, [])])
def test_ansprechpartner_aus_text(names, emails, expected):
    assert [(c["label"], c["email"]) for c in contacts_from_text(names, emails)] == expected


def test_ansprechpartner_und_email_werden_zusammengefuehrt(client):
    con = sqlite3.connect(storage.base.DB_FILE)  # Stand vor 1.5.0
    con.executescript("""
        UPDATE attributes SET type = 'text' WHERE name = 'Ansprechpartner';
        INSERT INTO attributes (name, type, required, options, position) VALUES ('E-Mail', 'text', 0, '[]', 3);
        DELETE FROM attributes WHERE name = 'Interne Kontakte';
        DELETE FROM meta WHERE key = 'attributes_1_5';""")
    con.close()
    create(client, Name="A", Ansprechpartner="Anna Beck", **{"E-Mail": "a@x.example"}), create(client, Name="B")
    storage.init()
    t, i = table(client), ids(client)
    assert "E-Mail" not in i and [a["name"] for a in t["removed"]] == ["Ansprechpartner (Text)", "E-Mail (Text)"]
    values = [p["values"][str(i["Ansprechpartner"])] for p in t["partners"]]
    assert [plain(v) for v in values] == [[{"label": "Anna Beck", "email": "a@x.example"}], None]
    names = [a["name"] for a in t["attributes"]]
    assert names[names.index("Ansprechpartner") + 1] == "Interne Kontakte"
    version = t["revision"]
    storage.init()
    assert table(client)["revision"] == version
