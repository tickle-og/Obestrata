# Project status — 2026-12-06

## Current state

The local, synthetic-only investigation workflow covers isolated workspaces, evidence and hypothesis records, provenance, guarded editing and removal, archive/restore, import recovery and review, audit/history, a terminal access code, and offline encrypted synthetic backups. The first geographic foundation slice now adds immutable GeoJSON boundary versions, CONUS/Alaska projection, compact virtual grids, an area-weighted initial prior with an explicit outside reserve, and an offline SVG map with cell inspection. See [the geographic plan](GEO_PLAN.md) and [workspace guide](GEO_WORKSPACE.md). This remains a development environment and is **not approved for real confidential research**.

No private research directory, actual investigation map, existing `.env` contents, or real investigation data was read. Development, browser checks, and benchmarks used invented fixtures in temporary synthetic directories. No geographic dataset, map tile, imagery, external model, or remote provider was added.

## Architecture and verification

One Python service serves the TypeScript UI and SQLite API on loopback. Schema version 5 stores boundary and grid definitions under investigation IDs; cells are derived from a stable projected-meter lattice on demand. A viewport is limited to 400 candidate cells. The model labels every cell prior as uncalibrated and keeps the outside reserve separate. Geographic routes use pinned optional project-local pyproj, Shapely, NumPy, and certifi; core record routes still run without them. The service has a four-request default concurrency cap and a 15-second idle read timeout. Geographic package network access is disabled.

- `.venv/bin/python -m unittest discover -s tests -v`: **29 passed**, covering the prior record, security, recovery, and backup checks plus geographic validity, ownership, alternative versions, prior normalization, partial cells, bounded windows, and engine-version drift.
- `/usr/bin/tsc -p frontend/tsconfig.json --noEmit`: passed.
- `npm run test:browser`: **1 passed**, including the full record workflow and synthetic boundary/grid creation, map cell inspection, and a loopback-only page request check.
- `.venv/bin/python scripts/measure_geographic_window.py`: one 400-cell synthetic window took 89.47 ms median and 121.71 ms maximum over five direct local service calls; process RSS was 60,624 KiB after the workflow. See [performance](PERFORMANCE.md) for workload and limits.
- The earlier schema-4 normal-operation HTTP baseline remains recorded in [performance](PERFORMANCE.md); it was not rerun for this geographic slice.

The full backend suite and browser test used local sandbox permission for loopback and isolated GnuPG operations. Runtime Python packages were installed only in ignored `.venv`; no global or Windows configuration was changed.

## Limits and next work

The geographic boundary guard boxes are coarse; a single boundary does not span CONUS and Alaska. The map has no basemap, terrain, ownership, imagery, or candidate-location ranking. There are no map annotations, spatial evidence links, posterior updates, calibrated containment probabilities, GIS jobs, or agents. Complete the broad geographic foundation next: multi-CRS workspaces, regional aggregation, alternative inclusion/exclusion regions, import/drawing tools, and a larger synthetic performance check. Those steps are in [the roadmap](ROADMAP.md).

The live SQLite database, boundaries, and original assets remain unencrypted. Same-user process isolation, enforced outbound network isolation, operational backup restore on another machine, and a safe real-data handling policy are still needed. Do not ingest confidential research before the real-data gate is implemented, verified, and explicitly authorized by the owner. Archiving keeps data on disk; unsealed import bytes remain for manual review. See [security](SECURITY.md) and [backup/restore](BACKUP_AND_RESTORE.md).

## Resume commands (WSL Bash)

```bash
cd /home/tickle/bme/projects/maps-edge
.venv/bin/python -m unittest discover -s tests -v
/usr/bin/tsc -p frontend/tsconfig.json --noEmit
npm run test:browser
.venv/bin/python scripts/measure_geographic_window.py
BME_SYNTHETIC_DIR=/tmp/bme-synthetic-work ./run-dev.sh
```

Create `/tmp/bme-synthetic-work` with mode 0700 if absent. Stop the application with Ctrl+C. Setup and backup/restore commands are in [development instructions](DEVELOPMENT.md) and [backup/restore](BACKUP_AND_RESTORE.md).
