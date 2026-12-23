"""Radar: ansehen und Zuordnungen korrigieren dürfen alle angemeldeten Nutzer, Themen verwalten nur Admins."""
from fastapi import APIRouter, Depends

import storage
from models import CorrectionIn, SentenceRef, TopicsIn
from portal import User, admin_user, current_user
from tracing import traced

router = APIRouter()


@router.get("/radar")
def get_radar(_user: User = Depends(current_user)):
    return storage.radar.read()


@router.put("/radar/topics")
def put_topics(body: TopicsIn, user: User = Depends(admin_user)):
    wanted = [t.model_dump() for t in body.topics]
    # Themen sind Struktur, keine Partnerdaten, wie die Attributnamen
    with traced("update-radar-topics", user, topics=[t["name"] for t in wanted]):
        return storage.radar.save_topics(body.revision, wanted)


@router.post("/radar/correct")
def post_correction(body: CorrectionIn, user: User = Depends(current_user)):
    with traced("correct-radar", user, partner_id=body.partner_id):
        return storage.radar.correct(body.partner_id, body.key, body.topic, body.caveat)


@router.post("/radar/undo")
def post_undo(body: SentenceRef, user: User = Depends(current_user)):
    with traced("undo-radar-correction", user, partner_id=body.partner_id):
        return storage.radar.undo(body.partner_id, body.key)
