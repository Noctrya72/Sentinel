from pathlib import Path

from fastapi.testclient import TestClient

from sentinel_api.main import app


def test_mobile_pairing_requires_desktop_approval_and_can_be_revoked(tmp_path: Path):
    project_dir = tmp_path / "project"
    project_dir.mkdir()
    (project_dir / "index.js").write_text('const url = "https://example.com";', encoding="utf-8")

    desktop = TestClient(app, client=("127.0.0.1", 41000))
    phone = TestClient(app, client=("192.168.1.40", 42000))
    with desktop, phone:
        created = desktop.post(
            "/api/projects",
            json={"name": "Mobile test", "path": str(project_dir)},
        )
        assert created.status_code == 201

        invitation = desktop.post("/api/mobile/pairings")
        assert invitation.status_code == 200
        invitation_data = invitation.json()
        assert invitation_data["expires_in_seconds"] == 180

        # A non-local client cannot create pairing invitations or access desktop APIs.
        assert phone.post("/api/mobile/pairings").status_code == 403
        assert phone.get("/api/projects").status_code == 403

        claim = phone.post(
            "/api/mobile/pairing-claims",
            json={
                "session_id": invitation_data["session_id"],
                "code": invitation_data["code"],
                "device_name": "Pixel test",
                "platform": "android",
            },
        )
        assert claim.status_code == 200
        claim_data = claim.json()

        query_secret = phone.get(
            f"/api/mobile/pairing-claims/{claim_data['claim_id']}/status",
            params={"secret": claim_data["claim_secret"]},
        )
        assert query_secret.status_code == 422  # secrets must not appear in URLs or access logs

        pending = phone.get(
            f"/api/mobile/pairing-claims/{claim_data['claim_id']}/status",
            headers={"X-Sentinel-Claim-Secret": claim_data["claim_secret"]},
        )
        assert pending.status_code == 200
        assert pending.json()["status"] == "pending"

        session = desktop.get(f"/api/mobile/pairings/{invitation_data['session_id']}")
        assert session.json()["status"] == "claimed"
        assert session.json()["pending_device"]["name"] == "Pixel test"

        approved = desktop.post(f"/api/mobile/pairings/{invitation_data['session_id']}/approve")
        assert approved.status_code == 200

        delivered = phone.get(
            f"/api/mobile/pairing-claims/{claim_data['claim_id']}/status",
            headers={"X-Sentinel-Claim-Secret": claim_data["claim_secret"]},
        )
        assert delivered.status_code == 200
        delivery = delivered.json()
        assert delivery["status"] == "approved"
        token = delivery["token"]
        headers = {"X-Sentinel-Device-Token": token}

        dashboard = phone.get("/api/mobile/dashboard", headers=headers)
        assert dashboard.status_code == 200
        assert dashboard.json()["read_only"] is True
        assert dashboard.json()["projects"][0]["name"] == "Mobile test"

        devices = desktop.get("/api/mobile/devices")
        assert devices.status_code == 200
        device_id = devices.json()["devices"][0]["id"]
        revoked = desktop.post(f"/api/mobile/devices/{device_id}/revoke")
        assert revoked.status_code == 200
        assert phone.get("/api/mobile/dashboard", headers=headers).status_code == 401


def test_mobile_pairing_code_is_single_use(tmp_path: Path):
    project_dir = tmp_path / "project"
    project_dir.mkdir()
    desktop = TestClient(app, client=("127.0.0.1", 43000))
    phone = TestClient(app, client=("192.168.1.41", 44000))
    with desktop, phone:
        invitation = desktop.post("/api/mobile/pairings").json()
        payload = {
            "session_id": invitation["session_id"],
            "code": invitation["code"],
            "device_name": "Téléphone",
            "platform": "android",
        }
        assert phone.post("/api/mobile/pairing-claims", json=payload).status_code == 200
        reused = phone.post("/api/mobile/pairing-claims", json=payload)
        assert reused.status_code == 404
