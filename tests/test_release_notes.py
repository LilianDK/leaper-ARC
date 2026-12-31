"""Release Notes, die mit der App kommen."""
from pathlib import Path

import storage
from models import ReleaseIn

APP = Path(storage.__file__).parent.parent
ADMIN = {"x-test-role": "admin"}


def _deliver(version: str, text: str = "Neu") -> None:
    folder = storage.migrations.RELEASE_NOTES
    folder.mkdir(exist_ok=True)
    (folder / f"{version}.txt").write_text(f"2026-01-02\n\n{text}\n", encoding="utf-8")


def _releases(client) -> list[tuple]:
    return [(r["title"], r["released_on"], r["text"]) for r in client.get("/api/releases", headers=ADMIN).json()]


def test_delivered_once_and_then_left_to_the_admin(client):
    _deliver("9.0.0")
    storage.init()
    storage.init()
    assert _releases(client) == [("9.0.0", "2026-01-02", "Neu")]
    entry = client.get("/api/releases", headers=ADMIN).json()[0]
    body = {"title": "9.0.0", "released_on": "2026-01-02", "text": "Geändert", "revision": entry["revision"]}
    assert client.put(f"/api/releases/{entry['id']}", json=body, headers=ADMIN).status_code == 200
    storage.init()
    assert _releases(client) == [("9.0.0", "2026-01-02", "Geändert")]
    assert client.delete(f"/api/releases/{entry['id']}?revision={entry['revision'] + 1}", headers=ADMIN).status_code == 204
    storage.init()
    assert _releases(client) == []


def test_own_entries_stay(client):
    own = {"title": "9.0.0", "released_on": "2025-12-01", "text": "Eigener Text"}
    assert client.post("/api/releases", json=own, headers=ADMIN).status_code == 201
    _deliver("9.0.0")
    _deliver("9.1.0")
    storage.init()
    assert _releases(client) == [("9.1.0", "2026-01-02", "Neu"), ("9.0.0", "2025-12-01", "Eigener Text")]


def test_current_version_has_valid_release_note():
    version = (APP / "VERSION").read_text(encoding="utf-8").strip()
    files = {f.stem: f.read_text(encoding="utf-8") for f in (APP / "release_notes").glob("*.txt")}
    assert version in files
    for title, content in files.items():
        released_on, text = content.split("\n", 1)
        ReleaseIn(title=title, released_on=released_on, text=text)  # sonst ließe sich der Eintrag nicht bearbeiten


def test_every_delivered_note_has_an_english_version():
    folder = APP / "release_notes"
    assert {f.name for f in folder.glob("*.txt")} == {f.name for f in (folder / "en").glob("*.txt")}


def test_english_version_only_while_the_text_is_unchanged(client):
    _deliver("9.0.0")
    english = storage.migrations.RELEASE_NOTES / "en"
    english.mkdir()
    (english / "9.0.0.txt").write_text("New\n", encoding="utf-8")
    storage.init()
    entry = client.get("/api/releases", headers=ADMIN).json()[0]
    assert entry["text_en"] == "New"
    body = {"title": "9.0.0", "released_on": "2026-01-02", "text": "Geändert", "revision": entry["revision"]}
    assert client.put(f"/api/releases/{entry['id']}", json=body, headers=ADMIN).status_code == 200
    assert client.get("/api/releases", headers=ADMIN).json()[0]["text_en"] is None
