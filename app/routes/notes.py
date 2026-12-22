"""Notizen. Schreiben dürfen alle angemeldeten Nutzer, ändern und löschen nur eigene, ein Admin alle."""
from fastapi import APIRouter, Depends

import storage
from models import NoteNew, NoteUpdate
from portal import User, current_user
from tracing import traced

router = APIRouter()


@router.post("/notes", status_code=201)
def post_note(body: NoteNew, user: User = Depends(current_user)):
    with traced("create-note", user, content={"text": body.text}, partner_id=body.partner_id):
        return storage.notes.create(body.partner_id, body.text, user.name)


@router.put("/notes/{note_id}")
def put_note(note_id: int, body: NoteUpdate, user: User = Depends(current_user)):
    with traced("update-note", user, content={"text": body.text}, note_id=note_id):
        return storage.notes.update(note_id, body.revision, body.text, user.name, user.is_admin)


@router.delete("/notes/{note_id}", status_code=204)
def delete_note(note_id: int, revision: int, user: User = Depends(current_user)):
    with traced("delete-note", user, note_id=note_id):
        storage.notes.delete(note_id, revision, user.name, user.is_admin)
