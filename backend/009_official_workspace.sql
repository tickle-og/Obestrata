BEGIN IMMEDIATE;

CREATE TABLE official_source_context (
  investigation_id TEXT NOT NULL,
  source_id TEXT NOT NULL,
  trust TEXT NOT NULL CHECK(trust IN ('official_site','book_series','creator','community','mine')),
  edition TEXT NOT NULL,
  linked_from TEXT,
  link_note TEXT NOT NULL,
  PRIMARY KEY(investigation_id,source_id),
  FOREIGN KEY(investigation_id,source_id) REFERENCES sources(investigation_id,id) ON DELETE CASCADE,
  FOREIGN KEY(investigation_id,linked_from) REFERENCES official_captures(investigation_id,id)
);
CREATE TABLE official_captures (
  id TEXT PRIMARY KEY,
  investigation_id TEXT NOT NULL,
  source_id TEXT NOT NULL,
  asset_id TEXT NOT NULL,
  series TEXT NOT NULL,
  edition TEXT NOT NULL,
  source_date TEXT NOT NULL,
  trust TEXT NOT NULL CHECK(trust IN ('official_site','book_series','creator','community','mine')),
  linked_from TEXT,
  link_note TEXT NOT NULL,
  created_at INTEGER NOT NULL,
  UNIQUE(investigation_id,id),
  UNIQUE(investigation_id,asset_id),
  FOREIGN KEY(investigation_id,source_id) REFERENCES sources(investigation_id,id),
  FOREIGN KEY(investigation_id,asset_id) REFERENCES assets(investigation_id,id),
  FOREIGN KEY(investigation_id,linked_from) REFERENCES official_captures(investigation_id,id)
);
CREATE INDEX official_capture_source ON official_captures(investigation_id,source_id,edition,series);

CREATE TABLE official_facts (
  id TEXT PRIMARY KEY,
  investigation_id TEXT NOT NULL REFERENCES investigations(id),
  source_id TEXT,
  capture_id TEXT,
  title TEXT NOT NULL,
  statement TEXT NOT NULL,
  excerpt TEXT NOT NULL,
  locator TEXT NOT NULL,
  source_date TEXT NOT NULL,
  category TEXT NOT NULL CHECK(category IN ('statement','edition','erratum','checkpoint','solved')),
  published INTEGER NOT NULL CHECK(published IN (0,1)),
  created_at INTEGER NOT NULL,
  UNIQUE(investigation_id,id),
  FOREIGN KEY(investigation_id,source_id) REFERENCES sources(investigation_id,id),
  FOREIGN KEY(investigation_id,capture_id) REFERENCES official_captures(investigation_id,id)
);

CREATE TABLE official_clues (
  id TEXT PRIMARY KEY,
  investigation_id TEXT NOT NULL REFERENCES investigations(id),
  title TEXT NOT NULL,
  prompt TEXT NOT NULL,
  solved_fact_id TEXT,
  created_at INTEGER NOT NULL,
  UNIQUE(investigation_id,id),
  FOREIGN KEY(investigation_id,solved_fact_id) REFERENCES official_facts(investigation_id,id)
);
CREATE TABLE official_ideas (
  investigation_id TEXT NOT NULL,
  idea_id TEXT NOT NULL,
  clue_id TEXT,
  capture_id TEXT,
  excerpt TEXT NOT NULL,
  checkpoint_fact_id TEXT,
  checkpoint_reason TEXT NOT NULL,
  PRIMARY KEY(investigation_id,idea_id),
  FOREIGN KEY(investigation_id,idea_id) REFERENCES hypotheses(investigation_id,id) ON DELETE CASCADE,
  FOREIGN KEY(investigation_id,clue_id) REFERENCES official_clues(investigation_id,id),
  FOREIGN KEY(investigation_id,capture_id) REFERENCES official_captures(investigation_id,id),
  FOREIGN KEY(investigation_id,checkpoint_fact_id) REFERENCES official_facts(investigation_id,id)
);
CREATE TABLE official_fact_links (
  investigation_id TEXT NOT NULL,
  idea_id TEXT NOT NULL,
  fact_id TEXT NOT NULL,
  relation TEXT NOT NULL CHECK(relation IN ('supports','challenges')),
  created_at INTEGER NOT NULL,
  PRIMARY KEY(investigation_id,idea_id,fact_id),
  FOREIGN KEY(investigation_id,idea_id) REFERENCES hypotheses(investigation_id,id),
  FOREIGN KEY(investigation_id,fact_id) REFERENCES official_facts(investigation_id,id)
);

