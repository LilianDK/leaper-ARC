import pytest

import documents
from test_api import USER, create, table

PDF = b"%PDF-1.4\n..."


@pytest.fixture
def partner(client, tmp_path, monkeypatch):
    monkeypatch.setattr(documents, "DIRECTORY", tmp_path / "documents")
    return create(client, Name="A").json()["id"]


def upload(c, partner, name="nda.pdf", content=PDF, who=USER, **data):
    return c.post("/api/documents", data={"partner_id": partner, "kind": "nda", **data}, files={"file": (name, content)},
                  headers=who)


def files():
    return list(documents.DIRECTORY.glob("*")) if documents.DIRECTORY.exists() else []


def test_nur_angemeldet(client, partner):
    url = f"/api/documents/{upload(client, partner).json()['id']}"
    assert upload(client, partner, who={}).status_code == 401
    assert client.get(url + "/file").status_code == 401
    assert client.put(url, json={"kind": "other"}).status_code == 401
    assert client.delete(url).status_code == 401


def test_hochladen_aendern_oeffnen_loeschen(client, partner):
    d = upload(client, partner, name="../../böse Datei.pdf", valid_until="2027-03-31").json()
    assert (d["filename"], d["valid_until"], d["uploaded_by"]) == ("böse Datei.pdf", "2027-03-31", "test")
    assert "stored_as" not in d and len(files()) == 1 and table(client)["documents"] == [d]
    r = client.get(f"/api/documents/{d['id']}/file", headers=USER)
    assert r.content == PDF and r.headers["content-type"] == "application/pdf"
    assert r.headers["content-disposition"].startswith("inline") and r.headers["cache-control"] == "no-store"
    r = client.put(f"/api/documents/{d['id']}", json={"kind": "cooperation", "valid_until": None}, headers=USER)
    assert (r.json()["kind"], r.json()["valid_until"]) == ("cooperation", None)
    assert client.delete(f"/api/documents/{d['id']}", headers=USER).status_code == 204
    assert files() == [] and table(client)["documents"] == []


@pytest.mark.parametrize("name,content", [("a.html", b"<script>"), ("a.pdf", b"<script>"), ("a.docx", PDF), ("", PDF)])
def test_nur_pdf_und_word(client, partner, name, content):
    assert upload(client, partner, name=name, content=content).status_code in (400, 422)
    assert files() == []


def test_zu_gross_und_unbekannter_partner(client, partner, monkeypatch):
    assert upload(client, 999).status_code == 404
    monkeypatch.setattr(documents, "MAX_BYTES", 5)
    assert upload(client, partner).status_code == 413
    assert files() == []


def test_partner_mit_dokumenten_bleibt(client, partner):
    d = upload(client, partner).json()["id"]
    assert client.delete(f"/api/partners/{partner}?version=1", headers=USER).status_code == 400
    client.delete(f"/api/documents/{d}", headers=USER)
    assert client.delete(f"/api/partners/{partner}?version=1", headers=USER).status_code == 204
