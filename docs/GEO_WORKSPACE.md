# Synthetic geographic workspace

This workspace is for invented geographic fixtures only. The app still stores live SQLite data and imported originals without encryption; it has no authorization to ingest actual investigation data. The map makes no external tile, style, font, imagery, or geocoding request.

## Setup and launch in WSL Bash

```bash
cd /home/tickle/bme/projects/maps-edge
UV_CACHE_DIR=/tmp/bme-uv-cache uv venv .venv
UV_CACHE_DIR=/tmp/bme-uv-cache uv pip install --python .venv/bin/python -r requirements-geo.txt
mkdir -p -m 700 /tmp/bme-synthetic-work
BME_SYNTHETIC_DIR=/tmp/bme-synthetic-work ./run-dev.sh
```

The launch script uses the ignored project virtual environment when present. Open the loopback address it prints and enter the terminal access code. Existing record workflows remain available without the optional packages; geographic operations require them. No global Python installation is changed.

## Try a synthetic boundary

Create and select an invented investigation. In **Geographic workspace**, provide a source/title, justification, region, positional uncertainty, and one WGS84 GeoJSON Polygon or MultiPolygon. You can paste the JSON or choose a local synthetic `.geojson` file under 60 KiB. A single GeoJSON Feature is accepted. This small fixture is an invented rectangle used only to exercise the UI:

```json
{"type":"Polygon","coordinates":[[[-105.05,39.70],[-105.00,39.70],[-105.00,39.74],[-105.05,39.74],[-105.05,39.70]]]}
```

Choose **CONUS · EPSG:5070** for that fixture, set uncertainty to 100 m, and add the boundary. Select its version, leave the cell side length at 1 km and outside-region reserve at 0.10, then create a grid. The local map shows the boundary and, when zoomed close enough, clipped cells. Click a visible cell to see its stable grid-local ID, geographic centroid, nominal and effective area, initial prior, reserve, and status. Pan by dragging; use the buttons or mouse wheel to zoom. The overlay is an **uncalibrated area-weighted initial prior**, not an evidence score or posterior probability.

The selected region chooses an equal-area projected CRS: [EPSG:5070 for CONUS](https://epsg.io/5070) or [EPSG:3338 for Alaska](https://epsg.io/3338). The guard boxes are coarse input checks, not state boundaries. A single boundary remains within one region; a **combined model** can include one primary boundary from each region. A new boundary or model creates another immutable version; older grids and models keep their selected input IDs and engine version. A changed geographic engine version stops silent recalculation until reviewed.

For a grid with outside reserve `r`, each eligible cell starts with `(1-r) × clipped_cell_area / projected_boundary_area`. The outside bucket has mass `r`. Partial boundary cells receive only their effective area; every cell with positive area has positive prior mass. There is no Bayesian evidence update, calibrated containment probability, candidate ranking, or hard exclusion yet.

## Combine regions, exclusions, and local context

Create a CONUS boundary and an Alaska boundary. Open **Combined regional model**, select one primary boundary in each region, optionally select up to eight exclusion boundaries in the matching region (Ctrl-click for several), set conditional weights that add to 1, and choose a resolution and outside reserve. If only one region is selected, the UI sets its weight to 1. A model version is immutable. Choose the model and switch **Model region** to inspect each projection. The summary shows each region's total initial mass and eligible area plus the outside mass. A cell's mass is `(1-r) × region_weight × clipped_eligible_cell_area / eligible_region_area`. Exclusions subtract before normalization; they are explicit assumptions, not reviewed evidence or proof that an area is impossible.

Use **Offline reference layer** to paste or choose a synthetic WGS84 GeoJSON LineString, MultiLineString, Polygon, MultiPolygon, or FeatureCollection of up to 100 such features. It appears only over the matching region. This user-supplied linework or outline is local context, not an authoritative terrain, land-access, or administrative basemap. To make a polygon from the map, select a grid or model region, enter a drawing title and justification, click **Draw boundary**, click at least three vertices, and choose **Save drawing**. The resulting boundary version can be selected as a primary or exclusion in a new model.

**Import a synthetic GeoPackage** accepts a local file up to 2 MiB with one selected feature table (or one table total), at most 100 two-dimensional features, and CRS EPSG:4326, 5070, or 3338. Choose **Boundary** for polygon features or **Offline reference layer** for polygon/line features. The importer reads the uploaded bytes in memory, extracts validated geometry, and records the source file's SHA-256 digest, source format, and table name. It does not preserve the original `.gpkg` bytes; keep the original separately if provenance requires it. Unsupported CRSs, complex packages, and larger datasets need a future bounded import workflow.

Cells are computed on demand from stable projected-meter lattices. A viewport request is limited to 400 candidate squares. Large boundaries do not produce millions of database rows; zoom in to inspect cells. The map has no bundled basemap, terrain, administrative boundary, land ownership, or imagery. Geographic evidence annotations and posterior updates remain in [the plan](GEO_PLAN.md).

## Verification

```bash
.venv/bin/python -m unittest discover -s tests -v
/usr/bin/tsc -p frontend/tsconfig.json --noEmit
npm run test:browser
.venv/bin/python scripts/measure_geographic_window.py
.venv/bin/python scripts/measure_broad_geography.py
```

The tests and benchmark use new temporary synthetic directories. Browser setup is in [DEVELOPMENT.md](DEVELOPMENT.md). The geographic packages are pinned in `requirements-geo.txt`; their numerical output is tied to the recorded pyproj, PROJ, Shapely, and GEOS versions. PROJ network access is disabled at runtime. See [SECURITY.md](SECURITY.md) before considering any future real-data workflow.
