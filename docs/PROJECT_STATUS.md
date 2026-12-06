# Project status — 2026-12-06

## State

Phase 0 audit and a synthetic-only Phase 1 vertical slice are implemented. The long-term requirements are preserved in `MASTER_SPEC.md`. The app creates investigations, sources, original assets, evidence, hypotheses, and supporting/contradictory links; it persists metadata in SQLite and original bytes on disk. No real research was accessed. This is not approved for real-data use.

## Audit

The repository was `/home/tickle/bme/projects/maps-edge`, branch `main` at `c2df50d`, tracking `origin/main`, with a clean working tree before implementation. Initially it contained only `AGENTS.md`, `.gitignore`, and `.env.example`. An ignored `.env` exists; its contents were not read. No private research directory was enumerated or inspected. Git history was not changed. Python 3.12.3, Node 22.23.1, pnpm 11.20.0, Git 2.43.0, `/usr/bin/tsc`, and Docker command were present; FastAPI, Uvicorn, pytest, and httpx were absent. Docker daemon availability was not tested. WSL reports two CPUs (Intel i5-4460S), 5.8 GiB RAM with 4.7 GiB available at audit, 2 GiB unused swap, and 901 GiB available on the repository filesystem. These are snapshots, not capacity guarantees. Host Windows RAM was not remeasured. No package installation was needed.

## Verification performed

- `python3 -m unittest discover -s tests -v`: 4 tests passed after allowing a loopback socket for the HTTP guard test. Initial sandbox-only run had one socket permission error; application assertions passed.
- `/usr/bin/tsc -p frontend/tsconfig.json --noEmit`: passed.
- `BME_SYNTHETIC_DIR=/tmp/bme-synthetic-smoke-20261206 BME_PORT=18765 ./run-dev.sh`: launched on loopback, then shut down with Ctrl+C. GET requests for `/`, `/app.js`, `/style.css`, and `/api/health` all returned HTTP 200. Health returned `{ "status": "ok", "schema": 1, "mode": "synthetic-only" }`.
- Idle backend RSS measured by `ps -eo pid,rss,comm`: 22,776 KiB. This excludes browser and shell, and is a single observation after launch. TypeScript compilation runs only at startup.

## Acceptance status

Passed: repository and instructions checked; pre-existing work preserved; runtime and resource audit; no private data access; local launch; local page, JavaScript, stylesheet, and backend health response; database initialization and repeatable version-1 migration; investigation/source/asset/evidence/hypothesis/link create and retrieval; original bytes and checksum; persistence after service reconstruction; invalid input errors; fail-closed config; provider denial; cross-investigation checks; traversal and symlink tests; local-only bind and browser request guard; no external browser resources; backend tests and frontend type check; CPU-only and no paid API/model. Tests exercised both support and contradiction links and checksum mismatch detection.

Unverified: full visual browser workflow, memory under sustained use, package licensing outside the selected tools, outbound network behavior under OS observation, and host-level protection from other local processes. Deferred: asset preview (metadata is available), formal frontend unit/browser tests, encrypted backups and exports, true at-rest encryption, audit history, and all advanced modules. No known failing application test remains. Asset filenames are currently limited to a conservative ASCII set, and uploads are limited to 20 MiB.

## Current security limitations and next step

Read `SECURITY.md` and `THREAT_MODEL.md`. No general network isolation, strong local-user authentication, encrypted storage, backup/restore, safe document parser, or crash recovery is implemented. The next milestone is hardening the synthetic foundation and testing backup/restore before any real-data gate. Codex telemetry effective behavior remains a separate review item. No approval is required to continue synthetic local development; real research access, external transmission, dependency downloads, host changes, or publication require separate authorization under the project instructions.

## Resume commands

From WSL Bash: `python3 -m unittest discover -s tests -v`, `/usr/bin/tsc -p frontend/tsconfig.json --noEmit`, and `BME_SYNTHETIC_DIR=/tmp/bme-synthetic-work ./run-dev.sh` after creating that directory with mode 0700. Stop with Ctrl+C. See README for the sample workflow and `decisions/0001-dependency-free-slice.md` for the architecture decision.
