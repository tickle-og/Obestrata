# Geographic implementation plan

## Repository fit

The existing Python/SQLite service and TypeScript UI already provide isolated investigation workspaces, source and original-asset provenance, hypothesis links, append-only audit and record history, import recovery, local access control, and synthetic backup/restore. Hypotheses are not spatial. Before G1a, there was no boundary, CRS, grid, map, geographic evidence assessment, probability model, GIS dataset, imagery processing, job scheduler, or agent integration. Browser tests covered the record workflow, and the runtime had no GIS dependency.

The first geographic step extends the same investigation ID and audit system. It adds a small optional local projection/geometry dependency group rather than replacing the server with FastAPI or the UI with SvelteKit. It uses no external map tiles, styles, fonts, imagery, model calls, or telemetry. The existing synthetic-only gate remains. The app will not use the private research directory or the actual treasure-hunt map during development.

## Milestones and independent checks

| Step | Deliverable | Completion check |
|---|---|---|
| G1a: geographic foundation | Immutable synthetic WGS84 Polygon/MultiPolygon boundaries with provenance; EPSG:5070 or EPSG:3338 projection; virtual 1 km cells; area-weighted nonzero prior and explicit outside reserve; local boundary/grid viewer and cell inspector | Invalid and out-of-area geometries rejected; partial-cell and total-mass math tested; no bulk cell rows; browser map stays on loopback; memory and viewport response bounded |
| G1b: broad geographic foundation | Multi-CRS combined investigation, alternative and inclusion/exclusion boundaries, regional summaries and more grid levels, GeoPackage import, drawing, offline basemap | Synthetic CONUS-plus-Alaska boundary and large-area benchmark; aggregation preserves mass; projection uncertainty documented |
| G2: geographic evidence | Versioned annotations, region and hypothesis links, proposed constraints, review and reversible exclusion | Geometry survives grid changes; attribution and correlation recorded; unreviewed claims cannot exclude cells |
| G3: statistical model | Versioned reversible Bayesian operations, outside mass, competing models and sensitivity analysis | Independent numeric expectations; duplicate/correlated clue controls; no heuristic shown as calibrated probability |
| G4: GIS and imagery | Local dataset registry, reproducible spatial query jobs, georeferencing and windowed imagery processing | Source/version/provenance checks, bounded resource tests, offline operation |
| G5: orchestration | Persistent bounded job queue, permissions and zero-default external budget, proposals requiring review | Restart recovery, pause/resume, no unauthorized network or cost |

G1a, G1b, G2, and G3 are implemented with synthetic fixtures; see [project status](PROJECT_STATUS.md), [probability comparisons](PROBABILITY_ENGINE.md), and [performance](PERFORMANCE.md). G4, local GIS and imagery, is next. The real-data gate remains a separate prerequisite for any confidential research.

## G3 implementation

The local probability engine stores immutable comparison snapshots over a saved geographic model. Up to four ideas have explicit starting shares and distinct distributions across modeled parts and outside. Up to six evidence updates multiply bounded likelihood factors inside a current accepted, evidence-linked polygon or in the outside bucket. The geometry is partitioned to integrate overlapping factors without materializing all map cells. Each result is normalized over ideas and locations. New versions can add or remove updates or revise starting shares; leave-one-out sensitivity recalculates alternatives. Duplicate evidence, sources, and dependency groups are rejected within a snapshot. See [probability comparisons](PROBABILITY_ENGINE.md) for the math, workflow, benchmark, and limits.

## G2 implementation

A map note has a stable ID and append-only revisions. Each revision records a bounded WGS84 point, line, or polygon; region; source; optional evidence and hypothesis links; a note about possible dependence on other sources or notes; observation, claim, contradiction, or unknown type; and a proposed effect. Evidence must belong to the selected source and investigation. The current revision alone is presented for review. Revising it resets the visible state to unreviewed without erasing prior decisions. Reviews are append-only accept, reject, or withdraw decisions with a required note, and audit entries record each action.

