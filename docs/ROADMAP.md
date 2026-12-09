# Roadmap

- [x] Phase 1 foundation: repository scaffold, local API, SQLite, adaptive UI, project registration.
- [ ] Phase 2 monitoring engine: HTTP checks, browser checks, schedules, findings.
  - [x] First read-only project structure scanner (file inventory, extensions, technology markers).
  - [x] Select text files and persist URL references with source file and line number.
  - [x] Scheduled URL reachability checks twice daily with project-specific times (disabled by default).
  - [x] Persist URL check runs and per-URL result snapshots.
  - [x] Detect changes to selected files and refresh URL references automatically.
  - [ ] Improve URL health classification and retry policy for temporary failures.
  - [ ] Persist structural scan history and add richer manifest/dependency analysis.
- [ ] Phase 3 AI diagnosis: provider interface, Ollama adapter, evidence-based proposals.
- [ ] Phase 4 safe repair: isolated worktree, patch review, tests, rollback.
- [ ] Phase 5 complete dashboard: findings, activity feed, approval/revoke workflows.
- [ ] Phase 6 ALPÉLYS profile: stations, webcams, maps, weather, Supabase, Cloudflare.
- [ ] Phase 7 packaging and community release.

- [x] Sentinel Mobile V1 foundation: Capacitor app, one-time QR pairing with desktop approval, per-device credentials, revocation, read-only project dashboard and history.
- [ ] Sentinel Mobile V2: push notifications, repair proposal review, accept/reject/revoke workflows, and HTTPS certificate-pinned remote access.
