import io
from datetime import date

import pytest
from openpyxl import load_workbook

from test_api import USER, create
from test_documents import add
from tiers import tiers

TODAY = date(2027, 1, 15)
OLD, LAST_DAY = "2027-01-14", "2027-01-15"


@pytest.mark.parametrize("documents,expected", [
    ([("cooperation", None)], "Platin"), ([("cooperation", LAST_DAY), ("nda", None)], "Platin"),
    ([("nda", None)] * 3, "Gold"), ([("nda", None)] * 4 + [("cooperation", OLD)], "Gold"),
    ([("nda", None)] * 2 + [("nda", OLD)], "Silber"), ([("nda", LAST_DAY)], "Silber"),
    ([("nda", OLD), ("other", None)], None), ([], None)])
def test_stufen(documents, expected):
    rows = [{"partner_id": 1, "kind": kind, "valid_until": until} for kind, until in documents]
    assert tiers(rows, TODAY).get(1) == expected


def test_stufe_in_excel(client):
    a = create(client, Name="A").json()["id"]
    create(client, Name="B")
    add(client, a, kind="cooperation")
    ws = load_workbook(io.BytesIO(client.get("/api/export", headers=USER).content)).active
    assert {row[2]: row[1] for row in ws.iter_rows(values_only=True)} == {"Name": "Stufe", "A": "Platin", "B": "Stein"}
