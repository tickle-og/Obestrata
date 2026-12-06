# Testing

Run in WSL Bash from the repository root:

```bash
python3 -m unittest discover -s tests -v
/usr/bin/tsc -p frontend/tsconfig.json --noEmit
npm run test:browser
python3 scripts/measure_normal_operations.py
```

Backend tests use only new temporary synthetic data directories. They cover migration through schema version 4, isolated investigations, metadata edits, archive/restore, guarded removal and change history, integrity, interrupted imports, review and audit history, local access checks, request limits, encrypted backup/restore including a schema-3 archive, wrong passphrases, unsafe archive entries, and fail-closed incomplete restore. The test suite requires a loopback socket and GnuPG for backup tests. GnuPG tests use an isolated temporary home and synthetic passphrase.

The browser test uses Playwright's headless Chromium shell, starts a temporary local service, reads its one-time access code without printing it, and exercises the actual UI from access through evidence, checksum verification, review, audit, reload, metadata editing, unlinking, guarded removal, and investigation archive/restore. It checks that page requests stay on loopback. The browser binary is stored in ignored `.playwright-browsers/`; screenshots and traces are off by default, and generated test results are ignored. No real investigation data is used.

One-time browser setup, if dependencies are missing:

```bash
npm ci --ignore-scripts --no-audit --no-fund
npm run install:browser
```

The Node test dependency is pinned in `package-lock.json`. The browser download is substantial (the headless shell download measured about 126 MiB on this setup) and is optional for running the application. Do not run the browser test against a real research directory.

Actual result on 2026-12-06: 24 backend tests passed, frontend type checking passed, one browser end-to-end test passed, and the synthetic normal-operation baseline completed on schema version 4. See `PERFORMANCE.md` for values and conditions.
