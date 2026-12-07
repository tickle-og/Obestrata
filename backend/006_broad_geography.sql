BEGIN;
ALTER TABLE investigation_boundaries ADD COLUMN source_format TEXT NOT NULL DEFAULT 'geojson';
ALTER TABLE investigation_boundaries ADD COLUMN source_sha256 TEXT;
ALTER TABLE investigation_boundaries ADD COLUMN source_table TEXT;
CREATE TABLE geographic_models (
  id TEXT PRIMARY KEY,
  investigation_id TEXT NOT NULL REFERENCES investigations(id),
  version INTEGER NOT NULL,
  resolution_m INTEGER NOT NULL CHECK(resolution_m IN (20,100,250,1000,10000,25000,50000)),
  outside_reserve REAL NOT NULL CHECK(outside_reserve >= 0 AND outside_reserve < 1),
  source_label TEXT NOT NULL,
  justification TEXT NOT NULL,
  engine_version TEXT NOT NULL,
  created_at INTEGER NOT NULL,
  UNIQUE(investigation_id,id),
  UNIQUE(investigation_id,version)
);
CREATE INDEX idx_geographic_models_inv ON geographic_models(investigation_id,version DESC);
CREATE TABLE geographic_model_regions (
  model_id TEXT NOT NULL,
  investigation_id TEXT NOT NULL,
  region TEXT NOT NULL CHECK(region IN ('conus','alaska')),
  boundary_id TEXT NOT NULL,
  weight REAL NOT NULL CHECK(weight > 0 AND weight <= 1),
  eligible_area_m2 REAL NOT NULL CHECK(eligible_area_m2 > 0),
  PRIMARY KEY(model_id,region),
  FOREIGN KEY(investigation_id,model_id) REFERENCES geographic_models(investigation_id,id),
  FOREIGN KEY(investigation_id,boundary_id) REFERENCES investigation_boundaries(investigation_id,id)
);
CREATE TABLE geographic_model_exclusions (
  model_id TEXT NOT NULL,
  investigation_id TEXT NOT NULL,
  region TEXT NOT NULL,
  boundary_id TEXT NOT NULL,
  PRIMARY KEY(model_id,region,boundary_id),
  FOREIGN KEY(model_id,region) REFERENCES geographic_model_regions(model_id,region),
  FOREIGN KEY(investigation_id,boundary_id) REFERENCES investigation_boundaries(investigation_id,id)
);
CREATE TABLE geographic_reference_layers (
  id TEXT PRIMARY KEY,
  investigation_id TEXT NOT NULL REFERENCES investigations(id),
  region TEXT NOT NULL CHECK(region IN ('conus','alaska')),
  geometry_json TEXT NOT NULL,
  source_label TEXT NOT NULL,
  source_format TEXT NOT NULL CHECK(source_format IN ('geojson','geopackage')),
  source_sha256 TEXT,
  source_table TEXT,
  engine_version TEXT NOT NULL,
  created_at INTEGER NOT NULL,
  UNIQUE(investigation_id,id)
);
CREATE INDEX idx_geographic_layers_inv ON geographic_reference_layers(investigation_id,created_at DESC);
PRAGMA user_version=6;
COMMIT;
