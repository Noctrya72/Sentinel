from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from sentinel_api.config import settings
from sentinel_api.database import Base, engine, get_db
from sentinel_api.models import Project
from sentinel_api.schemas import ProjectCreate, ProjectRead
from sentinel_api.scanner import scan_project
from sentinel_api.diagnostics.engine import diagnose_project


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE"],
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
