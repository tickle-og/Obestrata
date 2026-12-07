# Project status — 2026-12-07

## Current state

The local, synthetic-only investigation workflow covers isolated workspaces, evidence and hypothesis records, provenance, guarded editing and removal, archive/restore, import recovery and review, audit/history, a terminal access code, and offline encrypted synthetic backups. The geographic work now adds versioned map notes linked to sources and optionally evidence and ideas, a note about possible source overlap, human decisions on each revision, and accepted area proposals that can be selected in a new immutable model. The dashboard separates overview, sources and files, evidence and ideas, map and areas, and review and history with plain-language guidance. See [geographic workspace](GEO_WORKSPACE.md), [model plan](GEO_PLAN.md), and [ADR 0008](decisions/0008-combined-geography-and-local-context.md). This remains a development environment and is **not approved for real confidential research**.

No private research directory, actual investigation map, existing `.env` contents, or real investigation data was read. Development, browser checks, and benchmarks used invented fixtures in temporary synthetic directories. No geographic dataset, map tile, imagery, external model, or remote provider was bundled or contacted.

## Architecture and verification

One Python service serves the TypeScript UI and SQLite API on loopback. Schema version 7 stores map note revisions and append-only review decisions alongside combined model versions, per-region area selections, weights, and local reference layers. A reviewed proposed exclusion is promoted to a boundary version; its later revision or withdrawal blocks selection in a new model. Existing model versions keep their historical inputs. CONUS and Alaska geometry is projected and clipped in its own CRS; only normalized probability mass is combined. Region weights sum to one, and the outside-region reserve stays separate. Cells are computed from a stable projected-meter lattice on demand, with a 400-candidate viewport cap. The prior remains uncalibrated. Geographic routes use pinned optional project-local pyproj, Shapely, NumPy, and certifi; core record routes still run without them. PROJ network access is disabled.

- `.venv/bin/python -m unittest discover -s tests -v`: **36 passed**, including schema-7 atomic migration, map note revision and review controls, cross-workspace link rejection, exclusion withdrawal, two-region mass normalization, GeoPackage extraction, recovery, access, and encrypted backup checks.
- `/usr/bin/tsc -p frontend/tsconfig.json --noEmit`: passed.
- `npm run test:browser`: **1 passed**, covering local access, record CRUD, the reorganized sections, boundary and model creation, offline map and drawing, map note review and promotion, region switching, and loopback-only page requests.
- `.venv/bin/python scripts/measure_broad_geography.py`: the synthetic CONUS/Alaska model reported 5,043,900 and 3,331,020 candidate-cell upper bounds without materialization. Median 400-cell direct local windows took 98.30 ms and 194.07 ms, respectively. The process RSS after both workloads was 67,808 KiB. See [performance](PERFORMANCE.md) for conditions and limits.

The full backend suite and browser test used local sandbox permission for loopback and isolated GnuPG operations. Runtime Python packages remain only in ignored `.venv`; no global or Windows configuration was changed.

## Limits and next work

A single boundary still belongs to one region, while a combined model can include both. The boundary guard boxes are coarse. User-supplied offline reference geometry is visual context, not a verified terrain, land ownership, or safety basemap. The GeoPackage path is a small 2D vector subset and records a source hash without keeping the uploaded original bytes. Manually drawn exclusions and regional weights are explicit assumptions. Reviewed map notes do not change probability values automatically. There are no posterior updates, calibrated containment probabilities, GIS jobs, candidate rankings, or agents. The access code does not identify individual reviewers.

The next implementation milestone is the [probability engine](ROADMAP.md): versioned likelihood operations with correlation controls, sensitivity analysis, and calibration checks. The live SQLite database, map notes, boundaries, reference layers, and original assets remain unencrypted. Same-user process isolation, enforceable outbound isolation, operational backup restore on another machine, and safe real-data handling still need work. Do not ingest confidential research before the real-data gate is implemented, verified, and explicitly authorized by the owner. See [security](SECURITY.md).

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
