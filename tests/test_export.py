import io
from datetime import date

import yaml
from openpyxl import load_workbook

from test_api import USER, create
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