CREATE TABLE official_places (
  id TEXT PRIMARY KEY,
  investigation_id TEXT NOT NULL REFERENCES investigations(id),
  capture_id TEXT,
  excerpt TEXT NOT NULL,
  title TEXT NOT NULL,
  region TEXT NOT NULL,
  geometry_json TEXT,
  created_at INTEGER NOT NULL,
  UNIQUE(investigation_id,id),
  FOREIGN KEY(investigation_id,capture_id) REFERENCES official_captures(investigation_id,id)
);
CREATE TABLE official_place_ideas (
  investigation_id TEXT NOT NULL,
  place_id TEXT NOT NULL,
  idea_id TEXT NOT NULL,
  PRIMARY KEY(investigation_id,place_id,idea_id),
  FOREIGN KEY(investigation_id,place_id) REFERENCES official_places(investigation_id,id),
  FOREIGN KEY(investigation_id,idea_id) REFERENCES hypotheses(investigation_id,id)
);
CREATE TABLE official_rules (
  id TEXT PRIMARY KEY,
  investigation_id TEXT NOT NULL,
  fact_id TEXT NOT NULL,
  title TEXT NOT NULL,
  kind TEXT NOT NULL CHECK(kind IN ('map','exclude','ownership','access','structure','route','distance')),
  region TEXT NOT NULL CHECK(region IN ('conus','alaska')),
  geometry_json TEXT,
  created_at INTEGER NOT NULL,
  UNIQUE(investigation_id,id),
  FOREIGN KEY(investigation_id,fact_id) REFERENCES official_facts(investigation_id,id)
);
CREATE TABLE official_rule_activations (
  id TEXT PRIMARY KEY,
  investigation_id TEXT NOT NULL,
  rule_id TEXT NOT NULL UNIQUE,
  note TEXT NOT NULL,
  changes_json TEXT NOT NULL,
  created_at INTEGER NOT NULL,
  FOREIGN KEY(investigation_id,rule_id) REFERENCES official_rules(investigation_id,id)
);
CREATE INDEX official_rules_scope ON official_rules(investigation_id,kind,region);
CREATE TABLE official_assessments (
  id TEXT PRIMARY KEY,
  investigation_id TEXT NOT NULL,
  place_id TEXT NOT NULL,
  rule_id TEXT,
  source_id TEXT NOT NULL,
  kind TEXT NOT NULL CHECK(kind IN ('ownership','access','structure','route','distance')),
  status TEXT NOT NULL CHECK(status IN ('pass','fail','unknown')),
  note TEXT NOT NULL,
  checked_on TEXT NOT NULL,
  place_geometry_json TEXT,
  created_at INTEGER NOT NULL,
  FOREIGN KEY(investigation_id,place_id) REFERENCES official_places(investigation_id,id),
  FOREIGN KEY(investigation_id,rule_id) REFERENCES official_rules(investigation_id,id),
  FOREIGN KEY(investigation_id,source_id) REFERENCES sources(investigation_id,id)
);
CREATE INDEX official_assessment_place ON official_assessments(investigation_id,place_id,kind);
CREATE TABLE official_visits (
  id TEXT PRIMARY KEY,
  investigation_id TEXT NOT NULL,
  place_id TEXT NOT NULL,
  asset_id TEXT,
  visited_on TEXT NOT NULL,
  route TEXT NOT NULL,
  coverage TEXT NOT NULL,
  conditions TEXT NOT NULL,
  outcome TEXT NOT NULL CHECK(outcome IN ('nothing_found','observation','ended_early')),
  checklist_json TEXT NOT NULL,
  track_json TEXT,
  created_at INTEGER NOT NULL,
  FOREIGN KEY(investigation_id,place_id) REFERENCES official_places(investigation_id,id),
  FOREIGN KEY(investigation_id,asset_id) REFERENCES assets(investigation_id,id)
);
CREATE INDEX official_visit_place ON official_visits(investigation_id,place_id);
CREATE INDEX official_fact_source ON official_facts(investigation_id,source_id);

CREATE TRIGGER official_capture_keep BEFORE UPDATE ON official_captures
BEGIN SELECT RAISE(ABORT, 'Captures are immutable'); END;
CREATE TRIGGER official_capture_no_delete BEFORE DELETE ON official_captures
BEGIN SELECT RAISE(ABORT, 'Captures are immutable'); END;
CREATE TRIGGER official_fact_keep BEFORE UPDATE ON official_facts WHEN OLD.published=1
BEGIN SELECT RAISE(ABORT, 'Published facts are immutable'); END;
CREATE TRIGGER official_fact_no_delete BEFORE DELETE ON official_facts WHEN OLD.published=1
BEGIN SELECT RAISE(ABORT, 'Published facts are immutable'); END;
CREATE TRIGGER official_rule_keep BEFORE UPDATE ON official_rules
BEGIN SELECT RAISE(ABORT, 'Rules are immutable'); END;
CREATE TRIGGER official_rule_no_delete BEFORE DELETE ON official_rules
BEGIN SELECT RAISE(ABORT, 'Rules are immutable'); END;
CREATE TRIGGER official_activation_keep BEFORE UPDATE ON official_rule_activations
BEGIN SELECT RAISE(ABORT, 'Rule reviews are immutable'); END;
CREATE TRIGGER official_activation_no_delete BEFORE DELETE ON official_rule_activations
BEGIN SELECT RAISE(ABORT, 'Rule reviews are immutable'); END;
CREATE TRIGGER official_assessment_keep BEFORE UPDATE ON official_assessments
BEGIN SELECT RAISE(ABORT, 'Assessments are immutable'); END;
CREATE TRIGGER official_assessment_no_delete BEFORE DELETE ON official_assessments
BEGIN SELECT RAISE(ABORT, 'Assessments are immutable'); END;
CREATE TRIGGER official_visit_keep BEFORE UPDATE ON official_visits
BEGIN SELECT RAISE(ABORT, 'Visits are immutable'); END;
CREATE TRIGGER official_visit_no_delete BEFORE DELETE ON official_visits
BEGIN SELECT RAISE(ABORT, 'Visits are immutable'); END;
PRAGMA user_version=9;
COMMIT;
