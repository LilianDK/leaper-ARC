"""Release Notes. Lesen dürfen alle angemeldeten Nutzer, pflegen nur Admins."""
from fastapi import APIRouter, Depends

import storage
from models import ReleaseIn, ReleaseUpdate
from portal import User, admin_user, current_user
from tracing import traced

router = APIRouter()


@router.get("/releases")
def get_releases(_user: User = Depends(current_user)):
    return storage.releases.load()


@router.post("/releases", status_code=201)
def post_release(body: ReleaseIn, user: User = Depends(admin_user)):
    with traced("create-release", user, content=body.model_dump(mode="json")):
        return storage.releases.create(body.title, body.released_on.isoformat(), body.text)


@router.put("/releases/{release_id}")
def put_release(release_id: int, body: ReleaseUpdate, user: User = Depends(admin_user)):
    with traced("update-release", user, content=body.model_dump(mode="json"), release_id=release_id):
        return storage.releases.update(release_id, body.revision, body.title, body.released_on.isoformat(), body.text)


@router.delete("/releases/{release_id}", status_code=204)
def delete_release(release_id: int, revision: int, user: User = Depends(admin_user)):
    with traced("delete-release", user, release_id=release_id):
        storage.releases.delete(release_id, revision)
