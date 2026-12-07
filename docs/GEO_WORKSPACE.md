# Synthetic geographic workspace — first foundation slice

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

The selected region chooses an equal-area projected CRS: [EPSG:5070 for CONUS](https://epsg.io/5070) or [EPSG:3338 for Alaska](https://epsg.io/3338). The guard boxes are coarse input checks, not state boundaries. A single version cannot span both regions in this slice. A new boundary creates another immutable version; old grids retain their original boundary and engine version. A changed geographic engine version stops silent recalculation until reviewed.

For a grid with outside reserve `r`, each eligible cell starts with `(1-r) × clipped_cell_area / projected_boundary_area`. The outside bucket has mass `r`. Partial boundary cells receive only their effective area; every cell with positive area has positive prior mass. There is no Bayesian evidence update, calibrated containment probability, candidate ranking, or hard exclusion yet.

Cells are computed on demand from a stable projected-meter lattice. A viewport request is limited to 400 candidate squares. Large boundaries do not produce millions of database rows; zoom in to inspect cells. The map has no basemap, terrain, administrative boundary, land ownership, or imagery layer. Geographic concepts such as state selection, GeoPackage import, user drawing, multi-CRS aggregation, annotations, and independent hypothesis distributions remain in [the plan](GEO_PLAN.md).

## Verification

```bash
.venv/bin/python -m unittest discover -s tests -v
/usr/bin/tsc -p frontend/tsconfig.json --noEmit
npm run test:browser
.venv/bin/python scripts/measure_geographic_window.py
```

The tests and benchmark use new temporary synthetic directories. Browser setup is in [DEVELOPMENT.md](DEVELOPMENT.md). The geographic packages are pinned in `requirements-geo.txt`; their numerical output is tied to the recorded pyproj, PROJ, Shapely, and GEOS versions. PROJ network access is disabled at runtime. See [SECURITY.md](SECURITY.md) before considering any future real-data workflow.
