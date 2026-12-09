# Project status — 2026-12-07

## Current state

The local, synthetic-only investigation workflow covers isolated workspaces, evidence and hypothesis records, provenance, guarded editing and removal, archive/restore, import recovery and review, audit/history, a terminal access code, and offline encrypted synthetic backups. Geographic work includes versioned map notes, reviewed area proposals, and a local probability comparison engine with immutable versions, explicit idea and location shares, bounded evidence updates, an outside bucket, sensitivity checks, and a conditional map result. The dashboard separates overview, sources and files, evidence and ideas, map and areas, and review and history with plain-language guidance. See [geographic workspace](GEO_WORKSPACE.md), [probability comparisons](PROBABILITY_ENGINE.md), and [model plan](GEO_PLAN.md). This remains a development environment and is **not approved for real confidential research**.

No private research directory, actual investigation map, existing `.env` contents, or real investigation data was read. Development, browser checks, and benchmarks used invented fixtures in temporary synthetic directories. No geographic dataset, map tile, imagery, external model, or remote provider was bundled or contacted.

## Architecture and verification

One Python service serves the TypeScript UI and SQLite API on loopback. Schema version 8 stores probability comparison snapshots and updates alongside map note revisions, reviews, geographic models, and original records. An update requires a distinct evidence entry, source, and dependency group; an area update also requires a current accepted polygon note linked to that evidence. A new version can add or remove updates or change starting shares. Exact local area intersections normalize result mass over ideas, regions, and outside without materializing all map squares. Existing snapshots retain their historical inputs. The output remains conditional on entered assumptions and is not empirically calibrated. Geographic routes use pinned optional project-local pyproj, Shapely, NumPy, and certifi; core record routes still run without them. PROJ network access is disabled.

- `.venv/bin/python -m unittest discover -s tests -v`: **40 passed**, including schema-8 atomic migration, exact two-idea expectations, area-square integration, reversible snapshots, duplicate-source and dependency gates, a synthetic Bayesian calibration identity, map note review, recovery, access, and encrypted backup checks.
- `/usr/bin/tsc -p frontend/tsconfig.json --noEmit`: passed.
- `npm run test:browser`: **2 passed**, covering local access, record CRUD, map notes and review, probability version creation and reversal, conditional map squares, and loopback-only page requests.
- `.venv/bin/python scripts/measure_probability.py`: a two-idea, two-update synthetic model returned 139 squares. Median direct local calls took 72.54 ms for detail, 235.25 ms for the square window, and 196.98 ms for leave-one-out sensitivity; peak process RSS was 59,820 KiB. See [performance](PERFORMANCE.md).
- `.venv/bin/python scripts/measure_broad_geography.py`: the synthetic CONUS/Alaska model reported 5,043,900 and 3,331,020 candidate-cell upper bounds without materialization. Median 400-cell direct local windows took 98.30 ms and 194.07 ms, respectively. The process RSS after both workloads was 67,808 KiB. See [performance](PERFORMANCE.md) for conditions and limits.

The full backend suite and browser test used local sandbox permission for loopback and isolated GnuPG operations. Runtime Python packages remain only in ignored `.venv`; no global or Windows configuration was changed.

## 2026-12-09 correctness update

The workspace accepts ordinary Unicode display filenames, opens verified originals, shows comparison-derived starting shares in the square inspector, and draws a first area from a local regional extent. Geographic engine upgrades can create new versions with provenance and area differences. The interface shows server-calculated deletion blockers, preserves map-note review drafts during refresh, and asks before saving a duplicate already in the investigation. Schema version 8 remains in use.

## Limits and next work

A single boundary still belongs to one region, while a combined model can include both. The boundary guard boxes are coarse. User-supplied offline reference geometry is visual context, not a verified terrain, land ownership, or safety basemap. The GeoPackage path is a small 2D vector subset and records a source hash without keeping the uploaded original bytes. Manually drawn exclusions, starting shares, and likelihood ratios are explicit assumptions. There is no empirical calibration, automatic dependency detection, GIS job, candidate ranking, or agent. The access code does not identify individual reviewers.

The current review stops after the Phase 1 correctness fixes. Later probability, map, layout, and workflow plans await owner direction. The [real-data readiness proposal](SECURITY.md#proposal-for-real-data-readiness) covers storage, encryption, outbound isolation, file handling, and a second-machine restore. The live SQLite database, map notes, probability models, boundaries, reference layers, and original assets remain unencrypted. Same-user process isolation, enforceable outbound isolation, operational backup restore on another machine, and safe real-data handling still need work. Do not ingest confidential research before the real-data gate is implemented, verified, and explicitly authorized by the owner. See [security](SECURITY.md).

## Resume commands (WSL Bash)

```bash
cd /home/tickle/bme/projects/maps-edge
.venv/bin/python -m unittest discover -s tests -v
/usr/bin/tsc -p frontend/tsconfig.json --noEmit
npm run test:browser
.venv/bin/python scripts/measure_broad_geography.py
.venv/bin/python scripts/measure_probability.py
BME_SYNTHETIC_DIR=/tmp/bme-synthetic-work ./run-dev.sh
```

Create `/tmp/bme-synthetic-work` with mode 0700 if absent. Stop the application with Ctrl+C. Setup and backup/restore commands are in [development instructions](DEVELOPMENT.md) and [backup/restore](BACKUP_AND_RESTORE.md).
