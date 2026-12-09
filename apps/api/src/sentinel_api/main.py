import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
import hmac
import ipaddress
import secrets
import uuid

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from sentinel_api.config import settings
from sentinel_api.database import Base, engine, get_db, SessionLocal
from sentinel_api.models import (
    MonitoredFile, MonitoredFileFingerprint, MonitoredURL, Project,
    ProjectURLMonitoringSettings, URLCheckResult, URLCheckRun,
    SentinelInstance, MobilePairingSession, MobilePairingClaim, MobileDevice,
)
from sentinel_api.schemas import (
    MonitoredFilesUpdate, ProjectCreate, ProjectRead, URLMonitoringSettingsUpdate,
)
from sentinel_api.scanner import scan_project
from sentinel_api.diagnostics.engine import diagnose_project
from sentinel_api.url_monitoring import (
    MonitoringInputError, discover_urls, get_file_fingerprint, list_monitorable_files,
)
from sentinel_api.mobile_pairing import (
    PAIRING_TTL_SECONDS, get_lan_addresses, new_secret, token_hash, utc_now,
)
from sentinel_api.url_check_service import (
    get_project_url_settings, refresh_project_url_inventory, run_project_url_check,
    scheduler_loop, serialize_utc_datetime,
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    scheduler_task = asyncio.create_task(scheduler_loop())
    try:
        yield
    finally:
        scheduler_task.cancel()
        try:
            await scheduler_task
        except asyncio.CancelledError:
            pass


app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(dict.fromkeys(settings.allowed_origins + [
        "https://localhost", "http://localhost", "capacitor://localhost", "ionic://localhost"
    ])),
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-Sentinel-Device-Token", "X-Sentinel-Claim-Secret"],
)

# Raw device tokens are held in memory only until the phone retrieves them once.
# If Sentinel restarts during this tiny delivery window, the pairing can simply be repeated.
PAIRING_DELIVERY_TOKENS: dict[str, str] = {}


def _is_loopback_request(request: Request) -> bool:
    host = request.client.host if request.client else ""
    if host in {"testclient", "localhost"}:  # FastAPI TestClient and local dev host
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


@app.middleware("http")
async def restrict_lan_access(request: Request, call_next):
    """Never expose the existing desktop API to arbitrary LAN clients."""
    if _is_loopback_request(request):
        return await call_next(request)

    path = request.url.path
    if request.method == "OPTIONS" and path.startswith("/api/mobile/"):
        return await call_next(request)

    # These two routes are protected by one-time pairing/claim secrets.
    if request.method == "POST" and path == "/api/mobile/pairing-claims":
        return await call_next(request)
    if request.method == "GET" and path.startswith("/api/mobile/pairing-claims/") and path.endswith("/status"):
        return await call_next(request)

    mobile_paths = (
        path == "/api/mobile/me"
        or path == "/api/mobile/me/disconnect"
        or path == "/api/mobile/dashboard"
        or path == "/api/mobile/projects"
        or (path.startswith("/api/mobile/projects/") and path.count("/") == 4)
    )
    if not mobile_paths:
        return JSONResponse(status_code=403, content={"detail": "Accès réseau local réservé à Sentinel Mobile associé."})

    supplied = request.headers.get("X-Sentinel-Device-Token", "")
    if not supplied:
        auth = request.headers.get("Authorization", "")
        if auth.lower().startswith("bearer "):
            supplied = auth[7:].strip()
    if not supplied:
        return JSONResponse(status_code=401, content={"detail": "Appareil mobile non authentifié."})

    db = SessionLocal()
    try:
        device = db.query(MobileDevice).filter(
            MobileDevice.token_hash == token_hash(supplied),
            MobileDevice.status == "active",
            MobileDevice.revoked_at.is_(None),
        ).first()
        if device is None:
            return JSONResponse(status_code=401, content={"detail": "Appareil révoqué ou identifiants invalides."})
        device.last_seen_at = utc_now()
        db.commit()
        request.state.mobile_device_id = device.id
    finally:
        db.close()
    return await call_next(request)


