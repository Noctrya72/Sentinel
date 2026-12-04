# Security model

Sentinel may eventually read project source code and propose code changes. Treat the agent, plugins, model output, webpages, repository files, and tool output as untrusted.

Required before enabling autonomous repairs:
- Per-project filesystem allowlists; never grant whole-disk access by default.
- Isolated workspaces/containers, non-root execution, resource and time limits.
- No secrets or environment files mounted into agent workspaces by default.
- Explicit capabilities for network access, package installation, Git push, and deployment.
- Human-readable diffs and append-only audit events.
- Tests and health checks before applying a patch.
- Atomic rollback and recovery testing.
- Prompt-injection defenses for instructions found in webpages, issues, docs, or repository content.

Never execute arbitrary commands copied from a website or model response without policy validation.
