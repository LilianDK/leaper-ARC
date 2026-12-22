import sqlite3

import pytest

import documents
import storage
from test_api import DELETER, USER, create, table

PDF = b"%PDF-1.4\n..."
LINK = "https://dms.example/ablage/NDA%20A.pdf"


@pytest.fixture
def partner(client, tmp_path, monkeypatch):
    monkeypatch.setattr(documents, "DIRECTORY", tmp_path / "documents")
    return create(client, Name="A").json()["id"]


def add(c, partner, url=LINK, who=USER, **data):
    return c.post("/api/documents", json={"partner_id": partner, "kind": "nda", "url": url, **data}, headers=who)


def old_file(partner):
    """Hochgeladene Datei, wie 1.2.0 sie hinterlassen hat: Tabelle noch ohne Spalte url."""
    documents.DIRECTORY.mkdir()
    (documents.DIRECTORY / "abc.pdf").write_bytes(PDF)
    con = sqlite3.connect(storage.base.DB_FILE)
    con.execute("ALTER TABLE documents DROP COLUMN url")
    con.execute("INSERT INTO documents (partner_id, kind, filename, stored_as, size, uploaded_at, uploaded_by) "
                "VALUES (?, 'nda', 'böse Datei.pdf', 'abc.pdf', 12, '2026-12-22T00:00:00+00:00', 'test')", (partner,))
    con.commit()
    con.close()
    storage.init()


def test_nur_angemeldet(client, partner):
    url = f"/api/documents/{add(client, partner).json()['id']}"
    assert add(client, partner, who={}).status_code == 401
    assert client.get(url + "/file").status_code == 401
    assert client.put(url, json={"kind": "other"}).status_code == 401
    assert client.delete(url).status_code == 401


def test_link_anlegen_aendern_loeschen(client, partner):
    d = add(client, partner, valid_until="2027-03-31").json()
    assert (d["filename"], d["url"], d["valid_until"], d["uploaded_by"]) == ("NDA A.pdf", LINK, "2027-03-31", "test")
    assert "stored_as" not in d and table(client)["documents"] == [d]
    url = f"/api/documents/{d['id']}"
    assert client.get(url + "/file", headers=USER).status_code == 404
    r = client.put(url, json={"kind": "cooperation", "valid_until": None}, headers=USER).json()
    assert (r["kind"], r["valid_until"], r["url"]) == ("cooperation", None, LINK)
    assert client.delete(url, headers=USER).status_code == 204
    assert table(client)["documents"] == []


@pytest.mark.parametrize("kind", ["nda", "cooperation", "other"])
@pytest.mark.parametrize("given,stored,name", [
    (r"\\server\Verträge\Koop A.pdf", r"\\server\Verträge\Koop A.pdf", "Koop A.pdf"),
    (r' "P:\Recht\NDA.docx" ', r"P:\Recht\NDA.docx", "NDA.docx"),
    ("/mnt/recht/nda.pdf", "/mnt/recht/nda.pdf", "nda.pdf"),
    ("//server/recht/", "//server/recht/", "recht"),
    ("https://dms.example", "https://dms.example", "dms.example")])
def test_link_oder_pfad_fuer_jede_art(client, partner, kind, given, stored, name):
    d = add(client, partner, url=given, kind=kind).json()
    assert (d["url"], d["filename"], d["kind"]) == (stored, name, kind)


@pytest.mark.parametrize("url", ["javascript:alert(1)", "data:text/html,x", "nda.pdf", "", "P:", "/", "P:\\a\nb", "file:///c:/a.pdf"])
def test_anderes_wird_abgelehnt(client, partner, url):
    assert add(client, partner, url=url).status_code == 400


def test_unbekannter_partner(client):
    assert add(client, 999).status_code == 404


def test_alte_datei_bleibt_abrufbar_bis_man_sie_loescht(client, partner):
    old_file(partner)
    [d] = table(client)["documents"]
    r = client.get(f"/api/documents/{d['id']}/file", headers=USER)
    assert r.content == PDF and r.headers["content-type"] == "application/pdf"
    assert r.headers["content-disposition"].startswith("inline") and r.headers["cache-control"] == "no-store"
    r = client.put(f"/api/documents/{d['id']}", json={"kind": "other", "valid_until": "2027-01-01"}, headers=USER).json()
    assert (r["kind"], r["valid_until"], r["url"]) == ("other", "2027-01-01", None)
    assert client.delete(f"/api/documents/{d['id']}", headers=USER).status_code == 204
    assert list(documents.DIRECTORY.iterdir()) == []


def test_partner_mit_dokumenten_bleibt(client, partner):
    d = add(client, partner).json()["id"]
    assert client.delete(f"/api/partners/{partner}?version=1", headers=DELETER).status_code == 400
    client.delete(f"/api/documents/{d}", headers=USER)
    assert client.delete(f"/api/partners/{partner}?version=1", headers=DELETER).status_code == 204
