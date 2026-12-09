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

## URL monitoring network boundary

The URL monitor contacts only URLs extracted from files explicitly selected by the user. Selected-file metadata is polled every 30 seconds; the file contents are reread only when size or modification time changes. HTTP checks disable environment proxies, limit concurrency and request duration, request a single byte range, do not consume response bodies, follow redirects manually, and re-check each redirect target. They block localhost, private/link-local/reserved addresses, local hostnames, embedded credentials, and non-standard ports. DNS resolution is checked before each request, but the client performs its own connection resolution; DNS rebinding is therefore a residual risk. Use Sentinel only in a trusted network environment and do not treat this check as a security scanner.

Never execute arbitrary commands copied from a website or model response without policy validation.


## Mobile pairing (V1)

- A pairing invitation is generated only by the local desktop UI, expires after 180 seconds, and can be claimed once. Only the desktop UI can approve or reject the pending device.
- Pairing codes, claim secrets, and device tokens are high-entropy random values. SQLite stores only hashes of pairing codes, claim secrets, and device tokens. A newly issued device token is held in process memory until the phone retrieves it once; a server restart in that delivery window requires pairing again.
- Each phone has an independent token and can be revoked from Desktop. The mobile app is read-only in V1.
- Non-loopback API traffic is denied except for the one-time claim/status endpoints and token-authenticated mobile read endpoints. The existing project, diagnostics, and write APIs remain local-only.
- V1 uses HTTP over a trusted private LAN so a phone can reach a desktop instance without a public relay. HTTP does not protect request/response contents from a hostile device on the same Wi-Fi. Never pair on public or guest networks, never configure router port forwarding, and do not enable remote Internet access. Add HTTPS with certificate pinning before supporting untrusted networks.
- Android stores device credentials in the secure-storage plugin backed by Android Keystore; iOS uses Keychain. Browser preview uses only session-scoped storage and is not a production credential store.
