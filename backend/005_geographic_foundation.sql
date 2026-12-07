BEGIN;
CREATE TABLE investigation_boundaries (
  id TEXT PRIMARY KEY,
  investigation_id TEXT NOT NULL REFERENCES investigations(id),
  version INTEGER NOT NULL,
  region TEXT NOT NULL CHECK(region IN ('conus','alaska')),
  crs TEXT NOT NULL,
  geometry_json TEXT NOT NULL,
  source_label TEXT NOT NULL,
  justification TEXT NOT NULL,
  uncertainty_m REAL NOT NULL CHECK(uncertainty_m >= 0),
  projected_area_m2 REAL NOT NULL CHECK(projected_area_m2 > 0),
  engine_version TEXT NOT NULL,
  created_at INTEGER NOT NULL,
  UNIQUE(investigation_id,id),
  UNIQUE(investigation_id,version)
);
CREATE INDEX idx_boundaries_inv ON investigation_boundaries(investigation_id,version DESC);
CREATE TABLE geographic_grids (
  id TEXT PRIMARY KEY,
  investigation_id TEXT NOT NULL REFERENCES investigations(id),
  boundary_id TEXT NOT NULL,
  resolution_m INTEGER NOT NULL CHECK(resolution_m IN (20,100,250,1000,10000)),
  outside_reserve REAL NOT NULL CHECK(outside_reserve >= 0 AND outside_reserve < 1),
  engine_version TEXT NOT NULL,
  created_at INTEGER NOT NULL,
  UNIQUE(investigation_id,id),
  FOREIGN KEY(investigation_id,boundary_id) REFERENCES investigation_boundaries(investigation_id,id)
);
CREATE INDEX idx_grids_inv ON geographic_grids(investigation_id,created_at DESC);
PRAGMA user_version=5;
COMMIT;
