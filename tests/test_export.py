import io
from datetime import date

import yaml
from openpyxl import load_workbook

from test_api import USER, create, ids
from test_documents import LINK, add
from test_shares import link


def test_export_enthaelt_alles(client):
    a = create(client, Name="Müller: #1", Ansprechpartner=[{"label": "Anna", "email": "a@x.example"}],
               OPID=[{"label": "OP-1", "url": "https://op.example/1"}], **{"Industrie A": "Ja"}).json()["id"]
    b = create(client, Name="=1+1").json()["id"]
    assert link(client, a, b, 51).status_code == 200
    add(client, a, kind="cooperation", valid_until="2099-12-31")

    r = client.get("/api/export?format=yaml", headers=USER)
    assert r.headers["content-disposition"].endswith('.yaml"') and "Müller" in r.text
    data = yaml.safe_load(r.content)
    first, second = sorted(data["geschaeftspartner"], key=lambda p: p["id"])
    assert (first["id"], first["stufe"], second["stufe"], second["attribute"]["Name"]) == ("leaper-001", "Platin", "Stein", "=1+1")
    values = first["attribute"]
    assert values["Name"] == "Müller: #1" and values["Industrie A"] is True and values["Interne Kontakte"] is None
    assert values["Ansprechpartner"] == [{"name": "Anna", "email": "a@x.example"}]
    assert values["OPID"] == [{"bezeichnung": "OP-1", "link": "https://op.example/1"}]
    assert first["dokumente"] == [{"art": "Kooperationsvertrag", "bezeichnung": "NDA A.pdf", "link_oder_pfad": LINK, "gueltig_bis": date(2099, 12, 31)}]
    assert data["beteiligungen"] == [{"mutter": "leaper-001", "tochter": "leaper-002", "anteil_prozent": 51}]

    wb = load_workbook(io.BytesIO(client.get("/api/export", headers=USER).content))
    assert [c.value for c in wb["Dokumente"][2]][:5] == ["leaper-001", "Müller: #1", "Kooperationsvertrag", "NDA A.pdf", LINK]
    assert wb["Dokumente"]["F2"].value.date() == date(2099, 12, 31)


def test_export_nur_angemeldet_und_nur_bekannte_formate(client):
    assert client.get("/api/export?format=yaml").status_code == 401
    assert client.get("/api/export?format=csv", headers=USER).status_code in (400, 422)


def test_kontakte_zu_opid(client):
    def person(name, email):
        return {"label": name, "email": email}

    def opids(*names):
        return [{"label": n, "url": ""} for n in names]

    create(client, Name="A", OPID=opids("OP-1", "OP-2"), Ansprechpartner=[person("Anna", "a@x.example"), person("", "info@x.example")],
           **{"Interne Kontakte": [person("=Ole", "")]})
    create(client, Name="B", OPID=opids("op-1"))
    create(client, Name="C", OPID=opids("OP-3"), Ansprechpartner=[person("Carl", "c@x.example")])
    opid = ids(client)["OPID"]

    def rows(*labels):
        r = client.post("/api/export/contacts", json={"links": [{"attribute": opid, "label": n} for n in labels]}, headers=USER)
        assert 'filename="kontakte_' in r.headers["content-disposition"]
        return [list(row) for row in load_workbook(io.BytesIO(r.content)).active.iter_rows(values_only=True)]

    assert rows("OP-1") == [
        ["OPID", "ID", "Unternehmen", "Kontaktart", "Name", "E-Mail"],
        ["OP-1", "leaper-001", "A", "Ansprechpartner", "Anna", "a@x.example"],
        ["OP-1", "leaper-001", "A", "Ansprechpartner", None, "info@x.example"],
        ["OP-1", "leaper-001", "A", "Interne Kontakte", "=Ole", None],
        ["op-1", "leaper-002", "B", "kein Kontakt hinterlegt", None, None]]
    assert [r[0] for r in rows("OP-2", "OP-3")[1:]] == ["OP-2"] * 3 + ["OP-3"]
    assert client.post("/api/export/contacts", json={"links": []}, headers=USER).status_code == 422
    assert client.post("/api/export/contacts", json={"links": []}).status_code == 401
