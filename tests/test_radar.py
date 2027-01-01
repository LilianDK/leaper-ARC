"""Radar: Zuordnung zu Themen, Korrekturen, Verwaltung der Themen."""
import sqlite3

import storage
import topics
from storage.migrations import RADAR_TOPICS
from test_api import ADMIN, DELETER, USER, create, ids, save, table

TRAINING = "Super Kompetenzen in souveränem KI-Training."


def radar(client) -> dict:
    return client.get("/api/radar", headers=USER).json()


def note(client, partner_id: int, text: str) -> dict:
    return client.post("/api/notes", json={"partner_id": partner_id, "text": text}, headers=USER).json()


def found(client) -> dict:
    """Satz -> Name des Themas"""
    r = radar(client)
    names = {t["id"]: t["name"] for t in r["topics"]} | {None: None}
    return {i["sentence"]: names[i["topic"]] for i in r["items"]}


def ref(item: dict, **more) -> dict:
    return {"partner_id": item["partner_id"], "key": item["key"], **more}


def corrections() -> int:
    with sqlite3.connect(storage.base.DB_FILE) as con:
        return con.execute("SELECT COUNT(*) FROM radar_corrections").fetchone()[0]


def test_saetze_trennen():
    text = "Treffen am 12. Januar mit Dr. Meier. Können KI, z. B. Training!\n- Punkt eins\n\n- Punkt zwei"
    assert topics.sentences(text) == ["Treffen am 12. Januar mit Dr. Meier.", "Können KI, z. B. Training!", "Punkt eins", "Punkt zwei"]
    assert topics.sentences(" \n ") == []


def test_zuordnung():
    matcher = topics.Matcher([{"id": n, "name": n, "words": w} for n, w in RADAR_TOPICS.items()])
    for sentence, topic in {
        TRAINING: "KI & Sprachmodelle",
        "K8s und Kubernetes laufen stabil, auch die Server.": "Cloud & Betrieb",
        "Pentest hat Schwachstellen gefunden.": "IT-Sicherheit",
        "Bauteile aus Titan gefräst und geschweißt.": "Fertigung & Konstruktion",
        "Schwertransporte bis 100 Tonnen": "Logistik & Wartung",
        "Rechnung noch offen": None,
        "Telefonat auf Freitag verschoben.": None,
        "xyzzy": None,
        "…": None,
    }.items():
        assert matcher.match(sentence)[0] == topic, sentence
    # Der Name einer Person zählt nicht als Kompetenz
    assert matcher.match("Drohne")[0] == "Robotik & Sensorik"
    assert matcher.match("Drohne", frozenset({"drohne"}))[0] is None


def test_vorbehalt():
    assert topics.has_caveat("Leider kein echtes Know-how in Kubernetes.")
    assert topics.has_caveat("Eigenes KI-Training können sie nicht.")
    assert not topics.has_caveat("Hat Schwachstellen gefunden.")
    assert not topics.has_caveat("Keine Daten gehen nach außen.")


def test_kritik():
    for critical in ("Angebot kam zu spät.", "Immer wieder Ärger mit Rechnungen.", "Sind unzuverlässig.", "Waren mit der Cloud nicht zufrieden.",
                     "Es gab Probleme beim Hosting.", "Hat leider nicht funktioniert.", "Lieferung verspätet.", "Nie pünktlich.", "Kein echtes Know-how."):
        assert topics.is_critical(critical), critical
    for fine in ("Keine Probleme beim Hosting.", "Noch nie Ärger gehabt.", "Gar nicht schlecht.", "Finden Fehler schnell.", "Probleme wurden sofort gelöst.",
                 "Hat Schwachstellen gefunden.", "Läuft problemlos.", "Ohne größere Verzögerungen geliefert.", "Sehr zuverlässig."):
        assert not topics.is_critical(fine), fine


def test_notizen_ohne_kompetenz_bleiben_draussen(client):
    a, b = create(client, Name="A").json(), create(client, Name="B").json()
    save(client, [*table(client)["attributes"], {"name": "Beschreibung", "type": "text"}])
    texts = ["Erste Notiz", "Kunde seit 2015.", "Hat Interesse an unserem Projekt.", "Angebot kam zu spät.", "Betreiben Kubernetes, leider unzuverlässig."]
    note(client, a["id"], "\n".join(texts))
    client.put(f"/api/partners/{b['id']}", json={"version": b["version"], "values": {ids(client)["Beschreibung"]: "Bau von Satelliten."}}, headers=USER)
    items = radar(client)["items"]
    assert {i["partner_id"] for i in items if i["sentence"] in texts} == {a["id"]}  # Notizen zählen nur beim eigenen Partner
    assert [(found(client)[t] is not None, next(i["caveat"] for i in items if i["sentence"] == t)) for t in texts] == [
        (False, False), (False, False), (False, False), (False, True), (True, True)]