@app.get("/api/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "ok", "version": "0.1.0"}


@app.get("/api/projects", response_model=list[ProjectRead])
def list_projects(db: Session = Depends(get_db)):
    return db.query(Project).order_by(Project.created_at.desc()).all()


@app.post("/api/projects", response_model=ProjectRead, status_code=201)
def create_project(payload: ProjectCreate, db: Session = Depends(get_db)):
    project = Project(
        name=payload.name.strip(),
        path=payload.path.strip(),
        repository_url=str(payload.repository_url) if payload.repository_url else None,
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


@app.delete("/api/projects/{project_id}", status_code=204)
def delete_project(project_id: str, db: Session = Depends(get_db)):
    """Supprime uniquement l'enregistrement local, jamais le dossier du projet."""
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    run_ids = [
        item.id for item in db.query(URLCheckRun.id).filter(URLCheckRun.project_id == project_id).all()
    ]
    if run_ids:
        db.query(URLCheckResult).filter(URLCheckResult.run_id.in_(run_ids)).delete(synchronize_session=False)
    db.query(URLCheckRun).filter(URLCheckRun.project_id == project_id).delete(synchronize_session=False)
    db.query(ProjectURLMonitoringSettings).filter(
        ProjectURLMonitoringSettings.project_id == project_id
    ).delete(synchronize_session=False)
    db.query(MonitoredURL).filter(MonitoredURL.project_id == project_id).delete(synchronize_session=False)
    db.query(MonitoredFileFingerprint).filter(
        MonitoredFileFingerprint.project_id == project_id
    ).delete(synchronize_session=False)
    db.query(MonitoredFile).filter(MonitoredFile.project_id == project_id).delete(synchronize_session=False)
    db.delete(project)
    db.commit()
    return None


@app.get("/api/projects/{project_id}", response_model=ProjectRead)
def get_project(project_id: str, db: Session = Depends(get_db)):
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


@app.post("/api/projects/{project_id}/scan")
def scan_registered_project(project_id: str, db: Session = Depends(get_db)):
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    try:
        return scan_project(project.path)
    except FileNotFoundError:
        raise HTTPException(status_code=400, detail="Le dossier du projet est introuvable.")
    except PermissionError:
        raise HTTPException(status_code=403, detail="Accès refusé au dossier du projet.")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except OSError:
        raise HTTPException(status_code=500, detail="Impossible de lire la structure du projet.")


@app.post("/api/projects/{project_id}/diagnostics")
def diagnose_registered_project(project_id: str, db: Session = Depends(get_db)):
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    try:
        return diagnose_project(project.path)
    except FileNotFoundError:
        raise HTTPException(status_code=400, detail="Le dossier du projet est introuvable.")
    except PermissionError:
        raise HTTPException(status_code=403, detail="Accès refusé au dossier du projet.")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except OSError:
        raise HTTPException(status_code=500, detail="Impossible de lire les fichiers du projet.")


@app.get("/api/projects/{project_id}/url-monitoring/files")
def list_url_monitoring_files(project_id: str, db: Session = Depends(get_db)):
    """List candidate source files and indicate which ones are selected."""
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    selected = {
        item.relative_path
        for item in db.query(MonitoredFile).filter(MonitoredFile.project_id == project_id).all()
    }
    try:
        return list_monitorable_files(project.path, selected)
    except FileNotFoundError:
        raise HTTPException(status_code=400, detail="Le dossier du projet est introuvable.")
    except PermissionError:
        raise HTTPException(status_code=403, detail="Accès refusé au dossier du projet.")
    except MonitoringInputError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.put("/api/projects/{project_id}/url-monitoring/files")
def update_url_monitoring_files(
    project_id: str,
    payload: MonitoredFilesUpdate,
    db: Session = Depends(get_db),
):
    """Replace the selected-file allowlist and refresh its URL inventory."""
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    selected_paths = sorted(set(payload.files))
    if len(selected_paths) != len(payload.files):
        raise HTTPException(status_code=400, detail="La sélection contient des fichiers en double.")
    try:
        occurrences, skipped = discover_urls(project.path, selected_paths)
        # Read metadata before replacing the persisted selection. This keeps the
        # previous selection intact if a file disappears between discovery and indexing.
        fingerprints = [
            get_file_fingerprint(project.path, relative_path)
            for relative_path in selected_paths
        ]
    except FileNotFoundError:
        raise HTTPException(status_code=400, detail="Le dossier du projet est introuvable.")
    except PermissionError:
        raise HTTPException(status_code=403, detail="Accès refusé au dossier du projet.")
    except MonitoringInputError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except OSError:
        raise HTTPException(status_code=400, detail="Un fichier sélectionné a changé ou n'est plus accessible.")

    db.query(MonitoredURL).filter(MonitoredURL.project_id == project_id).delete(synchronize_session=False)
    db.query(MonitoredFileFingerprint).filter(
        MonitoredFileFingerprint.project_id == project_id
    ).delete(synchronize_session=False)
    db.query(MonitoredFile).filter(MonitoredFile.project_id == project_id).delete(synchronize_session=False)
    db.add_all([
        MonitoredFile(project_id=project_id, relative_path=relative_path)
        for relative_path in selected_paths
    ])
    db.add_all([
        MonitoredFileFingerprint(
            project_id=project_id,
            relative_path=item["relative_path"],
            modified_ns=item["modified_ns"],
            size_bytes=item["size_bytes"],
        )
        for item in fingerprints
    ])
    db.add_all([
        MonitoredURL(
            project_id=project_id,
            file_path=item["file_path"],
            url=item["url"],
            line_number=item["line_number"],
        )
        for item in occurrences
    ])
    db.commit()
    return {
        "selected_files": len(selected_paths),
        "url_count": len(occurrences),
        "urls": [
            {**item, "read_only": True}
            for item in occurrences
        ],
        "skipped_files": skipped,
        "network_checks_performed": False,
        "project_files_modified": False,
    }


@app.get("/api/projects/{project_id}/url-monitoring/urls")
def list_discovered_urls(project_id: str, db: Session = Depends(get_db)):
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    records = (
        db.query(MonitoredURL)
        .filter(MonitoredURL.project_id == project_id)
        .order_by(MonitoredURL.file_path, MonitoredURL.line_number, MonitoredURL.url)
        .all()
    )
    latest_by_reference = {}
    recent_results = (
        db.query(URLCheckResult)
        .join(URLCheckRun, URLCheckResult.run_id == URLCheckRun.id)
        .filter(URLCheckRun.project_id == project_id)
        .order_by(URLCheckResult.checked_at.desc())
        .limit(25_000)
        .all()
    )
    for result in recent_results:
        key = (result.file_path, result.url, result.line_number)
        latest_by_reference.setdefault(key, result)
    return {
        "urls": [
            {
                "id": item.id,
                "file_path": item.file_path,
                "url": item.url,
                "line_number": item.line_number,
                "discovered_at": serialize_utc_datetime(item.discovered_at),
                "latest_status": getattr(latest_by_reference.get((item.file_path, item.url, item.line_number)), "status", None),
                "latest_http_status_code": getattr(latest_by_reference.get((item.file_path, item.url, item.line_number)), "http_status_code", None),
                "last_checked_at": serialize_utc_datetime(
                    getattr(latest_by_reference.get((item.file_path, item.url, item.line_number)), "checked_at", None)
                ),
                "latest_error": getattr(latest_by_reference.get((item.file_path, item.url, item.line_number)), "error_message", None),
            }
            for item in records
        ],
        "url_count": len(records),
        "network_checks_performed": False,
    }


@app.post("/api/projects/{project_id}/url-monitoring/refresh")
def refresh_discovered_urls(project_id: str, db: Session = Depends(get_db)):
    """Force-refresh the inventory from the files selected for this project."""
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    try:
        summary = refresh_project_url_inventory(db, project, force=True)
        db.commit()
    except FileNotFoundError:
        raise HTTPException(status_code=400, detail="Le dossier du projet est introuvable.")
    except PermissionError:
        raise HTTPException(status_code=403, detail="Accès refusé au dossier du projet.")
    except MonitoringInputError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc))

    records = (
        db.query(MonitoredURL)
        .filter(MonitoredURL.project_id == project_id)
        .order_by(MonitoredURL.file_path, MonitoredURL.line_number, MonitoredURL.url)
        .all()
    )
    return {
        "selected_files": db.query(MonitoredFile).filter(MonitoredFile.project_id == project_id).count(),
        "url_count": len(records),
        "urls": [
            {
                "id": item.id,
                "file_path": item.file_path,
                "url": item.url,
                "line_number": item.line_number,
                "discovered_at": serialize_utc_datetime(item.discovered_at),
            }
            for item in records
        ],
        "skipped_files": summary["skipped_files"],
        "changed_files": summary["changed_files"],
        "removed_files": summary["removed_files"],
        "network_checks_performed": False,
        "project_files_modified": False,
    }


