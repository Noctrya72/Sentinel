# Architecture

## Phase 1 boundaries

The initial release provides a local dashboard and a small API. It does not execute shell commands, browse external websites, call an LLM, modify project files, or deploy code.

## Target architecture

- **UI:** React client communicating with the local FastAPI service.
- **API:** owns project registration, settings, monitoring runs, findings, repair proposals, and audit history.
- **Core:** typed domain services independent from UI and provider implementations.
- **Adapters:** monitoring providers, model providers, Git providers, notifications.
- **Workers:** isolated background jobs with explicit timeouts and resource limits.
- **Storage:** SQLite for local state; project files remain in their original location.

## Planned execution boundary

All future code changes must be created in a dedicated Git branch or worktree. A repair proposal must contain a patch, test results, provenance, and a rollback reference. Production deployment is a separate permission and must be disabled by default.
