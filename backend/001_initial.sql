BEGIN;
CREATE TABLE investigations (
  id TEXT PRIMARY KEY, title TEXT NOT NULL, objective TEXT NOT NULL, created_at INTEGER NOT NULL
);
CREATE TABLE sources (
  id TEXT PRIMARY KEY, investigation_id TEXT NOT NULL REFERENCES investigations(id),
  title TEXT NOT NULL, creator TEXT NOT NULL, locator TEXT NOT NULL,
  acquisition_method TEXT NOT NULL, created_at INTEGER NOT NULL,
  UNIQUE(investigation_id,id)
);
CREATE TABLE assets (
  id TEXT PRIMARY KEY, investigation_id TEXT NOT NULL, source_id TEXT NOT NULL,
  original_filename TEXT NOT NULL, mime_type TEXT NOT NULL, size INTEGER NOT NULL,
  sha256 TEXT NOT NULL, role TEXT NOT NULL CHECK(role='original'), created_at INTEGER NOT NULL,
  UNIQUE(investigation_id,id),
  FOREIGN KEY(investigation_id,source_id) REFERENCES sources(investigation_id,id)
);
CREATE TABLE evidence (
  id TEXT PRIMARY KEY, investigation_id TEXT NOT NULL, source_id TEXT NOT NULL,
  asset_id TEXT NOT NULL, title TEXT NOT NULL,
  classification TEXT NOT NULL CHECK(classification IN ('public','internal','confidential','restricted','synthetic')),
  kind TEXT NOT NULL CHECK(kind IN ('fact','observation','inference','speculation','contradiction','unknown','disproven')),
  provenance_note TEXT NOT NULL, created_at INTEGER NOT NULL,
  UNIQUE(investigation_id,id),
  FOREIGN KEY(investigation_id,source_id) REFERENCES sources(investigation_id,id),
  FOREIGN KEY(investigation_id,asset_id) REFERENCES assets(investigation_id,id)
);
CREATE TABLE hypotheses (
  id TEXT PRIMARY KEY, investigation_id TEXT NOT NULL REFERENCES investigations(id),
  statement TEXT NOT NULL, test_criteria TEXT NOT NULL, created_at INTEGER NOT NULL,
  UNIQUE(investigation_id,id)
);
CREATE TABLE evidence_hypotheses (
  id TEXT PRIMARY KEY, investigation_id TEXT NOT NULL,
  evidence_id TEXT NOT NULL, hypothesis_id TEXT NOT NULL,
  relation TEXT NOT NULL CHECK(relation IN ('supports','contradicts')),
  created_at INTEGER NOT NULL,
  UNIQUE(investigation_id,evidence_id,hypothesis_id),
  FOREIGN KEY(investigation_id,evidence_id) REFERENCES evidence(investigation_id,id),
  FOREIGN KEY(investigation_id,hypothesis_id) REFERENCES hypotheses(investigation_id,id)
);
CREATE INDEX idx_sources_inv ON sources(investigation_id);
CREATE INDEX idx_assets_inv ON assets(investigation_id);
CREATE INDEX idx_evidence_inv ON evidence(investigation_id);
CREATE INDEX idx_hypotheses_inv ON hypotheses(investigation_id);
PRAGMA user_version=1;
COMMIT;
