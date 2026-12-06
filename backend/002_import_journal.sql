BEGIN;
CREATE TABLE asset_imports (
  id TEXT PRIMARY KEY,
  investigation_id TEXT NOT NULL,
  source_id TEXT NOT NULL,
  original_filename TEXT NOT NULL,
  mime_type TEXT NOT NULL,
  size INTEGER NOT NULL CHECK(size > 0),
  sha256 TEXT,
  created_at INTEGER NOT NULL,
  FOREIGN KEY(investigation_id,source_id) REFERENCES sources(investigation_id,id)
);
CREATE INDEX idx_asset_imports_inv ON asset_imports(investigation_id);
PRAGMA user_version=2;
COMMIT;
