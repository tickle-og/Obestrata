BEGIN;
CREATE TABLE audit_events (
  id TEXT PRIMARY KEY,
  investigation_id TEXT NOT NULL REFERENCES investigations(id),
  action TEXT NOT NULL,
  entity_type TEXT NOT NULL,
  entity_id TEXT NOT NULL,
  created_at INTEGER NOT NULL
);
CREATE INDEX idx_audit_events_inv ON audit_events(investigation_id, created_at DESC);
CREATE TRIGGER audit_events_no_update BEFORE UPDATE ON audit_events
BEGIN SELECT RAISE(ABORT, 'audit events are append only'); END;
CREATE TRIGGER audit_events_no_delete BEFORE DELETE ON audit_events
BEGIN SELECT RAISE(ABORT, 'audit events are append only'); END;
CREATE TABLE storage_reviews (
  id TEXT PRIMARY KEY,
  investigation_id TEXT NOT NULL REFERENCES investigations(id),
  import_id TEXT NOT NULL,
  decision TEXT NOT NULL CHECK(decision IN ('investigate','reimport','retain')),
  note TEXT NOT NULL,
  created_at INTEGER NOT NULL
);
CREATE INDEX idx_storage_reviews_import ON storage_reviews(investigation_id, import_id, created_at DESC);
CREATE TRIGGER storage_reviews_no_update BEFORE UPDATE ON storage_reviews
BEGIN SELECT RAISE(ABORT, 'storage reviews are append only'); END;
CREATE TRIGGER storage_reviews_no_delete BEFORE DELETE ON storage_reviews
BEGIN SELECT RAISE(ABORT, 'storage reviews are append only'); END;
PRAGMA user_version=3;
COMMIT;
