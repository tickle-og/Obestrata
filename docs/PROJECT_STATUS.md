# Project status — 2026-12-06

## Current state

The synthetic-only local investigation workflow, recoverable imports, bounded HTTP server, import-review notes, investigation audit history, terminal access code, and offline encrypted synthetic backup/restore are implemented. Browser end-to-end coverage and a normal-operation benchmark now run on this WSL host. This remains a development environment and is **not approved for real confidential research**. The long-term requirements are preserved in `MASTER_SPEC.md`.

The repository started this milestone clean at `9b4c737` on `main`, tracking `origin/main`. The earlier foundation and recovery commits were already pushed. This milestone's files are described in `ARCHITECTURE.md`, `DATA_MODEL.md`, `SECURITY.md`, `BACKUP_AND_RESTORE.md`, `PERFORMANCE.md`, `TESTING.md`, and decisions 0004–0005. No private research directory, existing `.env` contents, or real investigation data was read. Development and tests used only `/tmp/bme-synthetic-*` directories.

## Architecture and operation

One Python standard-library process serves the TypeScript interface and SQLite-backed API on `127.0.0.1`. The server generates a new access code per launch, prints it in the WSL terminal, and requires it for all API reads and writes. Writes also require an allowed Origin. The browser holds the code only in tab memory. Schema version 3 adds append-only audit events and append-only import-review decisions and notes. Reviews preserve all bytes. Offline `backend.backup` uses a SQLite snapshot, SHA-256 manifest, and GnuPG symmetric encryption; restore verifies the archive and refuses an existing destination. It rejects an incomplete restored directory at application startup.

The server defaults to four concurrent requests and a 15-second idle read timeout. Frontend workspace fetches are sequential so a normal refresh does not exceed the server cap. There is no external provider implementation, map service, telemetry, local AI model, or paid API in the running application.

## Actual verification

- `python3 -m unittest discover -s tests -v`: **21 passed**. Tests cover migration and isolation, recovery, review and audit, access control, request limits, database symlink rejection, encrypted backup/restore, wrong passphrase, unsafe paths, and incomplete restore. Loopback and GnuPG agent tests required a local sandbox escalation.
- `/usr/bin/tsc -p frontend/tsconfig.json --noEmit`: passed.
- `npm run test:browser`: **1 passed** with Playwright headless Chromium. It exercised access-code denial and entry, investigation/source/asset/evidence/hypothesis/link creation, checksum verification, interrupted-import review, audit history, reload, and absence of external page requests. Earlier browser runs exposed concurrent frontend fetches that could exceed the four-request cap; the frontend now refreshes lists sequentially and disables controls during updates.
- `python3 scripts/measure_normal_operations.py`: completed one synthetic loopback baseline. Startup including TypeScript compilation was 2,928.4 ms; idle backend RSS was 22,740 KiB; a 1 MiB import was 954.03 ms; evidence-list median/p95 over 20 reads was 1.90/4.24 ms; RSS after workflow was 23,064 KiB. See `PERFORMANCE.md` for all timings and limits.
- Encrypted backup/restore round trip succeeded with a recorded original and incomplete staged import. Wrong passphrase, altered original, unsafe archive path, and failed restore startup were rejected. The GnuPG implementation was tested with an isolated temporary home and synthetic passphrase.

## Environment and dependencies

The prior audit found two exposed WSL CPUs (Intel i5-4460S), 5.8 GiB WSL RAM, 2 GiB swap, and ample repository disk space at that time. Python 3.12, Node 22, `/usr/bin/tsc`, and GnuPG 2.4.4 are available. The runtime still has no Python package dependencies. Browser tests optionally use pinned `@playwright/test` 1.65.2 and a project-local ignored headless Chromium shell; `package-lock.json` records the Node dependency. No advanced GIS, OCR, or AI packages were added. No global or Windows configuration was changed.

## Known limits and next milestone

The live SQLite database and originals are unencrypted. Encrypted backup staging briefly creates plaintext in restricted temporary directories; OS swap, filesystem snapshots, same-user process access, key management, and cross-machine restore are not resolved. The access code is stronger than the former publicly embedded token but does not defend against a compromised same-user process. Audit triggers prevent ordinary changes but are not tamper-evident against SQLite replacement. Unsealed or mismatched imports still need manual file repair or quarantine; recording a review does not clear them. There is no absolute HTTP request deadline or safe document parser. Browser process memory, sustained loads, and cross-machine restore remain unmeasured or unverified.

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
