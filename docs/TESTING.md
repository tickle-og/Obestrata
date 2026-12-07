# Testing

Run in WSL Bash from the repository root:

```bash
.venv/bin/python -m unittest discover -s tests -v
/usr/bin/tsc -p frontend/tsconfig.json --noEmit
npm run test:browser
python3 scripts/measure_normal_operations.py
.venv/bin/python scripts/measure_geographic_window.py
.venv/bin/python scripts/measure_broad_geography.py
```

Backend tests use only new temporary synthetic data directories. They cover migration through schema version 6, isolated investigations, metadata edits, archive/restore, guarded removal and change history, integrity, interrupted imports, review and audit history, local access checks, request limits, encrypted backup/restore including a schema-3 archive, wrong passphrases, unsafe archive entries, and fail-closed incomplete restore. Geographic tests cover invalid and out-of-region geometry, alternative versions, ownership, partial cells, total prior mass, combined CONUS/Alaska weight normalization, exclusions, local reference layers, drawing, bounded GeoPackage extraction and its access-controlled binary HTTP route, viewport caps, and engine-version drift. The test suite requires a loopback socket and GnuPG for backup tests. GnuPG tests use an isolated temporary home and synthetic passphrase.

The browser test uses Playwright's headless Chromium shell, starts a temporary local service, reads its one-time access code without printing it, and exercises the actual UI from access through evidence, checksum verification, review, audit, reload, metadata editing, unlinking, guarded removal, investigation archive/restore, synthetic boundary/grid creation, combined regional model switching, offline reference overlay, and map drawing. It checks that page requests stay on loopback. The browser binary is stored in ignored `.playwright-browsers/`; screenshots and traces are off by default, and generated test results are ignored. No real investigation data is used.

One-time browser setup, if dependencies are missing:

```bash
npm ci --ignore-scripts --no-audit --no-fund
npm run install:browser
```

The Node test dependency is pinned in `package-lock.json`. The browser download is substantial (the headless shell download measured about 126 MiB on this setup) and is optional for running the application. Do not run the browser test against a real research directory.

The previous schema-4 baseline had 24 backend tests and one browser test passing. Current results and measured conditions are in [project status](PROJECT_STATUS.md) and [performance](PERFORMANCE.md).
