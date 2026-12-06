# Project status — 2026-12-06

## Current state

The synthetic-only local investigation workflow now includes metadata editing, guarded removal of unreferenced records, reversible investigation archive/restore, record change history, recoverable imports, bounded HTTP serving, import-review notes, audit history, a terminal access code, and offline encrypted synthetic backup/restore. Browser end-to-end coverage runs on this WSL host. This remains a development environment and is **not approved for real confidential research**. The long-term requirements are preserved in `MASTER_SPEC.md`.

The prior review/access/backup milestone is committed at `ec60cf4` on `main`. This follow-up is described in `INVESTIGATION_WORKFLOW.md`, `DATA_MODEL.md`, `SECURITY.md`, and decision 0006. No private research directory, existing `.env` contents, or real investigation data was read. Development and tests used only `/tmp/bme-synthetic-*` directories.

## Architecture and operation

One Python standard-library process serves the TypeScript interface and SQLite-backed API on `127.0.0.1`. The server generates a new access code per launch, prints it in the WSL terminal, and requires it for all API reads and writes. Writes also require an allowed Origin. The browser holds the code only in tab memory. Schema version 4 adds archive status and append-only before/after history for edits and removals. Original files stay immutable. Reviews preserve all bytes. Offline `backend.backup` uses a SQLite snapshot, SHA-256 manifest, and GnuPG symmetric encryption; restore verifies the archive and refuses an existing destination. It accepts schema-3 and schema-4 archives, and startup migrates a restored schema-3 database.

The server defaults to four concurrent requests and a 15-second idle read timeout. Frontend workspace fetches are sequential so a normal refresh does not exceed the server cap. There is no external provider implementation, map service, telemetry, local AI model, or paid API in the running application.

## Actual verification

- `python3 -m unittest discover -s tests -v`: **24 passed**. Tests cover migration and isolation, metadata editing, archive/restore, guarded removal and history, recovery, review and audit, access control, request limits, encrypted backup/restore, and restore of an older schema-3 archive. Loopback and GnuPG agent tests required a local sandbox escalation.
- `/usr/bin/tsc -p frontend/tsconfig.json --noEmit`: passed.
- `npm run test:browser`: **1 passed** with Playwright headless Chromium. It exercised access-code denial and entry, investigation/source/asset/evidence/hypothesis/link creation, checksum verification, interrupted-import review, audit history, reload, metadata editing, unlinking, guarded removal, archive/restore, and absence of external page requests.
- `python3 scripts/measure_normal_operations.py`: the schema-4 synthetic loopback baseline measured startup including TypeScript compilation at 2,461.6 ms, idle backend RSS at 23,196 KiB, a 1 MiB import at 826.34 ms, and evidence-list median/p95 over 20 reads at 1.61/1.78 ms. See `PERFORMANCE.md` for conditions. Edit/archive/delete latency was not measured.
- Encrypted backup/restore round trip succeeded with a recorded original and incomplete staged import. Wrong passphrase, altered original, unsafe archive path, and failed restore startup were rejected. The GnuPG implementation was tested with an isolated temporary home and synthetic passphrase.

## Environment and dependencies

The prior audit found two exposed WSL CPUs (Intel i5-4460S), 5.8 GiB WSL RAM, 2 GiB swap, and ample repository disk space at that time. Python 3.12, Node 22, `/usr/bin/tsc`, and GnuPG 2.4.4 are available. The runtime still has no Python package dependencies. Browser tests optionally use pinned `@playwright/test` 1.65.2 and a project-local ignored headless Chromium shell; `package-lock.json` records the Node dependency. No advanced GIS, OCR, or AI packages were added. No global or Windows configuration was changed.

## Known limits and next milestone

The live SQLite database and originals are unencrypted. Archiving retains all data, and record history retains deleted metadata; there is no permanent investigation purge. The app has no physical chain-of-custody workflow. Encrypted backup staging briefly creates plaintext in restricted temporary directories; OS swap, filesystem snapshots, same-user process access, key management, and cross-machine restore are not resolved. The access code does not defend against a compromised same-user process. Audit/history triggers prevent ordinary changes but are not tamper-evident against SQLite replacement. Unsealed or mismatched imports still need manual file repair or quarantine; recording a review does not clear them. There is no absolute HTTP request deadline or safe document parser. Browser process memory, sustained loads, and cross-machine restore remain unmeasured or unverified.

The next milestone is the real-data gate design: encryption at rest, controlled unresolved-file repair, enforceable outbound isolation, stronger local process controls, and operational backup restoration on a second machine. Do not ingest confidential research before those controls are implemented and verified and the owner explicitly authorizes it.

## Resume commands (WSL Bash)

```bash
cd /home/tickle/bme/projects/maps-edge
python3 -m unittest discover -s tests -v
/usr/bin/tsc -p frontend/tsconfig.json --noEmit
npm run test:browser
python3 scripts/measure_normal_operations.py
BME_SYNTHETIC_DIR=/tmp/bme-synthetic-work ./run-dev.sh
```

Create `/tmp/bme-synthetic-work` with mode 0700 if absent. Stop the application with Ctrl+C. Browser setup and backup/restore commands are in `DEVELOPMENT.md` and `BACKUP_AND_RESTORE.md`.