@app.get("/api/projects/{project_id}/url-monitoring/settings")
def get_url_monitoring_settings(project_id: str, db: Session = Depends(get_db)):
    if db.get(Project, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return get_project_url_settings(db, project_id)


@app.put("/api/projects/{project_id}/url-monitoring/settings")
def update_url_monitoring_settings(
    project_id: str,
    payload: URLMonitoringSettingsUpdate,
    db: Session = Depends(get_db),
):
    if db.get(Project, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")
    settings_record = db.get(ProjectURLMonitoringSettings, project_id)
    if settings_record is None:
        settings_record = ProjectURLMonitoringSettings(project_id=project_id)
        db.add(settings_record)
    settings_record.enabled = payload.enabled
    settings_record.check_time_1 = payload.check_time_1
    settings_record.check_time_2 = payload.check_time_2
    settings_record.timezone = payload.timezone
    db.commit()
    db.refresh(settings_record)
    return get_project_url_settings(db, project_id)


@app.post("/api/projects/{project_id}/url-monitoring/check")
async def check_project_urls(project_id: str, db: Session = Depends(get_db)):
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    run = await run_project_url_check(db, project, triggered_by="manual")
    return run or {"status": "already_running", "results": []}


@app.get("/api/projects/{project_id}/url-monitoring/history")
def get_url_monitoring_history(project_id: str, limit: int = 20, db: Session = Depends(get_db)):
    if db.get(Project, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")
    limit = min(max(limit, 1), 100)
    runs = (
        db.query(URLCheckRun)
        .filter(URLCheckRun.project_id == project_id)
        .order_by(URLCheckRun.started_at.desc())
        .limit(limit)
        .all()
    )
    return {"runs": [
        {
            "id": run.id,
            "triggered_by": run.triggered_by,
            "status": run.status,
            "checked_count": run.checked_count,
            "error_count": run.error_count,
            "error_message": run.error_message,
            "started_at": serialize_utc_datetime(run.started_at),
            "completed_at": serialize_utc_datetime(run.completed_at),
        }
        for run in runs
    ]}


@app.get("/api/projects/{project_id}/url-monitoring/history/{run_id}")
def get_url_monitoring_run(project_id: str, run_id: str, db: Session = Depends(get_db)):
    run = db.query(URLCheckRun).filter(
        URLCheckRun.id == run_id,
        URLCheckRun.project_id == project_id,
    ).first()
    if run is None:
        raise HTTPException(status_code=404, detail="Check run not found")
    results = (
        db.query(URLCheckResult)
        .filter(URLCheckResult.run_id == run_id)
        .order_by(URLCheckResult.file_path, URLCheckResult.line_number)
        .all()
    )
    return {
        "run": {
            "id": run.id,
            "triggered_by": run.triggered_by,
            "status": run.status,
            "checked_count": run.checked_count,
            "error_count": run.error_count,
            "error_message": run.error_message,
            "started_at": serialize_utc_datetime(run.started_at),
            "completed_at": serialize_utc_datetime(run.completed_at),
        },
        "results": [
            {
                "id": item.id,
                "file_path": item.file_path,
                "url": item.url,
                "line_number": item.line_number,
                "status": item.status,
                "http_status_code": item.http_status_code,
                "final_url": item.final_url,
                "error_message": item.error_message,
                "duration_ms": item.duration_ms,
                "checked_at": serialize_utc_datetime(item.checked_at),
            }
            for item in results
        ],
    }


# ---------------------------------------------------------------------------
# Mobile pairing and read-only companion API
# ---------------------------------------------------------------------------

def _get_or_create_instance(db: Session) -> SentinelInstance:
    instance = db.get(SentinelInstance, "primary")
    if instance is None:
        instance = SentinelInstance(id="primary", instance_id=str(uuid.uuid4()))
        db.add(instance)
        db.commit()
        db.refresh(instance)
    return instance


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _device_read(device: MobileDevice) -> dict:
    return {
        "id": device.id, "name": device.name, "platform": device.platform,
        "status": device.status,
        "created_at": _as_utc(device.created_at).isoformat() if device.created_at else None,
        "approved_at": _as_utc(device.approved_at).isoformat() if device.approved_at else None,
        "last_seen_at": _as_utc(device.last_seen_at).isoformat() if device.last_seen_at else None,
        "revoked_at": _as_utc(device.revoked_at).isoformat() if device.revoked_at else None,
    }


def _get_mobile_device(request: Request, db: Session) -> MobileDevice:
    device_id = getattr(request.state, "mobile_device_id", None)
    device = db.get(MobileDevice, device_id) if device_id else None
    if device is None or device.status != "active" or device.revoked_at is not None:
        raise HTTPException(status_code=401, detail="Appareil mobile non authentifié.")
    return device


@app.post("/api/mobile/pairings")
def create_mobile_pairing(request: Request, db: Session = Depends(get_db)):
    """Create a one-time QR invitation. Desktop-only (loopback middleware)."""
    instance = _get_or_create_instance(db)
    code = new_secret()
    expires = utc_now() + timedelta(seconds=PAIRING_TTL_SECONDS)
    session = MobilePairingSession(
        instance_id=instance.instance_id, code_hash=token_hash(code),
        status="waiting", expires_at=expires,
    )
    db.add(session)
    db.commit()
    port = request.url.port or 8000
    addresses = get_lan_addresses(port)
    return {
        "session_id": session.id, "code": code, "instance_id": instance.instance_id,
        "expires_at": expires.isoformat(), "expires_in_seconds": PAIRING_TTL_SECONDS,
        "lan_addresses": addresses,
        "local_only": True,
    }


@app.get("/api/mobile/pairings/{session_id}")
def get_mobile_pairing(session_id: str, db: Session = Depends(get_db)):
    session = db.get(MobilePairingSession, session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session d'association introuvable.")
    expires = _as_utc(session.expires_at)
    if session.status in {"waiting", "claimed"} and expires and expires <= utc_now():
        session.status = "expired"
        db.commit()
    claim = db.query(MobilePairingClaim).filter(MobilePairingClaim.session_id == session_id).first()
    pending_device = db.get(MobileDevice, claim.device_id) if claim else None
    return {
        "session_id": session.id, "status": session.status,
        "expires_at": expires.isoformat() if expires else None,
        "pending_device": _device_read(pending_device) if pending_device else None,
    }


@app.post("/api/mobile/pairings/{session_id}/approve")
def approve_mobile_pairing(session_id: str, db: Session = Depends(get_db)):
    session = db.get(MobilePairingSession, session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session d'association introuvable.")
    if session.status != "claimed" or (_as_utc(session.expires_at) or utc_now()) <= utc_now():
        raise HTTPException(status_code=409, detail="Cette demande n'est plus en attente.")
    claim = db.query(MobilePairingClaim).filter(MobilePairingClaim.session_id == session_id).first()
    if claim is None or claim.rejected_at is not None:
        raise HTTPException(status_code=404, detail="Demande d'association introuvable.")
    device = db.get(MobileDevice, claim.device_id)
    if device is None:
        raise HTTPException(status_code=404, detail="Appareil introuvable.")
    if device.status == "active":
        return {"status": "approved", "device": _device_read(device)}
    raw_token = new_secret()
    device.token_hash = token_hash(raw_token)
    device.status = "active"
    device.approved_at = utc_now()
    claim.approved_at = utc_now()
    session.status = "approved"
    PAIRING_DELIVERY_TOKENS[claim.id] = raw_token
    db.commit()
    return {"status": "approved", "device": _device_read(device)}


@app.post("/api/mobile/pairings/{session_id}/reject")
def reject_mobile_pairing(session_id: str, db: Session = Depends(get_db)):
    session = db.get(MobilePairingSession, session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session d'association introuvable.")
    claim = db.query(MobilePairingClaim).filter(MobilePairingClaim.session_id == session_id).first()
    if claim:
        claim.rejected_at = utc_now()
        device = db.get(MobileDevice, claim.device_id)
        if device:
            device.status = "rejected"
            device.revoked_at = utc_now()
        PAIRING_DELIVERY_TOKENS.pop(claim.id, None)
    session.status = "rejected"
    db.commit()
    return {"status": "rejected"}


@app.get("/api/mobile/devices")
def list_mobile_devices(db: Session = Depends(get_db)):
    devices = db.query(MobileDevice).order_by(MobileDevice.created_at.desc()).all()
    return {"devices": [_device_read(item) for item in devices]}


@app.post("/api/mobile/devices/{device_id}/revoke")
def revoke_mobile_device(device_id: str, db: Session = Depends(get_db)):
    device = db.get(MobileDevice, device_id)
    if device is None:
        raise HTTPException(status_code=404, detail="Appareil introuvable.")
    device.status = "revoked"
    device.revoked_at = utc_now()
    device.token_hash = None
    db.commit()
    return {"status": "revoked", "device": _device_read(device)}


@app.post("/api/mobile/pairing-claims")
def claim_mobile_pairing(payload: dict, db: Session = Depends(get_db)):
    """Phone claims a QR session; desktop approval is still required."""
    session_id = str(payload.get("session_id", ""))
    code = str(payload.get("code", ""))
    device_name = str(payload.get("device_name", "Mon téléphone"))[:80].strip() or "Mon téléphone"
    platform = str(payload.get("platform", "android")).lower()
    if platform not in {"android", "ios", "web"}:
        raise HTTPException(status_code=400, detail="Plateforme non prise en charge.")
    session = db.get(MobilePairingSession, session_id)
    if session is None or session.status != "waiting":
        raise HTTPException(status_code=404, detail="QR code inconnu ou déjà utilisé.")
    if (_as_utc(session.expires_at) or utc_now()) <= utc_now():
        session.status = "expired"
        db.commit()
        raise HTTPException(status_code=410, detail="QR code expiré. Génère-en un nouveau depuis Sentinel Desktop.")
    if not code or not hmac.compare_digest(session.code_hash, token_hash(code)):
        raise HTTPException(status_code=401, detail="Code d'association invalide.")
    device_id = str(uuid.uuid4())
    device = MobileDevice(id=device_id, name=device_name, platform=platform, status="pending")
    claim_secret = new_secret()
    claim = MobilePairingClaim(
        session_id=session.id, device_id=device_id, claim_secret_hash=token_hash(claim_secret),
    )
    session.status = "claimed"
    session.claimed_at = utc_now()
    db.add(device)
    db.add(claim)
    db.commit()
    return {"claim_id": claim.id, "claim_secret": claim_secret, "poll_interval_seconds": 2, "expires_in_seconds": PAIRING_TTL_SECONDS}


@app.get("/api/mobile/pairing-claims/{claim_id}/status")
def get_mobile_claim_status(
    claim_id: str,
    secret: str = Header(alias="X-Sentinel-Claim-Secret"),
    db: Session = Depends(get_db),
):
    claim = db.get(MobilePairingClaim, claim_id)
    if claim is None or not hmac.compare_digest(claim.claim_secret_hash, token_hash(secret)):
        raise HTTPException(status_code=404, detail="Demande d'association introuvable.")
    if claim.rejected_at is not None:
        return {"status": "rejected"}
    if claim.approved_at is not None:
        raw_token = PAIRING_DELIVERY_TOKENS.pop(claim.id, None)
        if raw_token is None:
            if claim.delivered_at is not None:
                return {"status": "delivered"}
            return {"status": "expired", "message": "Le serveur a redémarré pendant l'association. Recommence le scan."}
        claim.delivered_at = utc_now()
        db.commit()
        device = db.get(MobileDevice, claim.device_id)
        instance = _get_or_create_instance(db)
        return {"status": "approved", "token": raw_token, "device": _device_read(device), "instance_id": instance.instance_id}
    session = db.get(MobilePairingSession, claim.session_id)
    if session is None or (_as_utc(session.expires_at) or utc_now()) <= utc_now():
        return {"status": "expired"}
    return {"status": "pending"}


@app.get("/api/mobile/me")
def mobile_me(request: Request, db: Session = Depends(get_db)):
    device = _get_mobile_device(request, db)
    instance = _get_or_create_instance(db)
    return {"device": _device_read(device), "instance_id": instance.instance_id}


@app.post("/api/mobile/me/disconnect")
def mobile_disconnect(request: Request, db: Session = Depends(get_db)):
    device = _get_mobile_device(request, db)
    device.status = "revoked"
    device.revoked_at = utc_now()
    device.token_hash = None
    db.commit()
    return {"status": "disconnected"}


def _mobile_project_payload(db: Session, project: Project) -> dict:
    settings_row = get_project_url_settings(db, project.id)
    latest_run = db.query(URLCheckRun).filter(
        URLCheckRun.project_id == project.id
    ).order_by(URLCheckRun.started_at.desc()).first()
    result_rows = []
    status_counts: dict[str, int] = {}
    if latest_run:
        result_rows = db.query(URLCheckResult).filter(
            URLCheckResult.run_id == latest_run.id
        ).order_by(URLCheckResult.checked_at.desc()).all()
        for item in result_rows:
            status_counts[item.status] = status_counts.get(item.status, 0) + 1
    monitored_count = db.query(MonitoredURL).filter(MonitoredURL.project_id == project.id).count()
    return {
        "id": project.id, "name": project.name,
        "monitoring": {
            "enabled": settings_row["enabled"], "check_time_1": settings_row["check_time_1"],
            "check_time_2": settings_row["check_time_2"], "timezone": settings_row["timezone"],
            "url_count": monitored_count,
        },
        "latest_run": ({
            "id": latest_run.id, "status": latest_run.status,
            "triggered_by": latest_run.triggered_by, "checked_count": latest_run.checked_count,
            "error_count": latest_run.error_count,
            "started_at": serialize_utc_datetime(latest_run.started_at),
            "completed_at": serialize_utc_datetime(latest_run.completed_at),
            "status_counts": status_counts,
        } if latest_run else None),
        "latest_results": [
            {"file_path": item.file_path, "line_number": item.line_number,
             "url": item.url, "status": item.status, "http_status_code": item.http_status_code,
             "error_message": item.error_message, "duration_ms": item.duration_ms,
             "checked_at": serialize_utc_datetime(item.checked_at)}
            for item in result_rows[:8]
        ],
    }


@app.get("/api/mobile/dashboard")
def mobile_dashboard(request: Request, db: Session = Depends(get_db)):
    device = _get_mobile_device(request, db)
    instance = _get_or_create_instance(db)
    projects = db.query(Project).order_by(Project.created_at.desc()).all()
    payloads = [_mobile_project_payload(db, project) for project in projects]
    return {"instance_id": instance.instance_id, "device": _device_read(device), "projects": payloads, "read_only": True}


@app.get("/api/mobile/projects/{project_id}")
def mobile_project_detail(project_id: str, request: Request, db: Session = Depends(get_db)):
    _get_mobile_device(request, db)
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Projet introuvable.")
    payload = _mobile_project_payload(db, project)
    runs = db.query(URLCheckRun).filter(URLCheckRun.project_id == project_id).order_by(URLCheckRun.started_at.desc()).limit(20).all()
    payload["history"] = [
        {"id": run.id, "status": run.status, "triggered_by": run.triggered_by,
         "checked_count": run.checked_count, "error_count": run.error_count,
         "error_message": run.error_message,
         "started_at": serialize_utc_datetime(run.started_at),
         "completed_at": serialize_utc_datetime(run.completed_at)}
        for run in runs
    ]
    return payload
