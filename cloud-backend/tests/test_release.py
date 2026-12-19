import json
from test_cloud_e2e import _make_test_app
from app.maintenance import release_snapshot, digest, unpack


def test_snapshot(tmp_path):
    root = tmp_path / "data"
    c = _make_test_app(root).state.container
    c.db.close()
    work = root / "workspace"
    (work / "example.txt").write_text("hello")
    release_snapshot(root, work, "r1")
    folder = tmp_path / "backups/r1"
    files = json.loads((folder / "verified.json").read_text())
    assert "workspace/example.txt" in files
    for rel, value in files.items():
        assert digest(folder / rel) == value
    restored = tmp_path / "restored"
    restored.mkdir()
    unpack(next(folder.glob("*.zip")), restored)
    (work / "example.txt").write_text("changed")
    release_snapshot(root, work, "r1")
    assert (folder / "workspace/example.txt").read_text() == "hello"