def test_quellen(client):
    p = create(client, Name="A").json()
    note(client, p["id"], f"{TRAINING} Jana meldet sich wegen Termin.")
    assert radar(client)["sources"] == []
    save(client, [*table(client)["attributes"], {"name": "Kurzbeschreibung", "type": "text"}])
    key = ids(client)["Kurzbeschreibung"]
    r = client.put(f"/api/partners/{p['id']}", json={"version": p["version"], "values": {key: f"Bau von Satelliten.\n{TRAINING}"}}, headers=USER)
    assert r.status_code == 200
    assert found(client) == {TRAINING: "KI & Sprachmodelle", "Jana meldet sich wegen Termin.": None, "Bau von Satelliten.": "Geodaten & Satelliten"}
    r = radar(client)
    assert r["sources"] == ["Kurzbeschreibung"]
    assert [i["attribute"] for i in r["items"] if i["sentence"] == TRAINING] == [None, key]  # je Herkunft einmal


def test_korrektur_gilt_fuer_alle_und_verschwindet_mit_dem_satz(client):
    p = create(client, Name="A").json()
    n = note(client, p["id"], TRAINING)
    r = radar(client)
    item, other = r["items"][0], r["topics"][3]["id"]
    assert not item["corrected"] and not item["caveat"]
    r = client.post("/api/radar/correct", json=ref(item, topic=other, caveat=True), headers=USER)
    assert r.status_code == 200
    changed = client.get("/api/radar", headers=ADMIN).json()["items"][0]
    assert (changed["topic"], changed["caveat"], changed["corrected"], changed["unsure"]) == (other, True, True, False)
    assert client.post("/api/radar/undo", json=ref(item), headers=USER).json()["items"][0] == item
    client.post("/api/radar/correct", json=ref(item, topic=None, caveat=True), headers=USER)  # Kritik am Partner insgesamt
    changed = radar(client)["items"][0]
    assert changed["topic"] is None and changed["caveat"] and changed["corrected"]
    client.put(f"/api/notes/{n['id']}", json={"revision": 1, "text": "Super Kompetenzen in KI."}, headers=USER)
    assert not radar(client)["items"][0]["corrected"] and corrections() == 0


def test_korrektur_abgelehnt(client):
    p = create(client, Name="A").json()
    note(client, p["id"], TRAINING)
    item = radar(client)["items"][0]
    for body in (ref(item, topic=999), {**ref(item, topic=None), "key": "x"}, {**ref(item, topic=None), "partner_id": 999}):
        assert client.post("/api/radar/correct", json=body, headers=USER).status_code == 404
    assert client.get("/api/radar").status_code == 401
    assert client.post("/api/radar/correct", json=ref(item, topic=None)).status_code == 401
    assert corrections() == 0


def test_partner_loeschen_entfernt_korrekturen(client):
    p = create(client, Name="A").json()
    note(client, p["id"], TRAINING)
    client.post("/api/radar/correct", json=ref(radar(client)["items"][0], topic=None), headers=USER)
    assert corrections() == 1
    assert client.delete(f"/api/partners/{p['id']}?version={p['version']}", headers=DELETER).status_code == 204
    assert corrections() == 0 and radar(client)["items"] == []


def test_themen_verwalten(client):
    p = create(client, Name="A").json()
    note(client, p["id"], "Backen hervorragendes Brot.")
    r = radar(client)
    assert [t["name"] for t in r["topics"]] == list(RADAR_TOPICS)
    client.post("/api/radar/correct", json=ref(r["items"][0], topic=r["topics"][7]["id"]), headers=USER)

    def put(wanted, revision=r["revision"], who=ADMIN):
        return client.put("/api/radar/topics", json={"revision": revision, "topics": wanted}, headers=who)

    wanted = [*r["topics"][:3], {"name": " Backwaren ", "words": ["Brot", " Brot", "", "Kuchen"]}]
    assert put(wanted, who=USER).status_code == 403
    assert put(wanted[:2]).status_code == 422
    assert put([*wanted, {"name": "Leer", "words": [" "]}]).status_code == 422
    assert put([*wanted, {"name": "backwaren", "words": ["Torte"]}]).status_code == 400
    assert put([*wanted, {"id": 999, "name": "Neu", "words": ["Torte"]}]).status_code == 400
    saved = put(wanted)
    assert saved.status_code == 200
    topic = saved.json()["topics"][-1]
    assert (topic["name"], topic["words"]) == ("Backwaren", ["Brot", "Kuchen"])
    assert found(client) == {"Backen hervorragendes Brot.": "Backwaren"} and corrections() == 0  # Korrektur zeigte auf ein entferntes Thema
    assert put(wanted).status_code == 409
    storage.init()
    assert len(radar(client)["topics"]) == 4  # Vorschläge kommen nicht zurück
