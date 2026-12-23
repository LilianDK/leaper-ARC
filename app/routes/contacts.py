"""Personendaten auf Aktualität prüfen: bestätigen dürfen alle angemeldeten Nutzer, löschen nur der Nutzer „admin“.

Name und Adresse stehen im Inhalt der Anfrage statt in der Adresse, damit sie nicht in Zugriffsprotokollen landen.
"""
from fastapi import APIRouter, Depends

import storage
from models import ContactRef, ReviewIn
from portal import User, admin_user, current_user, deleter
from tracing import traced

router = APIRouter()


@router.post("/contacts/confirm")
def confirm_contact(body: ContactRef, user: User = Depends(current_user)):
    with traced("confirm-contact", user, partner_id=body.partner_id):
        return storage.contacts.confirm(body.partner_id, body.attribute, body.label, body.email, user.name)


@router.post("/contacts/delete")
def delete_contact(body: ContactRef, user: User = Depends(deleter)):
    with traced("delete-contact", user, partner_id=body.partner_id):
        return storage.contacts.delete(body.partner_id, body.attribute, body.label, body.email, user.name)


@router.put("/review", status_code=204)
def put_review(body: ReviewIn, user: User = Depends(admin_user)):
    with traced("update-review", user, months=body.months):
        storage.contacts.set_review_months(body.months)
