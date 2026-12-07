from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from sentinel_api.config import settings
from sentinel_api.database import Base, engine, get_db
from sentinel_api.models import MonitoredFile, MonitoredURL, Project
from sentinel_api.schemas import MonitoredFilesUpdate, ProjectCreate, ProjectRead
from sentinel_api.scanner import scan_project
from sentinel_api.diagnostics.engine import diagnose_project
from sentinel_api.url_monitoring import (
    MonitoringInputError, discover_urls, list_monitorable_files,
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Content-Type"],
)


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
    db.query(MonitoredURL).filter(MonitoredURL.project_id == project_id).delete(synchronize_session=False)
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
    except FileNotFoundError:
        raise HTTPException(status_code=400, detail="Le dossier du projet est introuvable.")
    except PermissionError:
        raise HTTPException(status_code=403, detail="Accès refusé au dossier du projet.")
    except MonitoringInputError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    db.query(MonitoredURL).filter(MonitoredURL.project_id == project_id).delete(synchronize_session=False)
    db.query(MonitoredFile).filter(MonitoredFile.project_id == project_id).delete(synchronize_session=False)
    db.add_all([
        MonitoredFile(project_id=project_id, relative_path=relative_path)
        for relative_path in selected_paths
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
    return {
        "urls": [
            {
                "id": item.id,
                "file_path": item.file_path,
                "url": item.url,
                "line_number": item.line_number,
                "discovered_at": item.discovered_at,
            }
            for item in records
        ],
        "url_count": len(records),
        "network_checks_performed": False,
    }


@app.post("/api/projects/{project_id}/url-monitoring/refresh")
def refresh_discovered_urls(project_id: str, db: Session = Depends(get_db)):
    """Re-read only the previously selected files and rebuild URL references."""
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    selected_paths = [
        item.relative_path
        for item in db.query(MonitoredFile)
        .filter(MonitoredFile.project_id == project_id)
        .order_by(MonitoredFile.relative_path)
        .all()
    ]
    try:
        occurrences, skipped = discover_urls(project.path, selected_paths)
    except FileNotFoundError:
        raise HTTPException(status_code=400, detail="Le dossier du projet est introuvable.")
    except PermissionError:
        raise HTTPException(status_code=403, detail="Accès refusé au dossier du projet.")
    except MonitoringInputError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    db.query(MonitoredURL).filter(MonitoredURL.project_id == project_id).delete(synchronize_session=False)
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
        "urls": occurrences,
        "skipped_files": skipped,
        "network_checks_performed": False,
        "project_files_modified": False,
    }
