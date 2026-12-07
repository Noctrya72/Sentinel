from pathlib import Path

from fastapi.testclient import TestClient

from sentinel_api.main import app


def _create_project(client: TestClient, project_dir: Path) -> str:
    response = client.post(
        "/api/projects",
        json={"name": "URL monitoring test", "path": str(project_dir)},
    )
    assert response.status_code == 201
    return response.json()["id"]


def test_file_inventory_and_selected_url_discovery_are_persisted(tmp_path: Path):
    project_dir = tmp_path / "project"
    (project_dir / "src").mkdir(parents=True)
    (project_dir / "node_modules" / "vendor").mkdir(parents=True)
    source = project_dir / "src" / "main.ts"
    source.write_text(
        'const home = "https://example.com/home";\n'
        'const api = "https://api.example.org/v1";\n',
        encoding="utf-8",
    )
    (project_dir / "src" / "unused.ts").write_text(
        'const ignored = "https://not-selected.example";', encoding="utf-8"
    )
    (project_dir / "node_modules" / "vendor" / "index.js").write_text(
        'const vendor = "https://vendor.example";', encoding="utf-8"
    )

    with TestClient(app) as client:
        project_id = _create_project(client, project_dir)

        inventory = client.get(f"/api/projects/{project_id}/url-monitoring/files")
        assert inventory.status_code == 200
        file_paths = {item["path"] for item in inventory.json()["files"]}
        assert "src/main.ts" in file_paths
        assert "src/unused.ts" in file_paths
        assert not any("node_modules" in path for path in file_paths)

        saved = client.put(
            f"/api/projects/{project_id}/url-monitoring/files",
            json={"files": ["src/main.ts"]},
        )
        assert saved.status_code == 200
        payload = saved.json()
        assert payload["selected_files"] == 1
        assert payload["url_count"] == 2
        assert payload["network_checks_performed"] is False
        assert payload["project_files_modified"] is False
        assert {(item["url"], item["line_number"]) for item in payload["urls"]} == {
            ("https://example.com/home", 1),
            ("https://api.example.org/v1", 2),
        }

        persisted_files = client.get(f"/api/projects/{project_id}/url-monitoring/files").json()
        selected = [item["path"] for item in persisted_files["files"] if item["selected"]]
        assert selected == ["src/main.ts"]

        persisted_urls = client.get(f"/api/projects/{project_id}/url-monitoring/urls")
        assert persisted_urls.status_code == 200
        assert persisted_urls.json()["url_count"] == 2
        assert client.delete(f"/api/projects/{project_id}").status_code == 204


def test_refresh_updates_url_inventory_and_rejects_paths_outside_project(tmp_path: Path):
    project_dir = tmp_path / "project"
    project_dir.mkdir()
    source = project_dir / "index.html"
    source.write_text('<a href="https://old.example/page">old</a>', encoding="utf-8")

    with TestClient(app) as client:
        project_id = _create_project(client, project_dir)
        saved = client.put(
            f"/api/projects/{project_id}/url-monitoring/files",
            json={"files": ["index.html"]},
        )
        assert saved.status_code == 200
        assert saved.json()["urls"][0]["url"] == "https://old.example/page"

        source.write_text('<a href="https://new.example/page">new</a>', encoding="utf-8")
        refreshed = client.post(f"/api/projects/{project_id}/url-monitoring/refresh")
        assert refreshed.status_code == 200
        assert [item["url"] for item in refreshed.json()["urls"]] == [
            "https://new.example/page"
        ]

        rejected = client.put(
            f"/api/projects/{project_id}/url-monitoring/files",
            json={"files": ["../outside.html"]},
        )
        assert rejected.status_code == 400

        still_saved = client.get(f"/api/projects/{project_id}/url-monitoring/urls")
        assert [item["url"] for item in still_saved.json()["urls"]] == [
            "https://new.example/page"
        ]
        assert client.delete(f"/api/projects/{project_id}").status_code == 204


def test_url_monitoring_data_is_removed_when_project_registration_is_deleted(tmp_path: Path):
    project_dir = tmp_path / "project"
    project_dir.mkdir()
    (project_dir / "index.js").write_text(
        'const url = "https://example.com";', encoding="utf-8"
    )

    with TestClient(app) as client:
        project_id = _create_project(client, project_dir)
        saved = client.put(
            f"/api/projects/{project_id}/url-monitoring/files",
            json={"files": ["index.js"]},
        )
        assert saved.status_code == 200

        deleted = client.delete(f"/api/projects/{project_id}")
        assert deleted.status_code == 204
        assert client.get(f"/api/projects/{project_id}/url-monitoring/urls").status_code == 404
