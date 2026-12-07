BEGIN;
CREATE TABLE geographic_annotations (
  id TEXT PRIMARY KEY,
  investigation_id TEXT NOT NULL REFERENCES investigations(id),
  created_at INTEGER NOT NULL,
  UNIQUE(investigation_id,id)
);
CREATE TABLE geographic_annotation_revisions (
  id TEXT PRIMARY KEY,
  investigation_id TEXT NOT NULL,
  annotation_id TEXT NOT NULL,
  version INTEGER NOT NULL CHECK(version > 0),
  region TEXT NOT NULL CHECK(region IN ('conus','alaska')),
  title TEXT NOT NULL,
  note TEXT NOT NULL,
  kind TEXT NOT NULL CHECK(kind IN ('observation','claim','contradiction','unknown')),
  proposed_effect TEXT NOT NULL CHECK(proposed_effect IN ('none','exclude')),
  geometry_json TEXT NOT NULL,
  correlation_note TEXT NOT NULL,
  source_id TEXT NOT NULL,
  evidence_id TEXT,
  hypothesis_id TEXT,
  engine_version TEXT NOT NULL,
  created_at INTEGER NOT NULL,
  UNIQUE(investigation_id,annotation_id,version),
  FOREIGN KEY(investigation_id,annotation_id) REFERENCES geographic_annotations(investigation_id,id),
  FOREIGN KEY(investigation_id,source_id) REFERENCES sources(investigation_id,id),
  FOREIGN KEY(investigation_id,evidence_id) REFERENCES evidence(investigation_id,id),
  FOREIGN KEY(investigation_id,hypothesis_id) REFERENCES hypotheses(investigation_id,id)
);
CREATE INDEX idx_annotation_revisions_inv ON geographic_annotation_revisions(investigation_id,annotation_id,version DESC);
CREATE TABLE geographic_annotation_reviews (
  id TEXT PRIMARY KEY,
  investigation_id TEXT NOT NULL,
  revision_id TEXT NOT NULL REFERENCES geographic_annotation_revisions(id),
  decision TEXT NOT NULL CHECK(decision IN ('accept','reject','withdraw')),
  note TEXT NOT NULL,
  created_at INTEGER NOT NULL
);
CREATE INDEX idx_annotation_reviews_revision ON geographic_annotation_reviews(revision_id,created_at DESC);
ALTER TABLE investigation_boundaries ADD COLUMN annotation_revision_id TEXT REFERENCES geographic_annotation_revisions(id);
PRAGMA user_version=7;
COMMIT;
