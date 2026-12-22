import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "app"))

from fastapi import HTTPException, Request  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import main  # noqa: E402
import portal  # noqa: E402
import storage  # noqa: E402


@pytest.fixture
def client(tmp_path, monkeypatch):
    """App mit leerem Datenordner. Rolle und Name stehen in den Headern x-test-role und x-test-name statt im Portal."""
    monkeypatch.setattr(storage.base, "DB_FILE", tmp_path / "leaper.db")
    monkeypatch.setattr(storage.migrations, "RELEASE_NOTES", tmp_path / "release_notes")  # Tests beginnen ohne Einträge

    async def fake_user(request: Request):
        role = request.headers.get("x-test-role")
        if not role:
            raise HTTPException(401, "Bitte zuerst im Portal anmelden.")
        return portal.User(request.headers.get("x-test-name", "chefin" if role == "admin" else "test"), role)

    main.app.dependency_overrides[portal.current_user] = fake_user
    with TestClient(main.app) as c:
        yield c
    main.app.dependency_overrides.clear()
