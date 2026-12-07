# Development and verification

Use WSL Bash. Python 3.12 standard library runs the core backend; `/usr/bin/tsc` compiles the browser modules. The optional geographic workspace needs pinned pyproj, Shapely, NumPy, and certifi in an ignored project virtual environment. Set it up with:

```bash
cd /home/tickle/bme/projects/maps-edge
UV_CACHE_DIR=/tmp/bme-uv-cache uv venv .venv
UV_CACHE_DIR=/tmp/bme-uv-cache uv pip install --python .venv/bin/python -r requirements-geo.txt
```

`run-dev.sh` uses `.venv/bin/python` when present. Without it, core records still run but geographic endpoints return a setup error. No Python package is installed globally. If `/usr/bin/tsc` is missing on another machine, install a reviewed project-local TypeScript compiler before launch, or use a previously compiled asset only after reviewing its provenance. The generated `frontend/generated/*.js` files are ignored by Git.

The launch script intentionally ignores `.env` and requires `BME_SYNTHETIC_DIR`; this avoids accidentally using private research configuration. Pick a dedicated `/tmp/bme-synthetic-*` path; other paths are rejected to prevent accidental private research access. `mkdir -p -m 700 /tmp/bme-synthetic-work` creates it. Run `BME_SYNTHETIC_DIR=/tmp/bme-synthetic-work ./run-dev.sh`, enter the newly printed access code in the browser, then Ctrl+C to stop. A second start with the same path retains metadata and originals but generates a new access code. A second start on the same port fails with an address-in-use error. There is no application daemon or extra network service to stop.

Tests: `.venv/bin/python -m unittest discover -s tests -v` and `/usr/bin/tsc -p frontend/tsconfig.json --noEmit`. Core tests also run with system `python3`; geographic tests skip without the optional packages. Tests use temporary synthetic directories only. HTTP tests bind to loopback, which a restricted sandbox may deny. For a manual smoke test, open the local address shown by the launcher and follow the README and `GEO_WORKSPACE.md` workflows.

Browser coverage: install the pinned optional test dependency with `npm ci --ignore-scripts --no-audit --no-fund`, download only the headless Chromium shell into ignored local storage with `npm run install:browser`, then run `npm run test:browser`. Playwright uses one worker, temporary synthetic storage, a loopback server, and no screenshots or traces by default. These packages are needed only for the browser test. `python3 scripts/measure_normal_operations.py` prints a repeatable synthetic HTTP and backend-memory baseline. The encrypted backup/restore CLI and its limits are documented in `BACKUP_AND_RESTORE.md`.

Version-1 through version-7 databases migrate to version 8 on startup. The application takes a lock on its synthetic data directory, so stop the running instance before launching another with the same directory or creating a backup. If the browser reports interrupted imports or untracked files, follow `STORAGE_RECOVERY.md`; the app retains those bytes and does not automatically delete them. See `INVESTIGATION_WORKFLOW.md` for the record workflow, `GEO_WORKSPACE.md` for the geographic map, and `PROBABILITY_ENGINE.md` for conditional comparisons.

Optional server limits: set `BME_MAX_CONNECTIONS=4` and `BME_READ_TIMEOUT_SECONDS=15` on the launch command to use the defaults explicitly. Values outside 1–16 connections or 1–120 seconds fail startup. A saturated server returns HTTP 503. The timeout covers an idle socket read, not total request duration.

Rollback code changes by reviewing `git diff` and selectively reverting the new files; do not remove or reset unrelated work. Removing `/tmp/bme-synthetic-work` deletes the synthetic database and original fixtures, so inspect its contents and keep a copy if needed before any deletion. No migration downgrade exists. Never point this development build at real research.

Licensing: the Python runtime is PSF-licensed, SQLite is public domain, and TypeScript tooling is Apache-2.0. The optional local geographic runtime adds [pyproj](https://pypi.org/project/pyproj/) (MIT), [Shapely](https://pypi.org/project/shapely/) (BSD-3-Clause; bundled GEOS has LGPL terms), NumPy (BSD-3-Clause), and certifi (MPL-2.0). Review packaging and license obligations before redistribution. No geographic dataset, map tile, style, or imagery dependency was added.

The browser test dependency is pinned to `@playwright/test` 1.65.2 and used only in development ([npm package](https://www.npmjs.com/package/%40playwright/test), Apache-2.0). The headless Chromium binary is downloaded into ignored local storage and is not committed or redistributed. GnuPG is a system dependency for synthetic encrypted backups and is invoked with an isolated temporary home. Review licensing again before packaging or distribution.
