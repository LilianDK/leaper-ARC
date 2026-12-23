"""Attribute, Geschäftspartner und Beteiligungen."""
from fastapi import APIRouter, Depends

import storage
from models import AttributesIn, PartnerIn, PartnerUpdate, ShareIn
from portal import User, admin_user, current_user, partner_deleter
from tracing import traced

router = APIRouter()


# ---------- Attribute (nur Admin) ----------
@router.put("/attributes")
def put_attributes(body: AttributesIn, user: User = Depends(admin_user)):
    wanted = [a.model_dump() for a in body.attributes]
    # Attributnamen sind Struktur, keine Partnerdaten, und stehen deshalb immer im Trace
    with traced("update-attributes", user, attributes=[f"{a['name']} ({a['type']})" for a in wanted]):
        return storage.attributes.save(body.revision, wanted)


# ---------- Geschäftspartner (alle angemeldeten Nutzer, löschen nur der Nutzer „admin“) ----------
@router.get("/table")
def get_table(user: User = Depends(current_user)):
    table = storage.table.load()
    if not user.is_admin:
        table.pop("removed")
    return table


@router.post("/partners", status_code=201)
def post_partner(body: PartnerIn, user: User = Depends(current_user)):
    with traced("create-partner", user, content=body.values) as span:
        partner = storage.partners.create(body.values, user.name)
        span.update(output={"id": partner["id"]})
        return partner


@router.put("/partners/{partner_id}")
def put_partner(partner_id: int, body: PartnerUpdate, user: User = Depends(current_user)):
    with traced("update-partner", user, content=body.values, partner_id=partner_id):
        return storage.partners.update(partner_id, body.version, body.values, user.name)


@router.delete("/partners/{partner_id}", status_code=204)
def delete_partner(partner_id: int, version: int, user: User = Depends(partner_deleter)):
    with traced("delete-partner", user, partner_id=partner_id):
        storage.partners.delete(partner_id, version)


# ---------- Beteiligungen (alle angemeldeten Nutzer) ----------
@router.put("/shares/{parent}/{child}")
def put_share(parent: int, child: int, body: ShareIn, user: User = Depends(current_user)):
    with traced("save-share", user, content=body.model_dump(), parent_id=parent, child_id=child):
        return storage.shares.save(parent, child, body.percent)


@router.delete("/shares/{parent}/{child}")
def delete_share(parent: int, child: int, user: User = Depends(current_user)):
    with traced("delete-share", user, parent_id=parent, child_id=child):
        return storage.shares.delete(parent, child)
