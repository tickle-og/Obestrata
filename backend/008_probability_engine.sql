BEGIN;
CREATE TABLE probability_models (
  id TEXT PRIMARY KEY,
  investigation_id TEXT NOT NULL REFERENCES investigations(id),
  version INTEGER NOT NULL CHECK(version > 0),
  parent_id TEXT,
  geographic_model_id TEXT NOT NULL,
  title TEXT NOT NULL,
  reason TEXT NOT NULL,
  engine_version TEXT NOT NULL,
  created_at INTEGER NOT NULL,
  UNIQUE(investigation_id,id),
  UNIQUE(investigation_id,version),
  FOREIGN KEY(investigation_id,parent_id) REFERENCES probability_models(investigation_id,id),
  FOREIGN KEY(investigation_id,geographic_model_id) REFERENCES geographic_models(investigation_id,id)
);
CREATE INDEX idx_probability_models_inv ON probability_models(investigation_id,version DESC);
CREATE TABLE probability_scenarios (
  model_id TEXT NOT NULL,
  investigation_id TEXT NOT NULL,
  hypothesis_id TEXT NOT NULL,
  prior_weight REAL NOT NULL CHECK(prior_weight > 0 AND prior_weight <= 1),
  location_priors_json TEXT NOT NULL,
  PRIMARY KEY(model_id,hypothesis_id),
  FOREIGN KEY(investigation_id,model_id) REFERENCES probability_models(investigation_id,id),
  FOREIGN KEY(investigation_id,hypothesis_id) REFERENCES hypotheses(investigation_id,id)
);
CREATE TABLE probability_updates (
  id TEXT PRIMARY KEY,
  model_id TEXT NOT NULL,
  investigation_id TEXT NOT NULL,
  evidence_id TEXT NOT NULL,
  source_id TEXT NOT NULL,
  target TEXT NOT NULL CHECK(target IN ('area','outside')),
  annotation_revision_id TEXT,
  dependency_group TEXT NOT NULL,
  independence_note TEXT NOT NULL,
  likelihoods_json TEXT NOT NULL,
  created_at INTEGER NOT NULL,
  UNIQUE(model_id,evidence_id),
  UNIQUE(model_id,source_id),
  UNIQUE(model_id,dependency_group),
  FOREIGN KEY(investigation_id,model_id) REFERENCES probability_models(investigation_id,id),
  FOREIGN KEY(investigation_id,evidence_id) REFERENCES evidence(investigation_id,id),
  FOREIGN KEY(investigation_id,source_id) REFERENCES sources(investigation_id,id),
  FOREIGN KEY(annotation_revision_id) REFERENCES geographic_annotation_revisions(id),
  CHECK((target='area' AND annotation_revision_id IS NOT NULL) OR
        (target='outside' AND annotation_revision_id IS NULL))
);
CREATE INDEX idx_probability_updates_model ON probability_updates(model_id);
PRAGMA user_version=8;
COMMIT;
