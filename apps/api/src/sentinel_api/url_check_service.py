"""Persistence and scheduling services for project URL checks."""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from sentinel_api.database import SessionLocal
from sentinel_api.models import (
    MonitoredFile,
    MonitoredFileFingerprint,
    MonitoredURL,
    Project,
    ProjectURLMonitoringSettings,
    URLCheckResult,
    URLCheckRun,
)
from sentinel_api.url_checker import MAX_URLS_PER_RUN, check_urls
from sentinel_api.url_monitoring import MonitoringInputError, discover_urls, get_file_fingerprint

logger = logging.getLogger(__name__)


def serialize_utc_datetime(value: datetime | None) -> str | None:
    """Serialize SQLite datetimes as explicit UTC ISO-8601 values."""
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


def _run_payload(run: URLCheckRun) -> dict:
    return {
        "id": run.id,
        "project_id": run.project_id,
        "triggered_by": run.triggered_by,
        "status": run.status,
        "checked_count": run.checked_count,
        "error_count": run.error_count,
        "error_message": run.error_message,
        "started_at": serialize_utc_datetime(run.started_at),
        "completed_at": serialize_utc_datetime(run.completed_at),
    }



def refresh_project_url_inventory(db: Session, project: Project, *, force: bool = False) -> dict:
    """Refresh only selected files whose size or modification time changed."""
    selected_files = (
        db.query(MonitoredFile)
        .filter(MonitoredFile.project_id == project.id)
        .order_by(MonitoredFile.relative_path)
        .all()
    )
    changed_paths: list[str] = []
    removed_paths: list[str] = []
    skipped: list[dict] = []

    for selected in selected_files:
        try:
            fingerprint = get_file_fingerprint(project.path, selected.relative_path)
        except (MonitoringInputError, OSError) as exc:
            removed_paths.append(selected.relative_path)
            skipped.append({"path": selected.relative_path, "reason": str(exc)})
            continue

        previous = db.query(MonitoredFileFingerprint).filter(
            MonitoredFileFingerprint.project_id == project.id,
            MonitoredFileFingerprint.relative_path == selected.relative_path,
        ).first()
        changed = (
            force or previous is None
            or previous.modified_ns != fingerprint["modified_ns"]
            or previous.size_bytes != fingerprint["size_bytes"]
        )
        if changed:
            changed_paths.append(selected.relative_path)
            if previous is None:
                previous = MonitoredFileFingerprint(
                    project_id=project.id,
                    relative_path=selected.relative_path,
                    modified_ns=fingerprint["modified_ns"],
                    size_bytes=fingerprint["size_bytes"],
                )
                db.add(previous)
            else:
                previous.modified_ns = fingerprint["modified_ns"]
                previous.size_bytes = fingerprint["size_bytes"]
                previous.indexed_at = datetime.now(timezone.utc)

    if removed_paths:
        db.query(MonitoredFile).filter(
            MonitoredFile.project_id == project.id,
            MonitoredFile.relative_path.in_(removed_paths),
        ).delete(synchronize_session=False)
        db.query(MonitoredFileFingerprint).filter(
            MonitoredFileFingerprint.project_id == project.id,
            MonitoredFileFingerprint.relative_path.in_(removed_paths),
        ).delete(synchronize_session=False)
        db.query(MonitoredURL).filter(
            MonitoredURL.project_id == project.id,
            MonitoredURL.file_path.in_(removed_paths),
        ).delete(synchronize_session=False)

    discovered_count = 0
    for relative_path in changed_paths:
        try:
            occurrences, file_skipped = discover_urls(project.path, [relative_path])
        except MonitoringInputError as exc:
            skipped.append({"path": relative_path, "reason": str(exc)})
            continue
        skipped.extend(file_skipped)
        new_by_key = {
            (item["file_path"], item["url"], item["line_number"]): item
            for item in occurrences
        }
        existing = db.query(MonitoredURL).filter(
            MonitoredURL.project_id == project.id,
            MonitoredURL.file_path == relative_path,
        ).all()
        existing_by_key = {
            (item.file_path, item.url, item.line_number): item
            for item in existing
        }
        for key, record in existing_by_key.items():
            if key not in new_by_key:
                db.delete(record)
        for key, item in new_by_key.items():
            if key not in existing_by_key:
                db.add(MonitoredURL(
                    project_id=project.id,
                    file_path=item["file_path"],
                    url=item["url"],
                    line_number=item["line_number"],
                ))
        discovered_count += len(new_by_key)

    db.flush()
    return {
        "changed_files": len(changed_paths),
        "removed_files": len(removed_paths),
        "url_occurrences_refreshed": discovered_count,
        "skipped_files": skipped,
    }


async def refresh_all_project_inventories() -> None:
    """Poll file metadata for all projects with selected files and reindex changes."""
    db = SessionLocal()
    try:
        project_ids = [
            row[0] for row in db.query(MonitoredFile.project_id).distinct().all()
        ]
        changed = False
        for project_id in project_ids:
            project = db.get(Project, project_id)
            if project is None:
                continue
            summary = refresh_project_url_inventory(db, project, force=False)
            if summary["changed_files"] or summary["removed_files"]:
                changed = True
        if changed:
            db.commit()
    except Exception:
        db.rollback()
        logger.exception("Automatic URL inventory refresh failed")
    finally:
        db.close()


