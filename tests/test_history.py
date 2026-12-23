"""Verlauf im Radar: Beginn und Ende von Sätzen und Dokumenten."""
import sqlite3

import pytest

import storage
from test_api import DELETER, USER, create, ids, save, table
from test_radar import TRAINING, note, radar, ref

OLD, OLDER = "2026-02-03T10:00:00+00:00", "2025-12-01T10:00:00+00:00"
SATELLITES, CLOUD = "Bau von Satelliten.", "Betrieb von Servern in der Cloud."


def sql(command: str, *values) -> list:
    with sqlite3.connect(storage.base.DB_FILE) as con:
        return con.execute(command, values).fetchall()


@pytest.fixture
def partner(client):
    """Partner mit einer Beschreibung, die seit OLD bekannt ist"""
    save(client, [*table(client)["attributes"], {"name": "Beschreibung", "type": "text"}])
    p = create(client, Name="A", Beschreibung=f"{SATELLITES} {CLOUD}").json()
    sql("UPDATE radar_since SET since = ?", OLD)
    return p


def describe(client, p: dict, text: str | None) -> dict:
    r = client.put(f"/api/partners/{p['id']}", json={"version": p["version"], "values": {ids(client)["Beschreibung"]: text}}, headers=USER)
    assert r.status_code == 200
    return r.json()


def since(client) -> dict:
    return {i["sentence"]: i["since"] for i in radar(client)["items"]}


def topic(client, name: str) -> int:
    return next(t["id"] for t in radar(client)["topics"] if t["name"] == name)


def test_beschreibung_aendern(client, partner):
    assert since(client) == {SATELLITES: OLD, CLOUD: OLD} and radar(client)["past"] == []
    p = describe(client, partner, f"{CLOUD}\n{TRAINING}")
    dates = since(client)
    assert dates[CLOUD] == OLD and dates[TRAINING] > OLD
    [gone] = radar(client)["past"]
    assert (gone["partner_id"], gone["topic"], gone["since"]) == (p["id"], topic(client, "Geodaten & Satelliten"), OLD) and gone["until"] > OLD
    describe(client, p, CLOUD)  # am selben Tag ergänzt und wieder entfernt: keine Entwicklung
    assert len(radar(client)["past"]) == 1
    stored = str([sql(f"SELECT * FROM {t}") for t in ("radar_since", "radar_past")])
    assert "Satelliten" not in stored and "Training" not in stored


def test_beginn_vor_dem_update_unbekannt(client, partner):
    sql("DELETE FROM radar_since")
    assert since(client) == {SATELLITES: None, CLOUD: None}
    describe(client, partner, CLOUD)
    assert since(client) == {CLOUD: None} and radar(client)["past"][0]["since"] is None


def test_korrektur_und_thema_im_verlauf(client, partner):
    item = next(i for i in radar(client)["items"] if i["sentence"] == SATELLITES)
    wanted = topic(client, "Robotik & Sensorik")
    client.post("/api/radar/correct", json=ref(item, topic=wanted, caveat=True), headers=USER)
    p = describe(client, partner, CLOUD)
    [gone] = radar(client)["past"]
    assert (gone["topic"], gone["caveat"]) == (wanted, 1)
    item = radar(client)["items"][0]
    client.post("/api/radar/correct", json=ref(item, topic=None), headers=USER)
    describe(client, p, None)
    assert len(radar(client)["past"]) == 1  # stand nicht im Radar
    r = radar(client)
    kept = [t for t in r["topics"] if t["id"] != wanted]
    assert client.put("/api/radar/topics", json={"revision": r["revision"], "topics": kept}, headers=DELETER).json()["past"] == []


def test_notizen(client):
    p = create(client, Name="A").json()
    n = note(client, p["id"], f"{TRAINING} {CLOUD}")
    sql("UPDATE notes SET created_at = ?", OLD)
    assert since(client) == {TRAINING: OLD, CLOUD: OLD} and sql("SELECT * FROM radar_since") == []
    changed = client.put(f"/api/notes/{n['id']}", json={"revision": 1, "text": f"{TRAINING} {SATELLITES}"}, headers=USER).json()
    dates = since(client)
    assert dates[TRAINING] == OLD and dates[SATELLITES] > OLD
    assert radar(client)["past"] == []
    assert client.delete(f"/api/notes/{n['id']}?revision={changed['revision']}", headers=USER).status_code == 204
    assert radar(client)["items"] == radar(client)["past"] == sql("SELECT * FROM radar_since") == []


def test_geloeschte_dokumente(client):
    p = create(client, Name="A").json()

    def add(kind: str, uploaded: str, valid_until: str | None = None) -> None:
        d = client.post("/api/documents", json={"partner_id": p["id"], "kind": kind, "url": "https://dms.example/x.pdf", "valid_until": valid_until}, headers=USER).json()
        sql("UPDATE documents SET uploaded_at = ? WHERE id = ?", uploaded, d["id"])
        assert client.delete(f"/api/documents/{d['id']}", headers=USER).status_code == 204

    add("nda", OLDER, "2026-01-31")
    add("cooperation", OLD)
    add("other", OLD)
    add("nda", storage.base.now())  # gleich wieder gelöscht: war ein Versehen
    past = [(d["kind"], d["since"], d["until"]) for d in radar(client)["past_documents"]]
    assert past == [("nda", OLDER, "2026-01-31"), ("cooperation", OLD, storage.base.now()[:10])]


def test_partner_loeschen_entfernt_verlauf(client, partner):
    p = describe(client, partner, CLOUD)
    sql("INSERT INTO documents_past VALUES (?, 'nda', ?, ?)", p["id"], OLDER, OLD)
    assert client.delete(f"/api/partners/{p['id']}?version={p['version']}", headers=DELETER).status_code == 204
    assert [sql(f"SELECT * FROM {t}") for t in ("radar_since", "radar_past", "documents_past")] == [[], [], []]
