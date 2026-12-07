# Project status — 2026-12-07

## Current state

The local, synthetic-only investigation workflow covers isolated workspaces, evidence and hypothesis records, provenance, guarded editing and removal, archive/restore, import recovery and review, audit/history, a terminal access code, and offline encrypted synthetic backups. The geographic foundation now supports versioned boundaries, separate CONUS and Alaska equal-area projections, immutable combined models with regional weights and exclusions, virtual grids, offline reference layers, bounded GeoPackage extraction, map drawing, and cell inspection. See [geographic workspace](GEO_WORKSPACE.md), [model plan](GEO_PLAN.md), and [ADR 0008](decisions/0008-combined-geography-and-local-context.md). This remains a development environment and is **not approved for real confidential research**.

No private research directory, actual investigation map, existing `.env` contents, or real investigation data was read. Development, browser checks, and benchmarks used invented fixtures in temporary synthetic directories. No geographic dataset, map tile, imagery, external model, or remote provider was bundled or contacted.

## Architecture and verification

One Python service serves the TypeScript UI and SQLite API on loopback. Schema version 6 stores combined model versions, per-region primary/exclusion boundary selections, weights, and local reference layers. CONUS and Alaska geometry is projected and clipped in its own CRS; only normalized probability mass is combined. Region weights sum to one, and the outside-region reserve stays separate. Cells are computed from a stable projected-meter lattice on demand, with a 400-candidate viewport cap. A large region stores a compact model instead of millions of cell rows. The prior remains uncalibrated. Geographic routes use pinned optional project-local pyproj, Shapely, NumPy, and certifi; core record routes still run without them. PROJ network access is disabled.

- `.venv/bin/python -m unittest discover -s tests -v`: **34 passed**, including schema-6 atomic migration, two-region mass normalization, exclusions, drawing, local reference layers, GeoPackage extraction and its access-controlled binary HTTP route, ownership and version drift, plus the existing recovery, access, and encrypted backup checks.
- `/usr/bin/tsc -p frontend/tsconfig.json --noEmit`: passed.
- `npm run test:browser`: **1 passed**, covering the full record workflow, geographic boundary/grid creation, combined model and Alaska region switching, offline reference overlay, drawing, and loopback-only page requests. A concurrent run failed during the older file-upload step under resource contention; the isolated rerun passed.
- `.venv/bin/python scripts/measure_broad_geography.py`: the synthetic CONUS/Alaska model reported 5,043,900 and 3,331,020 candidate-cell upper bounds without materialization. Median 400-cell direct local windows took 98.30 ms and 194.07 ms, respectively. The process RSS after both workloads was 67,808 KiB. See [performance](PERFORMANCE.md) for conditions and limits.

The full backend suite and browser test used local sandbox permission for loopback and isolated GnuPG operations. Runtime Python packages remain only in ignored `.venv`; no global or Windows configuration was changed.

## Limits and next work

A single boundary still belongs to one region, while a combined model can include both. The boundary guard boxes are coarse. User-supplied offline reference geometry is visual context, not a verified terrain, land ownership, or safety basemap. The GeoPackage path is a small 2D vector subset and records a source hash without keeping the uploaded original bytes. Exclusions and regional weights are explicit assumptions, not reviewed evidence. There are no spatial evidence links, posterior updates, calibrated containment probabilities, GIS jobs, candidate rankings, or agents.

The next implementation milestone is [geographic evidence and annotations](ROADMAP.md): versioned map observations linked to sources, evidence, and hypotheses, with review controls and reversible spatial constraints. The live SQLite database, boundaries, reference layers, and original assets remain unencrypted. Same-user process isolation, enforceable outbound isolation, operational backup restore on another machine, and safe real-data handling still need work. Do not ingest confidential research before the real-data gate is implemented, verified, and explicitly authorized by the owner. See [security](SECURITY.md).

## Resume commands (WSL Bash)

```bash
cd /home/tickle/bme/projects/maps-edge
.venv/bin/python -m unittest discover -s tests -v
/usr/bin/tsc -p frontend/tsconfig.json --noEmit
npm run test:browser
.venv/bin/python scripts/measure_broad_geography.py
BME_SYNTHETIC_DIR=/tmp/bme-synthetic-work ./run-dev.sh
```

Create `/tmp/bme-synthetic-work` with mode 0700 if absent. Stop the application with Ctrl+C. Setup and backup/restore commands are in [development instructions](DEVELOPMENT.md) and [backup/restore](BACKUP_AND_RESTORE.md).
