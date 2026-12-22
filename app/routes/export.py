"""Export als Excel und YAML (alle angemeldeten Nutzer)."""
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends
from fastapi.responses import Response

import storage
from excel import build_contacts, build_workbook
from models import ContactsExport
from portal import User, current_user
from tracing import traced
from yaml_export import build_yaml

router = APIRouter()


EXPORTS = {
    "xlsx": (build_workbook, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    "yaml": (build_yaml, "application/yaml"),
}


def download(content: bytes, name: str, format: str) -> Response:
    filename = f"{name}_{datetime.now():%Y%m%d_%H%M%S}.{format}"
    return Response(content, media_type=EXPORTS[format][1], headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.get("/export")
def export(format: Literal["xlsx", "yaml"] = "xlsx", user: User = Depends(current_user)):
    build, _ = EXPORTS[format]
    with traced("export-yaml" if format == "yaml" else "export-excel", user) as span:
        table = storage.table.load()
        content = build(table)
        span.update(output={"partners": len(table["partners"])})
    return download(content, "geschaeftspartner", format)


@router.post("/export/contacts")
def export_contacts(body: ContactsExport, user: User = Depends(current_user)):
    """Kontakte aller Geschäftspartner, die an einer der gewählten OPIDs hängen."""
    with traced("export-contacts", user, content=body.model_dump(), links=len(body.links)):
        table = storage.table.load()
        content = build_contacts(table, [(link.attribute, link.label) for link in body.links])
    return download(content, "kontakte", "xlsx")