Unknown or conflicting information cannot propose an exclusion. An exclusion proposal must be a polygon and must be accepted before it can be promoted to a selectable boundary version. Promotion only makes the shape available: it does not change an existing grid or model. A user must explicitly select it when creating a new immutable model version. Withdrawal prevents that promoted boundary from being selected for another new model; historical models preserve their original inputs and can be inspected. Source and evidence deletion is blocked while map-note revisions still refer to them. This separates missing information, contradictory information, and deliberate exclusions.

This is a human decision workflow, not a calibrated spatial likelihood model. It does not infer reliability, independence, correlation, or containment probability from map notes. Existing manually created boundaries remain explicit user assumptions; the review gate applies to map-note proposals. The local access code identifies no individual reviewer, so separate reviewer identity and roles remain future work.

## G1b implementation

An immutable combined model selects one primary boundary in each included region, zero to eight exclusion boundary versions per region, a conditional weight for each region, a cell resolution, and one outside-region reserve. The region weights must sum to one. A cell's initial mass is `(1 − outside_reserve) × region_weight × clipped_eligible_cell_area / eligible_region_area`. Exclusions subtract geometry before area and cells are calculated. Each region retains its own projection; geographic probability mass is combined as dimensionless weights rather than by mixing projected coordinates. Regional summaries expose the selected boundary, eligible area, region mass, and an upper bound on virtual candidate cells. No bulk grid table is created.

Locally supplied synthetic GeoJSON or GeoPackage vector features can become a boundary or an offline reference layer. Reference layers are user-provided context geometry, not bundled authoritative basemap data. The GeoPackage path reads a maximum 2 MiB, one 2D feature table, and at most 100 polygon or line features; it accepts EPSG:4326, 5070, and 3338 and stores extracted WGS84 geometry plus a SHA-256 digest of the supplied file. The original GeoPackage bytes are not retained by this importer. Map drawing creates a new immutable boundary version from projected clicks in the selected region. These inputs remain subject to the synthetic-only privacy gate.

Projection uncertainty remains tied to the chosen CRS, source accuracy, and straight-line treatment of input polygon segments. The numeric region weights and exclusions are explicit user assumptions, not calibrated evidence or verified absence. The local reference layer has no terrain, ownership, or ground-access authority. Complex GeoPackages, large vector datasets, imagery, tiled basemaps, and spatial evidence updates are outside G1b.

## G1a design limits

Boundary input is synthetic GeoJSON geometry or a single GeoJSON Feature in longitude/latitude (EPSG:4326). CONUS and Alaska grids use separate equal-area projected CRSs: [EPSG:5070](https://epsg.io/5070) and [EPSG:3338](https://epsg.io/3338). A boundary must fit the chosen region's geographic guard box; a single boundary spanning both is deferred to G1b. User-supplied source, justification, positional uncertainty, CRS, geometry, creation time, and version remain in SQLite outside Git. A new boundary is an alternative version; existing boundaries are not silently rewritten.

Grid cells are computed from a stable projected-meter lattice on demand. No row is allocated for every 1 km cell in a western-US-scale boundary. A bounded viewport API computes only cells intersecting the requested window. The prior for an eligible cell is `(1 - outside_reserve) × cell_boundary_intersection_area / boundary_area`; the outside reserve remains a separate probability bucket. The initial prior is a model assumption, not a calibrated containment estimate. The local viewer has no terrain or basemap in G1a and cannot support geographic screening or candidate-location claims.

The Python package group is pinned in `requirements-geo.txt` and installed only in the ignored project virtual environment. [pyproj Transformer](https://pyproj4.github.io/pyproj/stable/api/transformer.html) handles CRS operations with longitude/latitude axis order fixed; [Shapely](https://shapely.readthedocs.io/en/stable/manual.html) validates and intersects geometry. PROJ network access is disabled. Package downloads are setup operations, not runtime map requests. Keep core record tests working without the optional packages; run geographic tests with `.venv/bin/python`.
