# Sentinel

**Local-first project monitoring and maintenance assistant.**

Sentinel is a source-available, locally operated assistant that monitors software projects, detects regressions and external changes, proposes repairs, runs checks, and keeps every change auditable and reversible.

> Phase 1 is the foundation: local API, SQLite persistence, project registration, adaptive web interface, health checks, and a first read-only project structure scanner. Monitoring schedules, AI diagnosis, and autonomous repairs are not enabled yet.

## Principles

- Local-first: project metadata and history stay on the user's machine by default.
- Provider-agnostic: AI models and integrations are adapters, not hard dependencies.
- Auditable: every proposed or applied change must have a traceable record.
- Reversible: code changes are isolated in Git branches/worktrees and can be reverted.
- Safe by default: no unrestricted filesystem access, secrets access, or production deploys.

## Stack

- Frontend: React, TypeScript, Vite
- Backend: Python, FastAPI, Pydantic, SQLAlchemy
- Database: SQLite
- Future monitoring: HTTPX and Playwright
- Future AI: Ollama adapter, with optional external providers
- Version control: Git CLI / GitHub integration

## Requirements

- Python 3.11+
- Node.js 20+
- npm

## Development

### Backend

```powershell
cd apps/api
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
uvicorn sentinel_api.main:app --reload
```

API: http://127.0.0.1:8000  
Docs: http://127.0.0.1:8000/docs

### Frontend

In a second terminal:

```powershell
cd apps/web
npm install
npm run dev
```

Open the URL printed by Vite (normally http://localhost:5173).

The frontend proxies `/api` requests to `http://127.0.0.1:8000`.

## Project layout

```text
sentinel/
├── apps/
│   ├── api/                 # FastAPI backend
│   └── web/                 # React dashboard
├── config/
│   └── examples/            # Example project profiles
├── docs/                    # Architecture and safety docs
├── plugins/                 # Future plugin contracts and integrations
├── scripts/                 # Developer scripts
├── .github/workflows/       # CI
├── LICENSE                  # CC BY-NC-SA 4.0
└── README.md
```

## Current API

- `GET /api/health` — API and database health
- `GET /api/projects` — list registered projects
- `POST /api/projects` — register a project
- `GET /api/projects/{project_id}` — project details
- `POST /api/projects/{project_id}/scan` — read-only structure scan (skips dependency/build folders; does not modify project files)
- `POST /api/projects/{project_id}/diagnostics` — bounded local static diagnostics (configuration syntax, dependency specifications, selected code markers and URL syntax; no network checks)
- `GET /api/projects/{project_id}/url-monitoring/files` — list compatible text files and their selection state (does not read file contents)
- `PUT /api/projects/{project_id}/url-monitoring/files` — save the selected-file allowlist and extract URL occurrences from those files
- `GET /api/projects/{project_id}/url-monitoring/urls` — list stored URL references with their source file and line
- `POST /api/projects/{project_id}/url-monitoring/refresh` — re-read only selected files and refresh the URL inventory

## Current scanner

The first scanner inventories file names, directory counts, extensions, and a few technology markers. It skips common generated/dependency directories (such as `.git`, `.venv`, and `node_modules`), does not follow symlinks, and does not read source-code contents. It is an initial structural inventory, not a vulnerability or quality audit. The diagnostic engine performs bounded local checks only; it does not fetch external URLs, query package registries, or modify project files.

The first URL-monitoring increment is also read-only: the user selects compatible text files, Sentinel extracts absolute HTTP(S) URL occurrences and stores each URL with its relative file path and line number in SQLite. Only selected files are read, with a 1 MB per-file limit. `node_modules`, build output and other excluded folders are not traversed. The inventory can be manually refreshed after project files change. URL reachability checks and scheduled runs are not implemented in this increment.

## Security status

Sentinel is currently an early development tool, not a production-ready autonomous agent. Do not connect it to important repositories or production credentials yet. Future execution features must use an isolated workspace, explicit permission scopes, resource limits, audit logs, and tested rollback procedures.

## License

Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International (CC BY-NC-SA 4.0). See [LICENSE](LICENSE) and the [full legal code](https://creativecommons.org/licenses/by-nc-sa/4.0/legalcode).
