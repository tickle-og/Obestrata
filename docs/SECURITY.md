# Security and privacy status

## Implemented in this development slice

- Explicit synthetic-only local configuration; absent or invalid privacy flags fail startup.
- Data directory outside Git at `/tmp/bme-synthetic-*`, absolute, existing, non-symlinked, mode 0700; database and originals mode 0600.
- Per-investigation asset folders, backend ownership checks, composite foreign keys.
- Generated storage filenames; original filenames only stored as metadata; path traversal and symlink checks.
- 20 MiB upload and 64 KiB JSON limits; bounded streaming and SHA-256 integrity verification.
- Atomic schema-version migrations, an import journal, checksummed restart recovery, and a single-instance data-directory lock. Incomplete or mismatched bytes are preserved and reported.
- Loopback bind; Host and Origin checks; a fresh terminal access code required for every API read and write; no CORS grants; restrictive CSP and local assets. The code is not embedded in served HTML or stored by the browser across reloads.
- At most four simultaneous HTTP request threads by default, an idle socket read timeout, and an overload response. Limits are validated at startup.
- No telemetry, external provider, map tile, model, or package request in the application. Provider request route denies all requests.
- Server access logs suppress paths, payloads, headers, and content; client displays API errors without sending them elsewhere.
- Append-only investigation audit events and import-review notes in external SQLite storage. Reviews never delete or move original bytes.
- Append-only before/after metadata history for edits and guarded deletions. Investigation removal from the active picker is a reversible archive and retains all rows and files; archived workspaces reject content mutations until restored. Original assets are immutable in the UI.
- Offline GnuPG-encrypted synthetic backup and verified restore with manifest hashes, a new destination requirement, and an incomplete-restore marker. The tool rejects a running app through the directory lock.
- Synthetic geographic boundaries are restricted to bounded WGS84 Polygon/MultiPolygon input within coarse CONUS or Alaska guard boxes. Geographic packages live in an ignored project virtual environment; PROJ network access is disabled. The map is generated from local JSON and SVG only, with no third-party tiles, styles, fonts, or imagery requests. Viewport cell work is capped at 400 candidate squares.

## Limits and real-data gate

SQLite, geographic boundaries, and originals are **unencrypted**. The new encrypted archive tool is limited to synthetic data and does not establish a real-data backup policy. Archiving does not erase data, and deleted metadata is retained in record history. The geographic guard boxes are coarse validation limits, not authoritative state or ownership boundaries. The map has no terrain, land-access, or safety data. There is no permanent investigation purge, full export workflow, multi-user authentication, local process isolation, OS firewall or network namespace enforcement, malware scanning, robust file-type inspection, constrained document parser, or physical chain-of-custody system. A local process with the same account can read the data directory or potentially observe terminal/browser memory; filesystem permissions and the access code do not protect against that process. The HTTP server has no absolute request deadline or long-running job system; a client that continually sends data below the idle timeout can still hold one of the bounded slots. Symlink checks and path creation are not fully race-free against a malicious same-user process. The recovery journal cannot prove the completeness of an unsealed upload; such bytes remain for manual review. Legacy files without a journal row are reported as untracked and not deleted. Audit tables are append-only to the application but not tamper-evident against a person who can replace the database. Backup and restore have not been verified on a second machine.

Do not introduce real research until encryption at rest, encrypted and restored backups, operational access controls, file handling hardening, and independent outbound isolation are designed, implemented, and verified. Evaluate established encryption software rather than making custom cryptography. A future external operation must require scoped human authorization for destination, purpose, data category, operation, duration, investigation, risk, and cost. Agents must never self-authorize. Map tiles and searches can disclose research even without uploading a document.

The prior VS Code diagnostics reportedly showed telemetry disabled while a Codex application-server argument suggested an analytics default. This is an unresolved privacy review item; no effective setting is inferred and no global setting was changed. Codex itself remains an external AI service.
