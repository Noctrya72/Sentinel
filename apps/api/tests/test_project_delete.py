from fastapi.testclient import TestClient

from sentinel_api.main import app


def test_delete_project_removes_only_registration(tmp_path):
    project_dir = tmp_path / "project"
    project_dir.mkdir()
    marker = project_dir / "keep.txt"
    marker.write_text("keep", encoding="utf-8")

    with TestClient(app) as client:
        created = client.post(
            "/api/projects",
            json={"name": "Projet test suppression", "path": str(project_dir)},
        )
        assert created.status_code == 201
        project_id = created.json()["id"]

        deleted = client.delete(f"/api/projects/{project_id}")
        assert deleted.status_code == 204

        missing = client.get(f"/api/projects/{project_id}")
        assert missing.status_code == 404

    assert marker.read_text(encoding="utf-8") == "keep"
