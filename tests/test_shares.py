import io

import pytest
from openpyxl import load_workbook

from test_api import DELETER, USER, create, table


def link(c, parent, child, percent=None):
    return c.put(f"/api/shares/{parent}/{child}", json={"percent": percent}, headers=USER)


@pytest.fixture
def abc(client):
    return [create(client, Name=n).json()["id"] for n in ("A", "B", "C")]


def test_nur_angemeldet(client, abc):
    a, b, _ = abc
    assert client.put(f"/api/shares/{a}/{b}", json={"percent": 5}).status_code == 401
    assert client.delete(f"/api/shares/{a}/{b}").status_code == 401


def test_mehrere_muetter_bis_100_prozent(client, abc):
    a, b, c = abc
    assert link(client, a, c, 60).status_code == 200
    r = link(client, b, c, 40.5)
    assert r.status_code == 400 and "Frei sind noch 40 %" in r.json()["detail"]
    assert link(client, b, c, 40).status_code == 200
    assert link(client, a, c, 55.5).status_code == 200  # eigener alter Anteil zählt nicht mit
    assert {(s["parent"], s["percent"]) for s in table(client)["shares"]} == {(a, 55.5), (b, 40)}


def test_drittel_ergeben_hundert(client, abc):
    a, b, c = abc
    d = create(client, Name="D").json()["id"]
    assert [link(client, x, d, p).status_code for x, p in ((a, 33.3), (b, 33.3), (c, 33.4))] == [200] * 3


def test_keine_kreise(client, abc):
    a, b, c = abc
    assert link(client, a, a, 10).status_code == 400
    assert link(client, a, b, 10).status_code == 200
    assert link(client, b, c, 10).status_code == 200
    assert link(client, b, a, 10).status_code == 400
    assert link(client, c, a, 10).status_code == 400


@pytest.mark.parametrize("percent", [0, -1, 100.1])
def test_ungueltiger_anteil(client, abc, percent):
    assert link(client, abc[0], abc[1], percent).status_code == 422


def test_unbekannter_anteil_und_partner(client, abc):
    assert link(client, abc[0], abc[1]).json() == [{"parent": abc[0], "child": abc[1], "percent": None}]
    assert link(client, abc[0], 999, 10).status_code == 404


def test_loesen_und_partner_loeschen(client, abc):
    a, b, c = abc
    link(client, a, b, 50), link(client, b, c, 50), link(client, a, c, 20)
    assert len(client.delete(f"/api/shares/{a}/{c}", headers=USER).json()) == 2
    assert client.delete(f"/api/partners/{b}?version=1", headers=DELETER).status_code == 204
    assert table(client)["shares"] == []


def test_excel_blatt(client, abc):
    link(client, abc[0], abc[1], 51)
    wb = load_workbook(io.BytesIO(client.get("/api/export", headers=USER).content))
    assert [[c.value for c in r] for r in wb["Beteiligungen"]] == [
        ["Mutter-ID", "Mutter", "Tochter-ID", "Tochter", "Anteil in %"], ["leaper-001", "A", "leaper-002", "B", 51]]
