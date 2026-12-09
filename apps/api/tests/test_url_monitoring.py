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


def test_monitoring_settings_manual_check_and_history_are_persisted(tmp_path: Path, monkeypatch):
    from datetime import datetime, timezone
    import sentinel_api.url_check_service as service

    project_dir = tmp_path / "project"
    project_dir.mkdir()
    source = project_dir / "index.js"
    source.write_text(
        'const url = "https://example.com";\nconst broken = "https://missing.example";',
        encoding="utf-8",
    )

    async def fake_check_urls(urls):
        return [
            {
                "url": item["url"],
                "file_path": item["file_path"],
                "line_number": item["line_number"],
                "monitored_url_id": item["id"],
                "status": "ok" if item["url"] == "https://example.com" else "http_error",
                "http_status_code": 200 if item["url"] == "https://example.com" else 404,
                "final_url": item["url"],
                "error_message": None if item["url"] == "https://example.com" else "Le serveur a répondu HTTP 404.",
                "duration_ms": 12,
                "checked_at": datetime.now(timezone.utc),
            }
            for item in urls
        ]

    monkeypatch.setattr(service, "check_urls", fake_check_urls)

    with TestClient(app) as client:
        project_id = _create_project(client, project_dir)
        default_settings = client.get(
            f"/api/projects/{project_id}/url-monitoring/settings"
        )
        assert default_settings.status_code == 200
        assert default_settings.json()["enabled"] is False
        assert default_settings.json()["check_time_1"] == "08:00"
        assert default_settings.json()["check_time_2"] == "20:00"

        saved_settings = client.put(
            f"/api/projects/{project_id}/url-monitoring/settings",
            json={
                "enabled": True,
                "check_time_1": "09:15",
                "check_time_2": "21:45",
                "timezone": "Europe/Paris",
            },
        )
        assert saved_settings.status_code == 200
        assert saved_settings.json()["enabled"] is True
        assert saved_settings.json()["check_time_1"] == "09:15"

        invalid_settings = client.put(
            f"/api/projects/{project_id}/url-monitoring/settings",
            json={"enabled": True, "check_time_1": "09:15", "check_time_2": "09:15"},
        )
        assert invalid_settings.status_code == 422

        selected = client.put(
            f"/api/projects/{project_id}/url-monitoring/files",
            json={"files": ["index.js"]},
        )
        assert selected.status_code == 200

        checked = client.post(f"/api/projects/{project_id}/url-monitoring/check")
        assert checked.status_code == 200
        run = checked.json()
        assert run["status"] == "completed"
        assert run["started_at"].endswith("+00:00")
        assert run["checked_count"] == 2
        assert run["error_count"] == 1
        assert {item["status"] for item in run["results"]} == {"ok", "http_error"}

        history = client.get(f"/api/projects/{project_id}/url-monitoring/history")
        assert history.status_code == 200
        assert len(history.json()["runs"]) == 1
        run_detail = client.get(
            f"/api/projects/{project_id}/url-monitoring/history/{run['id']}"
        )
        assert run_detail.status_code == 200
        assert run_detail.json()["run"]["started_at"].endswith("+00:00")
        assert run_detail.json()["results"][0]["checked_at"].endswith("+00:00")
        assert len(run_detail.json()["results"]) == 2

        urls = client.get(f"/api/projects/{project_id}/url-monitoring/urls").json()["urls"]
        assert {item["latest_status"] for item in urls} == {"ok", "http_error"}

        # A manual check refreshes the selected file before testing, so edits
        # are reflected even if the 30-second metadata poll has not run yet.
        source.write_text('const replacement = "https://replacement.example/new";', encoding="utf-8")
        second_check = client.post(f"/api/projects/{project_id}/url-monitoring/check")
        assert second_check.status_code == 200
        assert second_check.json()["checked_count"] == 1
        assert second_check.json()["results"][0]["url"] == "https://replacement.example/new"
        current_urls = client.get(f"/api/projects/{project_id}/url-monitoring/urls").json()["urls"]
        assert [item["url"] for item in current_urls] == ["https://replacement.example/new"]
        assert len(client.get(f"/api/projects/{project_id}/url-monitoring/history").json()["runs"]) == 2

        assert client.delete(f"/api/projects/{project_id}").status_code == 204


def test_scheduler_records_two_daily_slots_only_once(tmp_path: Path, monkeypatch):
    import asyncio
    from datetime import datetime, timezone
    import sentinel_api.url_check_service as service

    project_dir = tmp_path / "project"
    project_dir.mkdir()
    (project_dir / "index.html").write_text(
        '<a href="https://example.com">site</a>', encoding="utf-8"
    )

    async def fake_check_urls(urls):
        return [
            {
                "url": item["url"],
                "file_path": item["file_path"],
                "line_number": item["line_number"],
                "monitored_url_id": item["id"],
                "status": "ok",
                "http_status_code": 200,
                "final_url": item["url"],
                "error_message": None,
                "duration_ms": 4,
                "checked_at": datetime.now(timezone.utc),
            }
            for item in urls
        ]

    monkeypatch.setattr(service, "check_urls", fake_check_urls)

    with TestClient(app) as client:
        project_id = _create_project(client, project_dir)
        client.put(
            f"/api/projects/{project_id}/url-monitoring/files",
            json={"files": ["index.html"]},
        )
        settings_response = client.put(
            f"/api/projects/{project_id}/url-monitoring/settings",
            json={
                "enabled": True,
                "check_time_1": "00:00",
                "check_time_2": "00:01",
                "timezone": "Europe/Paris",
            },
        )
        assert settings_response.status_code == 200

        asyncio.run(service.run_due_project_checks())
        asyncio.run(service.run_due_project_checks())

        history = client.get(f"/api/projects/{project_id}/url-monitoring/history")
        assert history.status_code == 200
        runs = history.json()["runs"]
        scheduled = [run for run in runs if run["triggered_by"] == "schedule"]
        assert len(scheduled) == 2
        assert all(run["status"] == "completed" for run in scheduled)

        assert client.delete(f"/api/projects/{project_id}").status_code == 204
        assert client.get(f"/api/projects/{project_id}/url-monitoring/history").status_code == 404


def test_background_inventory_refresh_tracks_file_edits_and_removals(tmp_path: Path):
    import asyncio
    from sentinel_api.url_check_service import refresh_all_project_inventories

    project_dir = tmp_path / "project"
    project_dir.mkdir()
    source = project_dir / "index.html"
    source.write_text('<a href="https://before.example">before</a>', encoding="utf-8")

    with TestClient(app) as client:
        project_id = _create_project(client, project_dir)
        selected = client.put(
            f"/api/projects/{project_id}/url-monitoring/files",
            json={"files": ["index.html"]},
        )
        assert selected.status_code == 200
        assert [item["url"] for item in selected.json()["urls"]] == [
            "https://before.example"
        ]

        source.write_text('<a href="https://after.example">after and longer</a>', encoding="utf-8")
        asyncio.run(refresh_all_project_inventories())
        updated_urls = client.get(
            f"/api/projects/{project_id}/url-monitoring/urls"
        ).json()["urls"]
        assert [item["url"] for item in updated_urls] == ["https://after.example"]

        source.unlink()
        asyncio.run(refresh_all_project_inventories())
        final_urls = client.get(
            f"/api/projects/{project_id}/url-monitoring/urls"
        ).json()["urls"]
        assert final_urls == []
        files = client.get(
            f"/api/projects/{project_id}/url-monitoring/files"
        ).json()["files"]
        assert files == []
        assert client.delete(f"/api/projects/{project_id}").status_code == 204
