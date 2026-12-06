# Development and verification

Use WSL Bash. Python 3.12 standard library runs the backend; `/usr/bin/tsc` compiles `frontend/src/app.ts`. No Python virtual environment or npm install is needed for this dependency-free slice. If `/usr/bin/tsc` is missing on another machine, install a reviewed project-local TypeScript compiler before launch, or use a previously compiled asset only after reviewing its provenance. The generated `frontend/generated/app.js` is ignored by Git.

The launch script intentionally ignores `.env` and requires `BME_SYNTHETIC_DIR`; this avoids accidentally using private research configuration. Pick a dedicated `/tmp/bme-synthetic-*` path; other paths are rejected to prevent accidental private research access. `mkdir -p -m 700 /tmp/bme-synthetic-work` creates it. Run `BME_SYNTHETIC_DIR=/tmp/bme-synthetic-work ./run-dev.sh`, then Ctrl+C to stop. A second start with the same path retains metadata and originals. A second start on the same port fails with an address-in-use error. There is no daemon or extra service to stop.

Tests: `python3 -m unittest discover -s tests -v` and `/usr/bin/tsc -p frontend/tsconfig.json --noEmit`. Tests use temporary directories only. HTTP tests bind to loopback, which a restricted sandbox may deny. For a manual smoke test, open the local address shown by the launcher and follow the README workflow.

Version-1 databases migrate to version 2 on startup. The application takes a lock on its synthetic data directory, so stop the running instance before launching another with the same directory. If the browser reports interrupted imports or untracked files, follow `STORAGE_RECOVERY.md`; the app retains those bytes and does not automatically delete them.

Optional server limits: set `BME_MAX_CONNECTIONS=4` and `BME_READ_TIMEOUT_SECONDS=15` on the launch command to use the defaults explicitly. Values outside 1–16 connections or 1–120 seconds fail startup. A saturated server returns HTTP 503. The timeout covers an idle socket read, not total request duration.

Rollback code changes by reviewing `git diff` and selectively reverting the new files; do not remove or reset unrelated work. Removing `/tmp/bme-synthetic-work` deletes the synthetic database and original fixtures, so inspect its contents and keep a copy if needed before any deletion. No migration downgrade exists. Never point this development build at real research.

Licensing: the Python runtime is PSF-licensed, SQLite is public domain, and TypeScript tooling is Apache-2.0. No third-party runtime packages or data sets were added. Recheck licenses when adding optional processing libraries.
