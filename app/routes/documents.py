"""Dokumentenablage (alle angemeldeten Nutzer)."""
from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse

import documents
import storage
from models import DocumentIn, DocumentNew
from portal import User, current_user
from tracing import traced

router = APIRouter()


@router.post("/documents", status_code=201)
def post_document(body: DocumentNew, user: User = Depends(current_user)):
    with traced("add-document", user, content={"url": body.url}, partner_id=body.partner_id, kind=body.kind):
        return documents.add(body.partner_id, body.kind, body.valid_until and body.valid_until.isoformat(), body.url, user.name)


@router.put("/documents/{document_id}")
def put_document(document_id: int, body: DocumentIn, user: User = Depends(current_user)):
    with traced("update-document", user, document_id=document_id, kind=body.kind):
        return storage.documents.update(document_id, body.kind, body.valid_until and body.valid_until.isoformat())


@router.get("/documents/{document_id}/file")
def get_document_file(document_id: int, user: User = Depends(current_user)):
    with traced("open-document", user, document_id=document_id):
        path, filename, media_type = documents.open_file(document_id)
    return FileResponse(path, media_type=media_type, filename=filename,
                        content_disposition_type="inline" if media_type == "application/pdf" else "attachment",
                        headers={"X-Content-Type-Options": "nosniff"})


@router.delete("/documents/{document_id}", status_code=204)
def delete_document(document_id: int, user: User = Depends(current_user)):
    with traced("delete-document", user, document_id=document_id):
        documents.delete(document_id)
