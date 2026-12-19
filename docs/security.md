# Security model

- **BYOK encryption**: user LLM credentials encrypted with AES-256-GCM
  (`app/core/encryption.py`), master key from `ENCRYPTION_MASTER_KEY` env or a
  generated `storage/.enc.key` (0600). Keys never returned after save
  (masked form only), never logged.
- **Multi-tenancy**: every model row carries `user_id`; every API handler
  resolves and ownership-checks rows (`_own` helpers). Per-user checkpoint DBs.
- **Sandbox**: LLM-generated python runs in `subprocess` with `python -I`,
  scrubbed env (no API keys / DB URLs passed), hard timeout, and **user
  approval** (HITL) before execution. Not a container — for production,
  wrap in Docker (documented in deployment.md).
- **SQL**: default read-only; non-SELECT requires approval.
- **Uploads**: extension allowlist, size cap, path sanitized, stored per-user.
  Content is treated as data, never as instructions or code.
- **Auth**: bcrypt passwords, JWT bearer (short-lived), CORS allowlist.
- **MCP**: per-user servers; tools filtered through a group allowlist
  (database / research / files) before any agent sees them.
