# Project status — 2026-12-06

## State

Phase 0 audit, a synthetic-only Phase 1 vertical slice, storage recovery, and bounded HTTP request handling are implemented. The long-term requirements are preserved in `MASTER_SPEC.md`. The app creates investigations, sources, original assets, evidence, hypotheses, and supporting/contradictory links; it persists metadata in SQLite and original bytes on disk. No real research was accessed. This is not approved for real-data use.

## Audit

The repository was `/home/tickle/bme/projects/maps-edge`, branch `main` at `c2df50d`, tracking `origin/main`, with a clean working tree before implementation. Initially it contained only `AGENTS.md`, `.gitignore`, and `.env.example`. An ignored `.env` exists; its contents were not read. No private research directory was enumerated or inspected. Git history was not changed. Python 3.12.3, Node 22.23.1, pnpm 11.20.0, Git 2.43.0, `/usr/bin/tsc`, and Docker command were present; FastAPI, Uvicorn, pytest, and httpx were absent. Docker daemon availability was not tested. WSL reports two CPUs (Intel i5-4460S), 5.8 GiB RAM with 4.7 GiB available at audit, 2 GiB unused swap, and 901 GiB available on the repository filesystem. These are snapshots, not capacity guarantees. Host Windows RAM was not remeasured. No package installation was needed.

## Verification performed

- `python3 -m unittest discover -s tests -v`: 13 tests passed after allowing a loopback socket for the HTTP guard test. The HTTP guard test requires loopback socket permission in the sandbox.
- `/usr/bin/tsc -p frontend/tsconfig.json --noEmit`: passed.
- `BME_SYNTHETIC_DIR=$(mktemp -d /tmp/bme-synthetic-recovery-XXXXXX) BME_PORT=18766 ./run-dev.sh`: launched on loopback, then shut down with Ctrl+C. GET requests for `/`, `/app.js`, `/style.css`, and `/api/health` all returned HTTP 200. Health reported schema 2 and recovery counts of zero for a fresh synthetic directory.
- A fresh synthetic launch with `BME_PORT=18767` served `/`, `/app.js`, and `/api/health` with HTTP 200; health reported schema 2 and zero recovery warnings. The bounded service measured 22,700 KiB idle RSS using `ps -eo pid,rss,comm` and the PID bound to port 18767. This excludes browser and shell. TypeScript compilation runs only at startup.

## Acceptance status

Passed: repository and instructions checked; pre-existing work preserved; runtime and resource audit; no private data access; local launch; local page, JavaScript, stylesheet, and backend health response; database initialization and atomic version-1 and version-2 migrations, including exact legacy-schema adoption; investigation/source/asset/evidence/hypothesis/link create and retrieval; original bytes and checksum; persistence after service reconstruction; invalid input errors; fail-closed config; provider denial; cross-investigation checks; traversal and symlink tests; local-only bind, browser request guard, bounded request threads, idle read timeout, and HTTP 503 overload response; no external browser resources; backend tests and frontend type check; CPU-only and no paid API/model. Tests exercised both support and contradiction links and checksum mismatch detection.

Unverified: full visual browser workflow, memory under sustained use, package licensing outside the selected tools, outbound network behavior under OS observation, and host-level protection from other local processes. Deferred: asset preview (metadata is available), formal frontend unit/browser tests, encrypted backups and exports, true at-rest encryption, audit history, and all advanced modules. Storage recovery tests cover interrupted migrations, unknown partial schemas, sealed staged and published files, incomplete uploads, untracked files, corrupted and symlinked staged files, and a duplicate instance. The current suite also checks invalid resource limits, HTTP 503 saturation, idle-client timeout, and recovery after an upload times out. No known failing application test remains. Asset filenames are currently limited to a conservative ASCII set, and uploads are limited to 20 MiB.

## Current security limitations and next step

Read `SECURITY.md` and `THREAT_MODEL.md`. No general network isolation, strong local-user authentication, encrypted storage, backup/restore, or safe document parser is implemented. Sealed imports recover after restart; incomplete or mismatched bytes remain for manual review. The next milestone is a controlled unresolved-import review workflow and a tested backup/restore design before any real-data gate. The socket timeout is per idle read, not an absolute request deadline. Codex telemetry effective behavior remains a separate review item. No approval is required to continue synthetic local development; real research access, external transmission, dependency downloads, host changes, or publication require separate authorization under the project instructions.

## Resume commands

From WSL Bash: `python3 -m unittest discover -s tests -v`, `/usr/bin/tsc -p frontend/tsconfig.json --noEmit`, and `BME_SYNTHETIC_DIR=/tmp/bme-synthetic-work ./run-dev.sh` after creating that directory with mode 0700. Stop with Ctrl+C. See README for the sample workflow, `STORAGE_RECOVERY.md` for interrupted imports, and the decision records for architecture changes.