async def run_project_url_check(
    db: Session,
    project: Project,
    *,
    triggered_by: str = "manual",
    schedule_key: str | None = None,
) -> dict | None:
    """Run and persist a complete check batch. Returns None for an already-run slot."""
    if schedule_key and db.query(URLCheckRun).filter(
        URLCheckRun.project_id == project.id,
        URLCheckRun.schedule_key == schedule_key,
    ).first():
        return None

    # Refresh the URL inventory just before every HTTP run so newly added,
    # edited, or removed links are reflected even if the polling loop just ran.
    refresh_project_url_inventory(db, project, force=False)
    db.commit()

    monitored_urls = (
        db.query(MonitoredURL)
        .filter(MonitoredURL.project_id == project.id)
        .order_by(MonitoredURL.file_path, MonitoredURL.line_number, MonitoredURL.url)
        .all()
    )
    run = URLCheckRun(
        project_id=project.id,
        triggered_by=triggered_by,
        schedule_key=schedule_key,
        status="running",
    )
    db.add(run)
    try:
        # Commit the unique schedule slot before network I/O to avoid duplicate runs
        # if multiple local API workers happen to wake up at the same time.
        db.commit()
    except IntegrityError:
        db.rollback()
        return None
    db.refresh(run)

    if not monitored_urls:
        run.status = "empty"
        run.completed_at = datetime.now(timezone.utc)
        db.commit()
        return {**_run_payload(run), "results": []}

    if len(monitored_urls) > MAX_URLS_PER_RUN:
        run.status = "failed"
        run.error_message = f"Trop d'URL pour une seule vérification (maximum : {MAX_URLS_PER_RUN})."
        run.completed_at = datetime.now(timezone.utc)
        db.commit()
        return {**_run_payload(run), "results": []}

    inputs = [
        {
            "id": item.id,
            "url": item.url,
            "file_path": item.file_path,
            "line_number": item.line_number,
        }
        for item in monitored_urls
    ]
    try:
        checked = await check_urls(inputs)
        persisted = [
            URLCheckResult(
                run_id=run.id,
                monitored_url_id=item.get("monitored_url_id"),
                file_path=item["file_path"],
                url=item["url"],
                line_number=item["line_number"],
                status=item["status"],
                http_status_code=item.get("http_status_code"),
                final_url=item.get("final_url"),
                error_message=item.get("error_message"),
                duration_ms=item.get("duration_ms", 0),
                checked_at=item["checked_at"],
            )
            for item in checked
        ]
        db.add_all(persisted)
        run.checked_count = len(checked)
        run.error_count = sum(item["status"] != "ok" for item in checked)
        run.status = "completed"
        run.completed_at = datetime.now(timezone.utc)
        db.commit()
        return {**_run_payload(run), "results": checked}
    except Exception as exc:
        db.rollback()
        failed = db.get(URLCheckRun, run.id)
        if failed is not None:
            failed.status = "failed"
            failed.error_message = str(exc)[:500]
            failed.completed_at = datetime.now(timezone.utc)
            db.commit()
            return {**_run_payload(failed), "results": []}
        raise


def get_project_url_settings(db: Session, project_id: str) -> dict:
    record = db.get(ProjectURLMonitoringSettings, project_id)
    if record is None:
        return {
            "project_id": project_id,
            "enabled": False,
            "check_time_1": "08:00",
            "check_time_2": "20:00",
            "timezone": "Europe/Paris",
            "saved": False,
        }
    return {
        "project_id": record.project_id,
        "enabled": record.enabled,
        "check_time_1": record.check_time_1,
        "check_time_2": record.check_time_2,
        "timezone": record.timezone,
        "updated_at": serialize_utc_datetime(record.updated_at),
        "saved": True,
    }


async def run_due_project_checks() -> None:
    """Run any enabled daily time slots that have become due."""
    db = SessionLocal()
    try:
        enabled_settings = db.query(ProjectURLMonitoringSettings).filter(
            ProjectURLMonitoringSettings.enabled.is_(True)
        ).all()
        for project_settings in enabled_settings:
            project = db.get(Project, project_settings.project_id)
            if project is None:
                continue
            try:
                now = datetime.now(ZoneInfo(project_settings.timezone))
            except Exception:
                logger.exception("Invalid project timezone for %s", project_settings.project_id)
                continue

            current_minutes = now.hour * 60 + now.minute
            for slot_name, time_value in (
                ("first", project_settings.check_time_1),
                ("second", project_settings.check_time_2),
            ):
                hour, minute = (int(part) for part in time_value.split(":"))
                if current_minutes < hour * 60 + minute:
                    continue
                schedule_key = f"{now.date().isoformat()}:{slot_name}:{time_value}:{project_settings.timezone}"
                try:
                    await run_project_url_check(
                        db, project, triggered_by="schedule", schedule_key=schedule_key
                    )
                except Exception:
                    logger.exception("Scheduled URL check failed for project %s", project.id)
    finally:
        db.close()


async def scheduler_loop() -> None:
    """Single lightweight local scheduler; persisted slots prevent duplicate runs."""
    while True:
        try:
            await refresh_all_project_inventories()
            await run_due_project_checks()
        except Exception:
            logger.exception("URL monitoring scheduler iteration failed")
        await asyncio.sleep(30)
