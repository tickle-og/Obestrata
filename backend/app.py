"""Local, synthetic-data-only investigation service. No third-party dependencies."""
from __future__ import annotations

import hashlib
import fcntl
import json
import os
import re
import secrets
import sqlite3
import stat
import threading
import time
import uuid
from unicodedata import category
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlsplit
from contextlib import contextmanager

ROOT = Path(__file__).resolve().parent.parent
MAX_JSON = 64 * 1024
MAX_ASSET = 20 * 1024 * 1024
SCHEMA_VERSION = 9
CLASSES = {"public", "internal", "confidential", "restricted", "synthetic"}
KINDS = {"fact", "observation", "inference", "speculation", "contradiction", "unknown", "disproven"}


class ApiError(Exception):
    def __init__(self, code: int, message: str):
        self.code, self.message = code, message


def _no_symlinks(path: Path) -> None:
    current = Path(path.anchor)
    for part in path.parts[1:]:
        current /= part
        if current.is_symlink():
            raise ValueError("Data path contains a symbolic link")


def load_config(env=os.environ):
    required = ("RESEARCH_DATA_DIR", "RESEARCH_PRIVACY_MODE", "ALLOW_EXTERNAL_AI_DATA",
                "ALLOW_EXTERNAL_GEOCODING", "ALLOW_EXTERNAL_TELEMETRY", "BME_SYNTHETIC_ONLY")
    if any(not env.get(k) for k in required):
        raise ValueError("Required privacy configuration is missing")
    if env["RESEARCH_PRIVACY_MODE"] != "local" or any(env[k] != "false" for k in required[2:5]) or env["BME_SYNTHETIC_ONLY"] != "true":
        raise ValueError("Privacy configuration must deny external operations and enable synthetic-only mode")
    raw = Path(env["RESEARCH_DATA_DIR"])
    if not raw.is_absolute() or ".." in raw.parts:
        raise ValueError("Data directory must be an absolute path without traversal")
    if raw.parent != Path("/tmp") or not raw.name.startswith("bme-synthetic-"):
        raise ValueError("Synthetic development data must use /tmp/bme-synthetic-*")
    _no_symlinks(raw)
    resolved = raw.resolve(strict=True)
    if not resolved.is_dir() or resolved == ROOT or ROOT in resolved.parents or resolved in ROOT.parents:
        raise ValueError("Data directory must be an existing directory outside the repository")
    if stat.S_IMODE(resolved.stat().st_mode) & 0o077:
        raise ValueError("Data directory must have permissions 0700")
    if (resolved / ".restore-incomplete").exists():
        raise ValueError("Restore is incomplete; do not launch this data directory")
    return resolved


def _safe_dir(path: Path) -> None:
    _no_symlinks(path)
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    if stat.S_IMODE(path.stat().st_mode) & 0o077:
        raise ApiError(500, "Data storage permissions are too broad")


def connect(root: Path):
    _no_symlinks(root / "bme.sqlite3")
    db = sqlite3.connect(root / "bme.sqlite3", timeout=5)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA synchronous=FULL")
    return db


@contextmanager
def db_session(root: Path):
    db = connect(root)
    try:
        with db:
            yield db
    finally:
        db.close()


def _schema_catalog(db):
    return db.execute(
        "SELECT type,name,tbl_name,sql FROM sqlite_schema "
        "WHERE name NOT LIKE 'sqlite_%' ORDER BY type,name"
    ).fetchall()


def migrate(root: Path):
    _safe_dir(root)
    db = connect(root)
    try:
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version > SCHEMA_VERSION:
            raise ValueError("Database schema is newer than this application")
        if version == 0:
            initial = (ROOT / "backend" / "001_initial.sql").read_text()
            existing = _schema_catalog(db)
            if existing:
                # The first release committed the schema before setting user_version.
                # Adopt only an exact copy of that complete schema; partial or foreign
                # databases require manual review rather than an unsafe repair.
                expected = sqlite3.connect(":memory:")
                try:
                    expected.executescript(initial)
                    if [tuple(r) for r in existing] != [tuple(r) for r in _schema_catalog(expected)]:
                        raise ValueError("Unrecognized version-zero database schema; no changes made")
                finally:
                    expected.close()
                db.execute("BEGIN IMMEDIATE")
                db.execute("PRAGMA user_version=1")
                db.commit()
            else:
                db.executescript(initial)
            version = 1
        if version == 1:
            db.executescript((ROOT / "backend" / "002_import_journal.sql").read_text())
            version = 2
        if version == 2:
            db.executescript((ROOT / "backend" / "003_reviews_audit.sql").read_text())
            version = 3
        if version == 3:
            db.executescript((ROOT / "backend" / "004_record_changes.sql").read_text())
            version = 4
        if version == 4:
            db.executescript((ROOT / "backend" / "005_geographic_foundation.sql").read_text())
            version = 5
        if version == 5:
            db.executescript((ROOT / "backend" / "006_broad_geography.sql").read_text())
            version = 6
        if version == 6:
            db.executescript((ROOT / "backend" / "007_geographic_annotations.sql").read_text())
            version = 7
        if version == 7:
            db.executescript((ROOT / "backend" / "008_probability_engine.sql").read_text())
            version = 8
        if version == 8:
            db.executescript((ROOT / "backend" / "009_official_workspace.sql").read_text())
    finally:
        db.close()
    os.chmod(root / "bme.sqlite3", 0o600)


def _fsync_dir(path: Path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _digest_file(path: Path, expected_size: int):
    _no_symlinks(path)
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except FileNotFoundError:
        return None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size != expected_size:
            return None
        digest = hashlib.sha256()
        with os.fdopen(fd, "rb", closefd=False) as src:
            for chunk in iter(lambda: src.read(65536), b""):
                digest.update(chunk)
        return digest.hexdigest()
    finally:
        os.close(fd)


def _asset_paths(root: Path, inv: str, ident: str):
    if not re.fullmatch(r"[0-9a-f]{32}", inv) or not re.fullmatch(r"[0-9a-f]{32}", ident):
        raise ValueError("Invalid stored asset identifier")
    workspace = root / "workspaces" / inv
    return workspace / "staging" / (ident + ".part"), workspace / "assets" / (ident + ".blob")


def _publish(stage: Path, target: Path, expected_size: int, expected_sha256: str):
    # A hard link publishes a complete file without replacing an existing path.
    # A crash can leave either name; the import journal resolves both cases.
    if _digest_file(stage, expected_size) != expected_sha256:
        raise ValueError("Staged original failed integrity verification")
    os.link(stage, target, follow_symlinks=False)
    _fsync_dir(target.parent)
    stage.unlink()
    _fsync_dir(stage.parent)


@contextmanager
def _single_instance(root: Path):
    fd = os.open(root / ".bme.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise SystemExit("Another BME process is using this synthetic data directory") from exc
        yield
    finally:
        os.close(fd)


def _audit(db, inv: str, action: str, entity_type: str, entity_id: str):
    db.execute("INSERT INTO audit_events VALUES (?,?,?,?,?,?)", (_id(), inv, action, entity_type, entity_id, _now()))


def _history(db, inv: str, entity_type: str, entity_id: str, action: str, before, after):
    encoded = lambda value: json.dumps(value, sort_keys=True, separators=(",", ":")) if value is not None else None
    db.execute("INSERT INTO record_history VALUES (?,?,?,?,?,?,?,?)",
               (_id(), inv, entity_type, entity_id, action, encoded(before), encoded(after), _now()))


def _finalize_import(root: Path, ident: str, recovered=False):
    with db_session(root) as db:
        row = db.execute("SELECT * FROM asset_imports WHERE id=? AND sha256 IS NOT NULL", (ident,)).fetchone()
        if row is None:
            raise ValueError("Sealed import journal entry is missing")
        _, target = _asset_paths(root, row["investigation_id"], row["id"])
        if _digest_file(target, row["size"]) != row["sha256"]:
            raise ValueError("Published original failed integrity verification")
        db.execute(
            "INSERT INTO assets VALUES (?,?,?,?,?,?,?,?,?)",
            (row["id"], row["investigation_id"], row["source_id"], row["original_filename"],
             row["mime_type"], row["size"], row["sha256"], "original", row["created_at"]),
        )
        db.execute("DELETE FROM asset_imports WHERE id=?", (ident,))
        _audit(db, row["investigation_id"], "asset_recovered" if recovered else "asset_imported", "asset", ident)


def _id():
    return uuid.uuid4().hex


def _now():
    return int(time.time())


def _text(data, key, max_len=300, required=True):
    value = data.get(key, "")
    if not isinstance(value, str) or len(value) > max_len or (required and not value.strip()):
        raise ApiError(400, f"Invalid {key}")
    return value.strip()


def _enum(data, key, choices, default=None):
    value = data.get(key, default)
    if value not in choices:
        raise ApiError(400, f"Invalid {key}")
    return value


def _exists(db, table, inv, identifier):
    row = db.execute(f"SELECT 1 FROM {table} WHERE investigation_id=? AND id=?", (inv, identifier)).fetchone()
    if not row:
        name = {"sources": "Source", "assets": "Asset", "evidence": "Evidence",
                "hypotheses": "Hypothesis", "asset_imports": "Import"}[table]
        raise ApiError(404, f"{name} not found in this investigation")


DELETION_DEPENDENCIES = {
    "sources": (("assets", "source_id", "original files"),
                ("asset_imports", "source_id", "interrupted imports"),
                ("evidence", "source_id", "evidence entries"),
                ("geographic_annotation_revisions", "source_id", "map note versions"),
                ("probability_updates", "source_id", "comparison updates"),
                ("official_facts", "source_id", "attributed facts"),
                ("official_assessments", "source_id", "place assessments")),
    "evidence": (("evidence_hypotheses", "evidence_id", "evidence-to-idea connections"),
                 ("geographic_annotation_revisions", "evidence_id", "map note versions"),
                 ("probability_updates", "evidence_id", "comparison updates")),
    "hypotheses": (("evidence_hypotheses", "hypothesis_id", "evidence-to-idea connections"),
                   ("geographic_annotation_revisions", "hypothesis_id", "map note versions"),
                   ("probability_scenarios", "hypothesis_id", "comparison versions"),
                   ("official_fact_links", "idea_id", "fact links"),
                   ("official_place_ideas", "idea_id", "linked places")),
    "links": (),
}


def _deletion_checks(kind):
    return [f"EXISTS (SELECT 1 FROM {table} d WHERE d.investigation_id=r.investigation_id "
            f"AND d.{column}=r.id) AS blocker_{idx}"
            for idx, (table, column, _) in enumerate(DELETION_DEPENDENCIES[kind])]


def _deletion_blockers(kind, row):
    return [reason for idx, (_, _, reason) in enumerate(DELETION_DEPENDENCIES[kind])
            if row.pop(f"blocker_{idx}")]


def _investigation(db, inv, active=False):
    row = db.execute("SELECT * FROM investigations WHERE id=?", (inv,)).fetchone()
    if row is None:
        raise ApiError(404, "Investigation not found")
    if active and row["archived_at"] is not None:
        raise ApiError(409, "Restore the archived investigation before changing it")
    return row


def _rows(db, query, params=()):
    return [dict(r) for r in db.execute(query, params).fetchall()]


def _page(query_string):
    query = parse_qs(query_string, keep_blank_values=True)
    raw_page = query.get("page", ["0"])
    if (set(query) - {"page"} or len(raw_page) != 1 or len(raw_page[0]) > 6
            or not raw_page[0].isascii() or not raw_page[0].isdigit()):
        raise ApiError(400, "Invalid page")
    page = int(raw_page[0])
    if page > 100000:
        raise ApiError(400, "Invalid page")
    return page


def _geo():
    try:
        from backend import geography
    except ImportError as exc:
        raise ApiError(503, "Local geographic packages are not installed; see geographic setup") from exc
    return geography


def _geo_result(operation):
    geography = _geo()
    try:
        return operation(geography)
    except geography.GeoError as exc:
        raise ApiError(exc.status, str(exc)) from exc


def _probability_result(operation):
    from backend import probability
    geography = _geo()
    try:
        return operation(probability, geography)
    except probability.ProbabilityError as exc:
        raise ApiError(exc.status, str(exc)) from exc
    except geography.GeoError as exc:
        raise ApiError(exc.status, str(exc)) from exc


def _save_boundary(db, inv, geo, data, geometry_json, crs, area, source_format="geojson", source_sha256=None, source_table=None):
    version = db.execute("SELECT COALESCE(MAX(version),0)+1 FROM investigation_boundaries WHERE investigation_id=?", (inv,)).fetchone()[0]
    boundary_id = _id()
    db.execute("INSERT INTO investigation_boundaries (id,investigation_id,version,region,crs,geometry_json,source_label,justification,uncertainty_m,projected_area_m2,engine_version,created_at,source_format,source_sha256,source_table) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
               (boundary_id, inv, version, _enum(data, "region", set(geo.REGIONS)), crs, geometry_json,
                _text(data, "source_label", 300), _text(data, "justification", 2000),
                geo.number(data.get("uncertainty_m"), "boundary uncertainty", 0, 1_000_000),
                area, geo.ENGINE_VERSION, _now(), source_format, source_sha256, source_table))
    _audit(db, inv, "boundary_created", "investigation_boundary", boundary_id)
    return {"id": boundary_id, "version": version, "crs": crs, "area_m2": area}


def _save_reference_layer(db, inv, geo, data, geometry_json, source_format, source_sha256=None, source_table=None):
    layer_id = _id()
    db.execute("INSERT INTO geographic_reference_layers VALUES (?,?,?,?,?,?,?,?,?,?)",
               (layer_id, inv, _enum(data, "region", set(geo.REGIONS)), geometry_json,
                _text(data, "source_label", 300), source_format, source_sha256, source_table,
                geo.ENGINE_VERSION, _now()))
    _audit(db, inv, "reference_layer_created", "geographic_reference_layer", layer_id)
    return {"id": layer_id, "source_format": source_format}


def _model_region_rows(db, inv, model_id, region):
    model = db.execute("SELECT * FROM geographic_models WHERE investigation_id=? AND id=?", (inv, model_id)).fetchone()
    if model is None:
        raise ApiError(404, "Geographic model not found")
    item = db.execute("SELECT * FROM geographic_model_regions WHERE investigation_id=? AND model_id=? AND region=?", (inv, model_id, region)).fetchone()
    if item is None:
        raise ApiError(404, "Region not in this model")
    primary = db.execute("SELECT * FROM investigation_boundaries WHERE investigation_id=? AND id=?", (inv, item["boundary_id"])).fetchone()
    exclusions = db.execute("SELECT b.* FROM geographic_model_exclusions AS x JOIN investigation_boundaries AS b ON b.id=x.boundary_id WHERE x.investigation_id=? AND x.model_id=? AND x.region=? ORDER BY b.id", (inv, model_id, region)).fetchall()
    return model, item, primary, exclusions


def _annotation_revision(db, inv, annotation_id):
    row = db.execute("SELECT r.* FROM geographic_annotation_revisions r WHERE r.investigation_id=? AND r.annotation_id=? ORDER BY r.version DESC LIMIT 1", (inv, annotation_id)).fetchone()
    if row is None:
        raise ApiError(404, "Map note not found in this investigation")
    return row


def _annotation_state(db, revision_id):
    row = db.execute("SELECT decision FROM geographic_annotation_reviews WHERE revision_id=? ORDER BY created_at DESC,rowid DESC LIMIT 1", (revision_id,)).fetchone()
    return row["decision"] if row else "unreviewed"


def _reviewed_boundary_available(db, boundary):
    revision_id = boundary["annotation_revision_id"]
    if not revision_id:
        return True
    revision = db.execute("SELECT investigation_id,annotation_id,version FROM geographic_annotation_revisions WHERE id=?", (revision_id,)).fetchone()
    if revision is None or _annotation_state(db, revision_id) != "accept":
        return False
    latest = db.execute("SELECT MAX(version) FROM geographic_annotation_revisions WHERE investigation_id=? AND annotation_id=?", (revision["investigation_id"], revision["annotation_id"])).fetchone()[0]
    return revision["version"] == latest


def _annotation_fields(db, inv, data):
    geo = _geo()
    region = _enum(data, "region", set(geo.REGIONS))
    kind = _enum(data, "kind", {"observation", "claim", "contradiction", "unknown"})
    effect = _enum(data, "proposed_effect", {"none", "exclude"}, "none")
    if kind in {"unknown", "contradiction"} and effect == "exclude":
        raise ApiError(400, "Missing or conflicting information cannot propose an exclusion")
    source_id = _text(data, "source_id", 32)
    _exists(db, "sources", inv, source_id)
    evidence_id = data.get("evidence_id") or None
    hypothesis_id = data.get("hypothesis_id") or None
    if evidence_id:
        if not isinstance(evidence_id, str) or not re.fullmatch(r"[0-9a-f]{32}", evidence_id):
            raise ApiError(400, "Invalid evidence link")
        _exists(db, "evidence", inv, evidence_id)
        match = db.execute("SELECT 1 FROM evidence WHERE investigation_id=? AND id=? AND source_id=?", (inv, evidence_id, source_id)).fetchone()
        if not match:
            raise ApiError(400, "Evidence and source do not match")
    if hypothesis_id:
        if not isinstance(hypothesis_id, str) or not re.fullmatch(r"[0-9a-f]{32}", hypothesis_id):
            raise ApiError(400, "Invalid idea link")
        _exists(db, "hypotheses", inv, hypothesis_id)
    geometry = _geo_result(lambda local: local.validate_annotation(data.get("geojson"), region, effect))
    return (region, _text(data, "title"), _text(data, "note", 2000), kind, effect,
            geometry, _text(data, "correlation_note", 2000, False), source_id, evidence_id, hypothesis_id, geo.ENGINE_VERSION)


def _probability_snapshot(db, inv, model_id):
    model = db.execute("SELECT * FROM probability_models WHERE investigation_id=? AND id=?", (inv, model_id)).fetchone()
    if model is None:
        raise ApiError(404, "Probability model not found in this investigation")
    scenarios = _rows(db, "SELECT hypothesis_id,prior_weight,location_priors_json FROM probability_scenarios WHERE investigation_id=? AND model_id=? ORDER BY rowid", (inv, model_id))
    for item in scenarios:
        item["location_priors"] = json.loads(item.pop("location_priors_json"))
    updates = _rows(db, "SELECT * FROM probability_updates WHERE investigation_id=? AND model_id=? ORDER BY created_at,rowid", (inv, model_id))
    for item in updates:
        item["likelihoods"] = json.loads(item.pop("likelihoods_json"))
    return dict(model), scenarios, updates


def _save_probability_snapshot(db, inv, geographic_model_id, title, reason, scenarios, updates, geo, probability, parent_id=None):
    probability.evaluate(db, inv, geographic_model_id, scenarios, updates, geo)
    version = db.execute("SELECT COALESCE(MAX(version),0)+1 FROM probability_models WHERE investigation_id=?", (inv,)).fetchone()[0]
    model_id = _id()
    db.execute("INSERT INTO probability_models VALUES (?,?,?,?,?,?,?,?,?)",
               (model_id, inv, version, parent_id, geographic_model_id, title, reason, geo.ENGINE_VERSION, _now()))
    for item in scenarios:
        db.execute("INSERT INTO probability_scenarios VALUES (?,?,?,?,?)",
                   (model_id, inv, item["hypothesis_id"], item["prior_weight"], json.dumps(item["location_priors"], sort_keys=True)))
    for item in updates:
        db.execute("INSERT INTO probability_updates VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                   (_id(), model_id, inv, item["evidence_id"], item["source_id"], item["target"],
                    item["annotation_revision_id"], item["dependency_group"], item["independence_note"],
                    json.dumps(item["likelihoods"], sort_keys=True), _now()))
    _audit(db, inv, "probability_model_version_created", "probability_model", model_id)
    return {"id": model_id, "version": version, "parent_id": parent_id}


REVALIDATABLE = {
    "boundaries": "investigation_boundaries",
    "grids": "geographic_grids",
    "models": "geographic_models",
    "annotations": "geographic_annotation_revisions",
    "reference-layers": "geographic_reference_layers",
    "probability-models": "probability_models",
}


def _revalidation_flags(rows):
    if rows:
        try:
            engine = _geo().ENGINE_VERSION
        except ApiError as exc:
            if exc.code != 503:
                raise
            engine = None
        for row in rows:
            row["needs_revalidation"] = engine is not None and row["engine_version"] != engine
    return rows


def _area_change(region, old, new):
    return {"region": region, "previous_m2": old, "current_m2": new, "difference_m2": new - old}


def _current_reviewed_revision(db, inv, revision_id, geo):
    original = db.execute("SELECT * FROM geographic_annotation_revisions WHERE investigation_id=? AND id=?",
                          (inv, revision_id)).fetchone()
    current = _annotation_revision(db, inv, original["annotation_id"])
    fields = ("region", "source_id", "evidence_id", "hypothesis_id", "kind", "proposed_effect",
              "note", "correlation_note")
    if (current["engine_version"] != geo.ENGINE_VERSION or _annotation_state(db, current["id"]) != "accept" or
            any(original[key] != current[key] for key in fields) or
            json.loads(original["geometry_json"]) != json.loads(current["geometry_json"])):
        raise ApiError(409, "Re-validate and accept the unchanged map note first. For an edited note, create a new model manually.")
    return current


def _revalidate(db, inv, kind, ident, probability, geo, *, dependency=False):
    table = REVALIDATABLE[kind]
    old = (_annotation_revision(db, inv, ident) if kind == "annotations" else
           db.execute(f"SELECT * FROM {table} WHERE investigation_id=? AND id=?", (inv, ident)).fetchone())
    if old is None:
        raise ApiError(404, "Geographic record not found in this investigation")
    if old["engine_version"] == geo.ENGINE_VERSION:
        if dependency:
            return {"id": ident, "areas": []}
        raise ApiError(409, "This record already uses the current geographic engine")
    previous = db.execute(
        "SELECT after_json FROM record_history WHERE investigation_id=? AND entity_type=? "
        "AND action='geography_revalidated' AND json_extract(before_json,'$.id')=? "
        "AND json_extract(after_json,'$.engine_version')=? ORDER BY rowid DESC LIMIT 1",
        (inv, table, old["id"], geo.ENGINE_VERSION)).fetchone()
    if previous:
        if dependency:
            return json.loads(previous["after_json"])
        raise ApiError(409, "A re-validated version already exists. Select the newer record.")

    def current_boundary(boundary):
        if boundary["annotation_revision_id"]:
            revision = _current_reviewed_revision(db, inv, boundary["annotation_revision_id"], geo)
            offered = db.execute("SELECT * FROM investigation_boundaries WHERE investigation_id=? "
                                 "AND annotation_revision_id=? AND engine_version=?",
                                 (inv, revision["id"], geo.ENGINE_VERSION)).fetchone()
            if offered is None:
                raise ApiError(409, "Offer the newly accepted map note as a model exclusion first")
            return offered
        result = _revalidate(db, inv, "boundaries", boundary["id"], probability, geo, dependency=True)
        return db.execute("SELECT * FROM investigation_boundaries WHERE investigation_id=? AND id=?",
                          (inv, result["id"])).fetchone()

    areas = []
    if kind == "boundaries":
        if old["annotation_revision_id"]:
            boundary = current_boundary(old)
            result = {"id": boundary["id"], "version": boundary["version"]}
            area = boundary["projected_area_m2"]
        else:
            geometry, crs, area = geo.validate_boundary(json.loads(old["geometry_json"]), old["region"])
            result = _save_boundary(db, inv, geo, dict(old), geometry, crs, area, old["source_format"],
                                    old["source_sha256"], old["source_table"])
        areas.append(_area_change(old["region"], old["projected_area_m2"], area))
    elif kind == "grids":
        original = db.execute("SELECT * FROM investigation_boundaries WHERE investigation_id=? AND id=?",
                              (inv, old["boundary_id"])).fetchone()
        boundary = current_boundary(original)
        result = {"id": _id(), "boundary_id": boundary["id"]}
        db.execute("INSERT INTO geographic_grids VALUES (?,?,?,?,?,?,?)",
                   (result["id"], inv, boundary["id"], old["resolution_m"], old["outside_reserve"],
                    geo.ENGINE_VERSION, _now()))
        areas.append(_area_change(boundary["region"], original["projected_area_m2"], boundary["projected_area_m2"]))
    elif kind == "models":
        version = db.execute("SELECT COALESCE(MAX(version),0)+1 FROM geographic_models WHERE investigation_id=?",
                             (inv,)).fetchone()[0]
        result = {"id": _id(), "version": version}
        db.execute("INSERT INTO geographic_models VALUES (?,?,?,?,?,?,?,?,?)",
                   (result["id"], inv, version, old["resolution_m"], old["outside_reserve"], old["source_label"],
                    old["justification"], geo.ENGINE_VERSION, _now()))
        regions = db.execute("SELECT region FROM geographic_model_regions WHERE investigation_id=? AND model_id=? ORDER BY region",
                             (inv, ident)).fetchall()
        for (region,) in regions:
            _, region_row, original, original_cuts = _model_region_rows(db, inv, ident, region)
            primary = current_boundary(original)
            exclusions = [current_boundary(cut) for cut in original_cuts]
            area = geo.eligible_geometry(primary, exclusions).area
            db.execute("INSERT INTO geographic_model_regions VALUES (?,?,?,?,?,?)",
                       (result["id"], inv, region, primary["id"], region_row["weight"], area))
            for cut in exclusions:
                db.execute("INSERT INTO geographic_model_exclusions VALUES (?,?,?,?)",
                           (result["id"], inv, region, cut["id"]))
            areas.append(_area_change(region, region_row["eligible_area_m2"], area))
    elif kind == "annotations":
        geometry = geo.validate_annotation(json.loads(old["geometry_json"]), old["region"], old["proposed_effect"])
        revision_id, version = _id(), old["version"] + 1
        db.execute("INSERT INTO geographic_annotation_revisions VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   (revision_id, inv, ident, version, old["region"], old["title"], old["note"], old["kind"],
                    old["proposed_effect"], geometry, old["correlation_note"], old["source_id"], old["evidence_id"],
                    old["hypothesis_id"], geo.ENGINE_VERSION, _now()))
        result = {"id": ident, "revision_id": revision_id, "version": version, "review_state": "unreviewed"}
    elif kind == "reference-layers":
        raw = json.loads(old["geometry_json"])
        if raw["type"] == "GeometryCollection":
            raw = {"type": "FeatureCollection",
                   "features": [{"type": "Feature", "geometry": item} for item in raw["geometries"]]}
        geometry, _ = geo.validate_reference_layer(raw, old["region"])
        result = _save_reference_layer(db, inv, geo, dict(old), geometry, old["source_format"],
                                       old["source_sha256"], old["source_table"])
    else:
        _, scenarios, updates = _probability_snapshot(db, inv, ident)
        geographic = _revalidate(db, inv, "models", old["geographic_model_id"], probability, geo, dependency=True)
        for update in updates:
            if update["target"] == "area":
                revision = _current_reviewed_revision(db, inv, update["annotation_revision_id"], geo)
                update["annotation_revision_id"] = revision["id"]
        scenarios = probability.prepare_scenarios(db, inv, geographic["id"], scenarios, geo)
        updates = probability.prepare_updates(db, inv, scenarios, updates, geo)
        result = _save_probability_snapshot(db, inv, geographic["id"], old["title"],
                                            "Re-validated after geographic engine upgrade",
                                            scenarios, updates, geo, probability, ident)
        areas = geographic["areas"]
    result.update(areas=areas, engine_version=geo.ENGINE_VERSION)
    _history(db, inv, table, result.get("revision_id", result["id"]), "geography_revalidated",
             {"id": old["id"], "engine_version": old["engine_version"]}, result)
    _audit(db, inv, "geography_revalidated", table, result.get("revision_id", result["id"]))
    return result


def _viewport_bounds(query_string):
    query = parse_qs(query_string, keep_blank_values=True)
    if set(query) != {"xmin", "ymin", "xmax", "ymax"} or any(len(values) != 1 or len(values[0]) > 32 for values in query.values()):
        raise ApiError(400, "Four projected viewport bounds are required")
    try:
        return [float(query[name][0]) for name in ("xmin", "ymin", "xmax", "ymax")]
    except ValueError as exc:
        raise ApiError(400, "Invalid viewport coordinate") from exc


class Service:
    def __init__(self, root: Path):
        self.root = root
        migrate(root)
        self.recovery = self.recover_imports()

    def recover_imports(self):
        """Finish sealed imports; retain incomplete or mismatched bytes for review."""
        report = {"recovered": 0, "pending": 0, "orphaned": 0}
        with db_session(self.root) as db:
            pending = [dict(row) for row in db.execute("SELECT * FROM asset_imports ORDER BY created_at,id")]
        for row in pending:
            if not row["sha256"]:
                continue
            try:
                stage, target = _asset_paths(self.root, row["investigation_id"], row["id"])
                target_hash = _digest_file(target, row["size"])
                if target_hash != row["sha256"]:
                    if target.exists() or _digest_file(stage, row["size"]) != row["sha256"]:
                        continue
                    _safe_dir(target.parent)
                    _publish(stage, target, row["size"], row["sha256"])
                _finalize_import(self.root, row["id"], recovered=True)
                # A crash between publishing a hard link and removing the staged
                # name can leave two links to the same original bytes.
                if stage.exists() and _digest_file(stage, row["size"]) == row["sha256"]:
                    stage.unlink()
                    _fsync_dir(stage.parent)
                report["recovered"] += 1
            except (OSError, ValueError, sqlite3.Error):
                # Do not delete or replace bytes that could be the only original.
                continue
        with db_session(self.root) as db:
            report["pending"] = db.execute("SELECT COUNT(*) FROM asset_imports").fetchone()[0]
            for inv_row in db.execute("SELECT id FROM investigations"):
                inv = inv_row["id"]
                workspace = self.root / "workspaces" / inv
                for kind, suffix in (("assets", ".blob"), ("staging", ".part")):
                    folder = workspace / kind
                    _no_symlinks(folder)
                    if not folder.exists():
                        continue
                    for entry in folder.iterdir():
                        name = entry.name
                        if not re.fullmatch(r"[0-9a-f]{32}" + re.escape(suffix), name):
                            report["orphaned"] += 1
                            continue
                        ident = name[:32]
                        table = "assets" if kind == "assets" else "asset_imports"
                        if not db.execute(f"SELECT 1 FROM {table} WHERE investigation_id=? AND id=?", (inv, ident)).fetchone():
                            report["orphaned"] += 1
        return report

    def get(self, path):
        parsed = urlsplit(path)
        parts = parsed.path.strip("/").split("/")
        if len(parts) == 4 and parts[:3] == ["api", "geography", "regions"]:
            return _geo_result(lambda geo: geo.drawing_region(parts[3]))
        with db_session(self.root) as db:
            if parts == ["api", "health"]:
                return {"status": "ok", "schema": SCHEMA_VERSION, "mode": "synthetic-only", "recovery": self.recovery}
            if parts == ["api", "investigations"]:
                return _rows(db, "SELECT * FROM investigations ORDER BY created_at DESC")
            if len(parts) >= 3 and parts[:2] == ["api", "investigations"]:
                inv = parts[2]
                _investigation(db, inv)
                if len(parts) >= 4 and parts[3] == "official":
                    from backend import official
                    return official.get(db, self, inv, parts[4:])
                if len(parts) == 3:
                    return dict(db.execute("SELECT * FROM investigations WHERE id=?", (inv,)).fetchone())
                if len(parts) == 4 and parts[3] in ("sources", "assets", "evidence", "hypotheses"):
                    kind = parts[3]
                    fields = ", ".join(["r.*", *_deletion_checks(kind)]) if kind != "assets" else "r.*"
                    rows = _rows(db, f"SELECT {fields} FROM {kind} r WHERE investigation_id=? ORDER BY created_at DESC", (inv,))
                    if kind != "assets":
                        for row in rows:
                            row["deletion_blockers"] = _deletion_blockers(kind, row)
                    return rows
                if len(parts) == 4 and parts[3] == "links":
                    return _rows(db, "SELECT * FROM evidence_hypotheses WHERE investigation_id=? ORDER BY created_at DESC", (inv,))
                if len(parts) == 4 and parts[3] == "boundaries":
                    rows = _rows(db, "SELECT id,investigation_id,version,region,crs,source_label,justification,uncertainty_m,projected_area_m2,source_format,source_sha256,source_table,annotation_revision_id,engine_version,created_at FROM investigation_boundaries WHERE investigation_id=? ORDER BY version DESC", (inv,))
                    for row in rows:
                        row["available_for_model"] = _reviewed_boundary_available(db, row)
                    return _revalidation_flags(rows)
                if len(parts) == 4 and parts[3] == "grids":
                    return _revalidation_flags(_rows(db, "SELECT * FROM geographic_grids WHERE investigation_id=? ORDER BY created_at DESC,rowid DESC", (inv,)))
                if len(parts) == 4 and parts[3] == "models":
                    return _revalidation_flags(_rows(db, "SELECT id,investigation_id,version,resolution_m,outside_reserve,source_label,justification,engine_version,created_at FROM geographic_models WHERE investigation_id=? ORDER BY version DESC", (inv,)))
                if len(parts) == 4 and parts[3] == "probability-models":
                    return _revalidation_flags(_rows(db, "SELECT id,investigation_id,version,parent_id,geographic_model_id,title,reason,engine_version,created_at FROM probability_models WHERE investigation_id=? ORDER BY version DESC", (inv,)))
                if len(parts) >= 5 and parts[3] == "probability-models":
                    model, scenarios, updates = _probability_snapshot(db, inv, parts[4])
                    if model["engine_version"] != _geo().ENGINE_VERSION:
                        raise ApiError(409, "Geographic engine changed; review this probability model")
                    if len(parts) == 5:
                        return _probability_result(lambda probability, geo: {
                            "model": model, "scenarios": scenarios, "updates": updates,
                            "summary": probability.evaluate(db, inv, model["geographic_model_id"], scenarios, updates, geo)
                        })
                    if len(parts) == 6 and parts[5] == "sensitivity":
                        return _probability_result(lambda probability, geo: probability.sensitivity(
                            db, inv, model["geographic_model_id"], scenarios, updates, geo))
                    if len(parts) == 8 and parts[5] == "regions" and parts[7] == "cells":
                        bounds = _viewport_bounds(parsed.query)
                        return _probability_result(lambda probability, geo: probability.cells(
                            db, inv, model["geographic_model_id"], scenarios, updates, geo, parts[6], bounds))
                if len(parts) == 4 and parts[3] == "reference-layers":
                    return _revalidation_flags(_rows(db, "SELECT id,investigation_id,region,source_label,source_format,source_sha256,source_table,engine_version,created_at FROM geographic_reference_layers WHERE investigation_id=? ORDER BY created_at DESC,rowid DESC", (inv,)))
                if len(parts) == 4 and parts[3] == "annotations":
                    rows = _rows(db, "SELECT r.* FROM geographic_annotation_revisions r WHERE r.investigation_id=? AND r.version=(SELECT MAX(version) FROM geographic_annotation_revisions WHERE investigation_id=r.investigation_id AND annotation_id=r.annotation_id) ORDER BY r.created_at DESC,r.rowid DESC", (inv,))
                    for row in rows:
                        row["review_state"] = _annotation_state(db, row["id"])
                        row["exclusion_offered"] = bool(db.execute(
                            "SELECT 1 FROM investigation_boundaries WHERE investigation_id=? AND annotation_revision_id=?",
                            (inv, row["id"])).fetchone())
                        row["geometry_type"] = json.loads(row["geometry_json"])["type"]
                        row.pop("geometry_json")
                    return _revalidation_flags(rows)
                if len(parts) == 5 and parts[3] == "annotations":
                    latest = _annotation_revision(db, inv, parts[4])
                    revisions = _rows(db, "SELECT * FROM geographic_annotation_revisions WHERE investigation_id=? AND annotation_id=? ORDER BY version DESC", (inv, parts[4]))
                    reviews = _rows(db, "SELECT id,revision_id,decision,note,created_at FROM geographic_annotation_reviews WHERE investigation_id=? AND revision_id IN (SELECT id FROM geographic_annotation_revisions WHERE investigation_id=? AND annotation_id=?) ORDER BY created_at DESC,rowid DESC", (inv, inv, parts[4]))
                    def annotation_detail(geo):
                        if latest["engine_version"] != geo.ENGINE_VERSION:
                            raise geo.GeoError("Geographic engine changed; review this map note", 409)
                        local = geo.reproject(geo.shape(json.loads(latest["geometry_json"])), "EPSG:4326", geo.REGIONS[latest["region"]]["crs"])
                        return {"latest": dict(latest), "review_state": _annotation_state(db, latest["id"]),
                                "projected_geometry": geo.mapping(local), "revisions": revisions, "reviews": reviews}
                    return _geo_result(annotation_detail)
                if len(parts) == 5 and parts[3] == "reference-layers":
                    layer = db.execute("SELECT * FROM geographic_reference_layers WHERE investigation_id=? AND id=?", (inv, parts[4])).fetchone()
                    if layer is None:
                        raise ApiError(404, "Reference layer not found")
                    def layer_detail(geo):
                        if layer["engine_version"] != geo.ENGINE_VERSION:
                            raise geo.GeoError("Geographic engine version changed; review this layer", 409)
                        geom = geo.shape(json.loads(layer["geometry_json"]))
                        local = geo.reproject(geom, "EPSG:4326", geo.REGIONS[layer["region"]]["crs"])
                        return {"id": layer["id"], "region": layer["region"], "source_label": layer["source_label"],
                                "source_format": layer["source_format"], "crs": geo.REGIONS[layer["region"]]["crs"],
                                "projected_geometry": geo.mapping(local)}
                    return _geo_result(layer_detail)
                if len(parts) >= 5 and parts[3] == "models":
                    model = db.execute("SELECT * FROM geographic_models WHERE investigation_id=? AND id=?", (inv, parts[4])).fetchone()
                    if model is None:
                        raise ApiError(404, "Geographic model not found")
                    if len(parts) == 5:
                        if model["engine_version"] != _geo().ENGINE_VERSION:
                            raise ApiError(409, "Geographic engine version changed; review this model before analysis")
                        rows = _rows(db, "SELECT region,boundary_id,weight,eligible_area_m2 FROM geographic_model_regions WHERE investigation_id=? AND model_id=? ORDER BY region", (inv, parts[4]))
                        return {"id": model["id"], "version": model["version"], "resolution_m": model["resolution_m"],
                                "outside_reserve": model["outside_reserve"], "source_label": model["source_label"],
                                "model_label": "Uncalibrated area-weighted initial prior",
                                "regions": [{**row, "probability": (1-model["outside_reserve"])*row["weight"]} for row in rows]}
                    if len(parts) in (7, 8) and parts[5] == "regions":
                        model, item, primary, exclusions = _model_region_rows(db, inv, parts[4], parts[6])
                        if len(parts) == 7:
                            return _geo_result(lambda geo: geo.model_region_metadata(model, item, primary, exclusions))
                        if parts[7] == "cells":
                            bounds = _viewport_bounds(parsed.query)
                            return _geo_result(lambda geo: geo.model_region_cells(model, item, primary, exclusions, bounds))
                if len(parts) >= 5 and parts[3] == "grids":
                    grid = db.execute("SELECT * FROM geographic_grids WHERE investigation_id=? AND id=?", (inv, parts[4])).fetchone()
                    if grid is None:
                        raise ApiError(404, "Grid not found in this investigation")
                    boundary = db.execute("SELECT * FROM investigation_boundaries WHERE investigation_id=? AND id=?", (inv, grid["boundary_id"])).fetchone()
                    if boundary is None:
                        raise ApiError(500, "Grid boundary is missing")
                    if len(parts) == 5:
                        return _geo_result(lambda geo: geo.grid_metadata(grid, boundary))
                    if len(parts) == 6 and parts[5] == "cells":
                        bounds = _viewport_bounds(parsed.query)
                        return _geo_result(lambda geo: geo.cells_in_window(grid, boundary, bounds))
                    if len(parts) == 7 and parts[5] == "cells":
                        cell = _geo_result(lambda geo: geo.get_cell(grid, boundary, parts[6]))
                        if cell is None:
                            raise ApiError(404, "Cell is outside the boundary")
                        return cell
                if len(parts) == 4 and parts[3] == "audit":
                    page = _page(parsed.query)
                    return _rows(db, "SELECT * FROM audit_events WHERE investigation_id=? ORDER BY created_at DESC,rowid DESC LIMIT 100 OFFSET ?", (inv, page * 100))
                if len(parts) == 4 and parts[3] == "history":
                    page = _page(parsed.query)
                    return _rows(db, "SELECT * FROM record_history WHERE investigation_id=? ORDER BY created_at DESC,rowid DESC LIMIT 100 OFFSET ?", (inv, page * 100))
                if len(parts) == 4 and parts[3] == "imports":
                    imports = _rows(db, "SELECT id,source_id,original_filename,mime_type,size,sha256,created_at FROM asset_imports WHERE investigation_id=? ORDER BY created_at DESC,id DESC", (inv,))
                    for item in imports:
                        review = db.execute("SELECT decision,note,created_at FROM storage_reviews WHERE investigation_id=? AND import_id=? ORDER BY created_at DESC,rowid DESC LIMIT 1", (inv, item["id"])).fetchone()
                        item["latest_review"] = dict(review) if review else None
                    return imports
                if len(parts) == 6 and parts[3] == "imports" and parts[5] == "reviews":
                    ident = parts[4]
                    if not db.execute("SELECT 1 FROM asset_imports WHERE investigation_id=? AND id=? UNION SELECT 1 FROM assets WHERE investigation_id=? AND id=?", (inv, ident, inv, ident)).fetchone():
                        raise ApiError(404, "Import not found in this investigation")
                    return _rows(db, "SELECT * FROM storage_reviews WHERE investigation_id=? AND import_id=? ORDER BY created_at,rowid", (inv, ident))
                if len(parts) == 6 and parts[3] == "assets" and parts[5] == "verify":
                    row = db.execute("SELECT * FROM assets WHERE investigation_id=? AND id=?", (inv, parts[4])).fetchone()
                    if not row:
                        raise ApiError(404, "Asset not found in this investigation")
                    filename = self.root / "workspaces" / inv / "assets" / (row["id"] + ".blob")
                    _no_symlinks(filename)
                    digest = hashlib.sha256()
                    try:
                        with filename.open("rb") as src:
                            for chunk in iter(lambda: src.read(65536), b""):
                                digest.update(chunk)
                    except OSError:
                        return {"matches": False, "reason": "Original asset unavailable"}
                    return {"matches": digest.hexdigest() == row["sha256"], "sha256": digest.hexdigest()}
            raise ApiError(404, "Route not found")

    def post(self, path, data):
        parts = path.strip("/").split("/")
        if parts == ["api", "provider-requests"]:
            raise ApiError(403, "External provider operations are disabled")
        with db_session(self.root) as db:
            db.execute("BEGIN IMMEDIATE")
            if parts == ["api", "investigations"]:
                ident = _id()
                db.execute("INSERT INTO investigations (id,title,objective,created_at) VALUES (?,?,?,?)", (ident, _text(data, "title"), _text(data, "objective", 2000, False), _now()))
                _audit(db, ident, "investigation_created", "investigation", ident)
                return {"id": ident}
            if len(parts) >= 4 and parts[:2] == ["api", "investigations"] and parts[3] == "official":
                from backend import official
                inv = parts[2]
                _investigation(db, inv, active=True)
                return official.post(db, self, inv, parts[4:], data)
            if len(parts) == 6 and parts[:2] == ["api", "investigations"] and parts[3] == "imports" and parts[5] == "reviews":
                inv, import_id = parts[2], parts[4]
                _investigation(db, inv, active=True)
                _exists(db, "asset_imports", inv, import_id)
                review_id = _id()
                db.execute("INSERT INTO storage_reviews VALUES (?,?,?,?,?,?)", (review_id, inv, import_id,
                    _enum(data, "decision", {"investigate", "reimport", "retain"}), _text(data, "note", 2000), _now()))
                _audit(db, inv, "import_reviewed", "asset_import", import_id)
                return {"id": review_id}
            if (len(parts) == 6 and parts[:2] == ["api", "investigations"] and
                    parts[3] in REVALIDATABLE and parts[5] == "revalidate"):
                inv, kind, ident = parts[2:5]
                _investigation(db, inv, active=True)
                return _probability_result(lambda probability, geo: _revalidate(db, inv, kind, ident, probability, geo))
            if len(parts) == 6 and parts[:2] == ["api", "investigations"] and parts[3] == "annotations":
                inv, annotation_id, action = parts[2], parts[4], parts[5]
                _investigation(db, inv, active=True)
                revision = _annotation_revision(db, inv, annotation_id)
                if action == "reviews":
                    decision = _enum(data, "decision", {"accept", "reject", "withdraw"})
                    if decision == "accept" and revision["engine_version"] != _geo().ENGINE_VERSION:
                        raise ApiError(409, "Geographic engine changed; revise this map note before acceptance")
                    review_id = _id()
                    db.execute("INSERT INTO geographic_annotation_reviews VALUES (?,?,?,?,?,?)", (review_id, inv, revision["id"], decision, _text(data, "note", 2000), _now()))
                    _audit(db, inv, "annotation_" + decision, "geographic_annotation", annotation_id)
                    return {"id": review_id, "decision": decision, "version": revision["version"]}
                if action == "promote-exclusion":
                    if revision["proposed_effect"] != "exclude" or _annotation_state(db, revision["id"]) != "accept":
                        raise ApiError(409, "Only an accepted area proposed for exclusion can be used")
                    previous = db.execute("SELECT id FROM investigation_boundaries WHERE investigation_id=? AND annotation_revision_id=?", (inv, revision["id"])).fetchone()
                    if previous:
                        return {"id": previous["id"]}
                    def promote(geo):
                        if revision["engine_version"] != geo.ENGINE_VERSION:
                            raise geo.GeoError("Re-validate and accept this map note before offering it", 409)
                        geometry_json, crs, area = geo.validate_boundary(json.loads(revision["geometry_json"]), revision["region"])
                        result = _save_boundary(db, inv, geo, {"region": revision["region"], "source_label": revision["title"], "justification": revision["note"], "uncertainty_m": 0}, geometry_json, crs, area, "reviewed_annotation")
                        db.execute("UPDATE investigation_boundaries SET annotation_revision_id=? WHERE id=?", (revision["id"], result["id"]))
                        _audit(db, inv, "annotation_exclusion_available", "geographic_annotation", annotation_id)
                        return result
                    return _geo_result(promote)
                raise ApiError(404, "Route not found")
            if len(parts) == 6 and parts[:2] == ["api", "investigations"] and parts[3] == "probability-models" and parts[5] == "versions":
                inv, parent_id = parts[2], parts[4]
                _investigation(db, inv, active=True)
                parent, parent_scenarios, parent_updates = _probability_snapshot(db, inv, parent_id)
                removed = data.get("remove_update_ids", [])
                added = data.get("add_updates", [])
                if (not isinstance(removed, list) or len(removed) > 6 or
                        any(not isinstance(item, str) for item in removed) or len(set(removed)) != len(removed) or
                        set(removed) - {item["id"] for item in parent_updates}):
                    raise ApiError(400, "Choose updates from this model version to remove")
                if not isinstance(added, list):
                    raise ApiError(400, "Invalid added updates")
                def revise_probability(probability, geo):
                    scenarios = probability.prepare_scenarios(db, inv, parent["geographic_model_id"],
                        data.get("scenarios", parent_scenarios), geo)
                    carried = [item for item in parent_updates if item["id"] not in removed]
                    updates = probability.prepare_updates(db, inv, scenarios, carried + added, geo)
                    return _save_probability_snapshot(db, inv, parent["geographic_model_id"],
                        _text(data, "title"), _text(data, "reason", 2000), scenarios, updates, geo, probability, parent_id)
                return _probability_result(revise_probability)
            if len(parts) != 4 or parts[:2] != ["api", "investigations"]:
                raise ApiError(404, "Route not found")
            inv, kind = parts[2:]
            _investigation(db, inv, active=True)
            if kind == "probability-models":
                def create_probability(probability, geo):
                    geographic_model_id = data.get("geographic_model_id")
                    scenarios = probability.prepare_scenarios(db, inv, geographic_model_id, data.get("scenarios"), geo)
                    updates = probability.prepare_updates(db, inv, scenarios, data.get("updates", []), geo)
                    return _save_probability_snapshot(db, inv, geographic_model_id,
                        _text(data, "title"), _text(data, "reason", 2000), scenarios, updates, geo, probability)
                return _probability_result(create_probability)
            if kind == "boundaries":
                def create_boundary(geo):
                    region = _enum(data, "region", set(geo.REGIONS))
                    geometry_json, crs, area = geo.validate_boundary(data.get("geojson"), region)
                    return _save_boundary(db, inv, geo, data, geometry_json, crs, area)
                return _geo_result(create_boundary)
            if kind == "annotations":
                fields = _annotation_fields(db, inv, data)
                annotation_id, revision_id = _id(), _id()
                db.execute("INSERT INTO geographic_annotations VALUES (?,?,?)", (annotation_id, inv, _now()))
                db.execute("INSERT INTO geographic_annotation_revisions VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (revision_id, inv, annotation_id, 1, *fields, _now()))
                _audit(db, inv, "annotation_created", "geographic_annotation", annotation_id)
                return {"id": annotation_id, "revision_id": revision_id, "version": 1, "review_state": "unreviewed"}
            if kind == "drawn-boundaries":
                def create_drawn(geo):
                    region = _enum(data, "region", set(geo.REGIONS))
                    geometry_json, crs, area = geo.drawn_boundary(data.get("projected_points"), region)
                    return _save_boundary(db, inv, geo, data, geometry_json, crs, area, "drawn")
                return _geo_result(create_drawn)
            if kind == "reference-layers":
                def create_layer(geo):
                    region = _enum(data, "region", set(geo.REGIONS))
                    geometry_json, _ = geo.validate_reference_layer(data.get("geojson"), region)
                    return _save_reference_layer(db, inv, geo, data, geometry_json, "geojson")
                return _geo_result(create_layer)
            if kind == "models":
                def create_model(geo):
                    inputs = data.get("regions")
                    if not isinstance(inputs, list) or not 1 <= len(inputs) <= 2:
                        raise geo.GeoError("Choose one or two geographic regions")
                    prepared = []
                    seen = set()
                    for entry in inputs:
                        if not isinstance(entry, dict):
                            raise geo.GeoError("Invalid region entry")
                        region = entry.get("region")
                        if not isinstance(region, str) or region not in geo.REGIONS or region in seen:
                            raise geo.GeoError("Each supported region may appear once")
                        seen.add(region)
                        boundary_id = entry.get("boundary_id")
                        if not isinstance(boundary_id, str) or not re.fullmatch(r"[0-9a-f]{32}", boundary_id):
                            raise geo.GeoError("Invalid primary boundary ID")
                        primary = db.execute("SELECT * FROM investigation_boundaries WHERE investigation_id=? AND id=?", (inv, boundary_id)).fetchone()
                        if primary is None or primary["region"] != region:
                            raise geo.GeoError("Primary boundary must belong to the selected region and investigation")
                        exclusion_ids = entry.get("exclusion_ids", [])
                        if (not isinstance(exclusion_ids, list) or len(exclusion_ids) > 8 or
                            any(not isinstance(item, str) or not re.fullmatch(r"[0-9a-f]{32}", item) for item in exclusion_ids) or
                            len(set(exclusion_ids)) != len(exclusion_ids) or boundary_id in exclusion_ids):
                            raise geo.GeoError("Choose up to eight distinct exclusion boundaries")
                        exclusions = []
                        for exclusion_id in exclusion_ids:
                            row = db.execute("SELECT * FROM investigation_boundaries WHERE investigation_id=? AND id=?", (inv, exclusion_id)).fetchone()
                            if row is None or row["region"] != region:
                                raise geo.GeoError("Exclusion must belong to the selected region and investigation")
                            if not _reviewed_boundary_available(db, row):
                                raise geo.GeoError("A reviewed map note changed or lost approval; choose another exclusion")
                            exclusions.append(row)
                        weight = geo.number(entry.get("weight"), "region weight", 0, 1)
                        if weight <= 0:
                            raise geo.GeoError("Region weight must be positive")
                        local = geo.eligible_geometry(primary, exclusions)
                        prepared.append((region, boundary_id, exclusion_ids, weight, local.area))
                    if not abs(sum(row[3] for row in prepared) - 1) <= 1e-9:
                        raise geo.GeoError("Region weights must sum to 1")
                    resolution = data.get("resolution_m")
                    if type(resolution) is not int or resolution not in geo.MODEL_RESOLUTIONS_M:
                        raise geo.GeoError("Unsupported model resolution")
                    reserve = geo.number(data.get("outside_reserve"), "outside reserve", 0, 1)
                    if reserve >= 1:
                        raise geo.GeoError("Outside reserve must be below 1")
                    version = db.execute("SELECT COALESCE(MAX(version),0)+1 FROM geographic_models WHERE investigation_id=?", (inv,)).fetchone()[0]
                    model_id = _id()
                    db.execute("INSERT INTO geographic_models VALUES (?,?,?,?,?,?,?,?,?)",
                               (model_id, inv, version, resolution, reserve, _text(data, "source_label", 300),
                                _text(data, "justification", 2000), geo.ENGINE_VERSION, _now()))
                    for region, boundary_id, exclusion_ids, weight, area in prepared:
                        db.execute("INSERT INTO geographic_model_regions VALUES (?,?,?,?,?,?)",
                                   (model_id, inv, region, boundary_id, weight, area))
                        for exclusion_id in exclusion_ids:
                            db.execute("INSERT INTO geographic_model_exclusions VALUES (?,?,?,?)",
                                       (model_id, inv, region, exclusion_id))
                    _audit(db, inv, "geographic_model_created", "geographic_model", model_id)
                    return {"id": model_id, "version": version, "outside_reserve": reserve}
                return _geo_result(create_model)
            if kind == "grids":
                def create_grid(geo):
                    boundary_id = data.get("boundary_id")
                    if not isinstance(boundary_id, str) or not re.fullmatch(r"[0-9a-f]{32}", boundary_id):
                        raise ApiError(400, "Invalid boundary ID")
                    boundary = db.execute("SELECT * FROM investigation_boundaries WHERE investigation_id=? AND id=?", (inv, boundary_id)).fetchone()
                    if boundary is None:
                        raise ApiError(404, "Boundary not found in this investigation")
                    geo.boundary_geometry(boundary)
                    resolution = data.get("resolution_m")
                    if type(resolution) is not int or resolution not in geo.RESOLUTIONS_M:
                        raise geo.GeoError("Unsupported grid resolution")
                    reserve = geo.number(data.get("outside_reserve"), "outside reserve", 0, 1)
                    if reserve >= 1:
                        raise geo.GeoError("Outside reserve must be below 1")
                    grid_id = _id()
                    db.execute("INSERT INTO geographic_grids VALUES (?,?,?,?,?,?,?)",
                               (grid_id, inv, boundary_id, resolution, reserve, geo.ENGINE_VERSION, _now()))
                    _audit(db, inv, "grid_created", "geographic_grid", grid_id)
                    return {"id": grid_id, "boundary_id": boundary_id, "resolution_m": resolution, "outside_reserve": reserve}
                return _geo_result(create_grid)
            ident = _id()
            if kind == "sources":
                db.execute("INSERT INTO sources VALUES (?,?,?,?,?,?,?)", (ident, inv, _text(data, "title"), _text(data, "creator", 300, False), _text(data, "locator", 1000, False), _text(data, "acquisition_method", 500), _now()))
            elif kind == "evidence":
                asset_id, source_id = data.get("asset_id"), data.get("source_id")
                _exists(db, "assets", inv, asset_id)
                _exists(db, "sources", inv, source_id)
                if not db.execute("SELECT 1 FROM assets WHERE investigation_id=? AND id=? AND source_id=?", (inv, asset_id, source_id)).fetchone():
                    raise ApiError(400, "Asset and source do not match")
                db.execute("INSERT INTO evidence VALUES (?,?,?,?,?,?,?,?,?)", (ident, inv, source_id, asset_id, _text(data, "title"), _enum(data, "classification", CLASSES, "confidential"), _enum(data, "kind", KINDS, "unknown"), _text(data, "provenance_note", 2000), _now()))
            elif kind == "hypotheses":
                db.execute("INSERT INTO hypotheses VALUES (?,?,?,?,?)", (ident, inv, _text(data, "statement", 2000), _text(data, "test_criteria", 2000), _now()))
            elif kind == "links":
                evidence_id, hypothesis_id = data.get("evidence_id"), data.get("hypothesis_id")
                _exists(db, "evidence", inv, evidence_id)
                _exists(db, "hypotheses", inv, hypothesis_id)
                inserted = db.execute(
                    "INSERT INTO evidence_hypotheses VALUES (?,?,?,?,?,?) "
                    "ON CONFLICT(investigation_id,evidence_id,hypothesis_id) DO NOTHING",
                    (ident, inv, evidence_id, hypothesis_id, _enum(data, "relation", {"supports", "contradicts"}), _now()))
                if not inserted.rowcount:
                    raise ApiError(409, "This evidence-to-idea connection already exists")
            else:
                raise ApiError(404, "Route not found")
            action, entity_type = {
                "sources": ("source_created", "source"),
                "evidence": ("evidence_created", "evidence"),
                "hypotheses": ("hypothesis_created", "hypothesis"),
                "links": ("evidence_linked", "evidence_link"),
            }[kind]
            _audit(db, inv, action, entity_type, ident)
            return {"id": ident}

    def patch(self, path, data):
        parts = path.strip("/").split("/")
        if len(parts) not in (3, 5) or parts[:2] != ["api", "investigations"]:
            raise ApiError(404, "Route not found")
        inv = parts[2]
        with db_session(self.root) as db:
            db.execute("BEGIN IMMEDIATE")
            if len(parts) == 3:
                old = dict(_investigation(db, inv))
                if not data or set(data) - {"title", "objective", "archived"}:
                    raise ApiError(400, "Invalid investigation changes")
                if "archived" in data:
                    if set(data) != {"archived"} or not isinstance(data["archived"], bool):
                        raise ApiError(400, "Change archive status separately")
                    if bool(old["archived_at"]) == data["archived"]:
                        raise ApiError(409, "Investigation already has this archive status")
                    db.execute("UPDATE investigations SET archived_at=? WHERE id=?",
                               (_now() if data["archived"] else None, inv))
                    action = "investigation_archived" if data["archived"] else "investigation_restored"
                else:
                    _investigation(db, inv, active=True)
                    updates = {}
                    if "title" in data:
                        updates["title"] = _text(data, "title")
                    if "objective" in data:
                        updates["objective"] = _text(data, "objective", 2000, False)
                    for key, value in updates.items():
                        db.execute(f"UPDATE investigations SET {key}=? WHERE id=?", (value, inv))
                    action = "investigation_updated"
                new = dict(db.execute("SELECT * FROM investigations WHERE id=?", (inv,)).fetchone())
                _history(db, inv, "investigation", inv, action, old, new)
                _audit(db, inv, action, "investigation", inv)
                return new
            _investigation(db, inv, active=True)
            kind, ident = parts[3:]
            if kind == "annotations":
                old = _annotation_revision(db, inv, ident)
                fields = _annotation_fields(db, inv, data)
                revision_id = _id()
                version = old["version"] + 1
                db.execute("INSERT INTO geographic_annotation_revisions VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (revision_id, inv, ident, version, *fields, _now()))
                _history(db, inv, "geographic_annotation", ident, "annotation_revised", dict(old), dict(db.execute("SELECT * FROM geographic_annotation_revisions WHERE id=?", (revision_id,)).fetchone()))
                _audit(db, inv, "annotation_revised", "geographic_annotation", ident)
                return {"id": ident, "revision_id": revision_id, "version": version, "review_state": "unreviewed"}
            allowed = {
                "sources": {"title", "creator", "locator", "acquisition_method"},
                "evidence": {"title", "classification", "kind", "provenance_note"},
                "hypotheses": {"statement", "test_criteria"},
                "links": {"relation"},
            }
            table = "evidence_hypotheses" if kind == "links" else kind
            if kind not in allowed or not data or set(data) - allowed[kind]:
                raise ApiError(400, "Invalid record changes")
            row = db.execute(f"SELECT * FROM {table} WHERE investigation_id=? AND id=?", (inv, ident)).fetchone()
            if row is None:
                raise ApiError(404, "Record not found in this investigation")
            old = dict(row)
            updates = {}
            for key in data:
                if key == "classification":
                    updates[key] = _enum(data, key, CLASSES)
                elif key == "kind":
                    updates[key] = _enum(data, key, KINDS)
                elif key == "relation":
                    updates[key] = _enum(data, key, {"supports", "contradicts"})
                else:
                    limits = {"locator": 1000, "acquisition_method": 500,
                              "provenance_note": 2000, "statement": 2000, "test_criteria": 2000}
                    updates[key] = _text(data, key, limits.get(key, 300), key not in {"creator", "locator"})
            if all(old[key] == value for key, value in updates.items()):
                return old
            for key, value in updates.items():
                db.execute(f"UPDATE {table} SET {key}=? WHERE investigation_id=? AND id=?", (value, inv, ident))
            new = dict(db.execute(f"SELECT * FROM {table} WHERE investigation_id=? AND id=?", (inv, ident)).fetchone())
            entity_type = {"sources": "source", "evidence": "evidence", "hypotheses": "hypothesis", "links": "evidence_link"}[kind]
            action = entity_type + "_updated"
            _history(db, inv, entity_type, ident, action, old, new)
            _audit(db, inv, action, entity_type, ident)
            return new

    def delete(self, path):
        parts = path.strip("/").split("/")
        if len(parts) != 5 or parts[:2] != ["api", "investigations"]:
            raise ApiError(404, "Route not found")
        inv, kind, ident = parts[2:]
        tables = {"sources": "sources", "evidence": "evidence",
                  "hypotheses": "hypotheses", "links": "evidence_hypotheses"}
        if kind not in tables:
            raise ApiError(404, "Route not found")
        with db_session(self.root) as db:
            db.execute("BEGIN IMMEDIATE")
            _investigation(db, inv, active=True)
            table = tables[kind]
            fields = ", ".join(["r.*", *_deletion_checks(kind)])
            found = db.execute(f"SELECT {fields} FROM {table} r WHERE investigation_id=? AND id=?", (inv, ident)).fetchone()
            if found is None:
                raise ApiError(404, "Record not found in this investigation")
            row = dict(found)
            blockers = _deletion_blockers(kind, row)
            if blockers:
                raise ApiError(409, "Deletion blocked by " + ", ".join(blockers))
            entity_type = {"sources": "source", "evidence": "evidence", "hypotheses": "hypothesis", "links": "evidence_link"}[kind]
            action = "evidence_unlinked" if kind == "links" else entity_type + "_deleted"
            _history(db, inv, entity_type, ident, action, dict(row), None)
            db.execute(f"DELETE FROM {table} WHERE investigation_id=? AND id=?", (inv, ident))
            _audit(db, inv, action, entity_type, ident)
            return {"id": ident, "deleted": True}

    def import_geopackage(self, inv, stream, length, purpose, region, source_label, table_name="", justification="Imported synthetic GeoPackage feature table", uncertainty_m=0):
        from backend.geopackage import MAX_GPKG_BYTES
        if not isinstance(length, int) or not 0 < length <= MAX_GPKG_BYTES:
            raise ApiError(413, "GeoPackage must be 1 byte to 2 MiB")
        chunks = []
        remaining = length
        while remaining:
            chunk = stream.read(min(65536, remaining))
            if not chunk:
                raise ApiError(400, "Incomplete GeoPackage upload")
            chunks.append(chunk)
            remaining -= len(chunk)
        data = b"".join(chunks)
        def import_file(geo):
            from backend import geopackage
            extracted = geopackage.extract(data, region, purpose, table_name)
            provenance = {"region": region, "source_label": source_label,
                          "justification": justification, "uncertainty_m": uncertainty_m}
            digest = hashlib.sha256(data).hexdigest()
            with db_session(self.root) as db:
                db.execute("BEGIN IMMEDIATE")
                _investigation(db, inv, active=True)
                if purpose == "boundary":
                    return {**_save_boundary(db, inv, geo, provenance, extracted["geometry_json"],
                                             extracted["crs"], extracted["area_m2"], "geopackage", digest,
                                             extracted["table"]), "source_sha256": digest,
                            "feature_count": extracted["feature_count"]}
                return {**_save_reference_layer(db, inv, geo, provenance, extracted["geometry_json"],
                                                "geopackage", digest, extracted["table"]),
                        "source_sha256": digest, "feature_count": extracted["feature_count"]}
        return _geo_result(import_file)

    def official_export(self, inv, query):
        from backend import official
        with db_session(self.root) as db:
            db.execute("BEGIN")
            _investigation(db, inv)
            return official.export(db, self, inv, query)

    def asset_content(self, inv, ident):
        with db_session(self.root) as db:
            row = db.execute("SELECT * FROM assets WHERE investigation_id=? AND id=?", (inv, ident)).fetchone()
            if row is None:
                raise ApiError(404, "Asset not found in this investigation")
        try:
            _, target = _asset_paths(self.root, inv, ident)
            _no_symlinks(target)
            fd = os.open(target, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, "rb") as original:
                info = os.fstat(original.fileno())
                if (not stat.S_ISREG(info.st_mode) or not 1 <= row["size"] <= MAX_ASSET or
                        info.st_size != row["size"]):
                    raise ValueError("Invalid original size or file type")
                # Verify the exact bytes we will serve, with at most one bounded read per request.
                content = original.read(row["size"] + 1)
                if len(content) != row["size"] or hashlib.sha256(content).hexdigest() != row["sha256"]:
                    raise ValueError("Original asset failed verification")
        except (OSError, ValueError) as exc:
            raise ApiError(409, "Saved file is missing or has changed") from exc
        return dict(row), content

    def upload(self, inv, source_id, filename, mime, stream, length):
        if not isinstance(length, int) or length < 1 or length > MAX_ASSET:
            raise ApiError(413, "Asset must be between 1 byte and 20 MB")
        if (not isinstance(filename, str) or not 1 <= len(filename) <= 200 or
                filename in (".", "..") or any(char in "/\\" or category(char) in {"Cc", "Cs"} for char in filename)):
            raise ApiError(400, "Unsafe filename")
        if mime not in ("text/plain", "application/pdf", "image/png", "image/jpeg", "application/octet-stream"):
            raise ApiError(400, "Unsupported MIME type")
        with db_session(self.root) as db:
            db.execute("BEGIN IMMEDIATE")
            _investigation(db, inv, active=True)
            _exists(db, "sources", inv, source_id)
            ident = _id()
            db.execute(
                "INSERT INTO asset_imports VALUES (?,?,?,?,?,?,?,?)",
                (ident, inv, source_id, filename, mime, length, None, _now()),
            )
            _audit(db, inv, "asset_import_started", "asset_import", ident)
        stage, target = _asset_paths(self.root, inv, ident)
        _safe_dir(stage.parent)
        _safe_dir(target.parent)
        digest = hashlib.sha256()
        fd = os.open(stage, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "wb") as dst:
            remaining = length
            while remaining:
                chunk = stream.read(min(65536, remaining))
                if not chunk:
                    raise ApiError(400, "Incomplete upload; staged bytes retained for review")
                dst.write(chunk)
                digest.update(chunk)
                remaining -= len(chunk)
            dst.flush()
            os.fsync(dst.fileno())
        _fsync_dir(stage.parent)
        with db_session(self.root) as db:
            db.execute("UPDATE asset_imports SET sha256=? WHERE id=?", (digest.hexdigest(), ident))
        _publish(stage, target, length, digest.hexdigest())
        _finalize_import(self.root, ident)
        return {"id": ident, "sha256": digest.hexdigest(), "size": length}


class Handler(BaseHTTPRequestHandler):
    service: Service
    token: str
    port: int

    def log_message(self, format, *args):
        # No request paths, headers, payloads, or investigator content in logs.
        pass

    def _security_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' blob:; connect-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")

    def _send(self, code, body, content_type="application/json", *, disposition=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        if disposition is not None:
            self.send_header("Content-Disposition", disposition)
        self._security_headers()
        self.end_headers()
        self.wfile.write(body)

    def _check(self, write=False, protected=False):
        host = self.headers.get("Host", "")
        if host not in (f"127.0.0.1:{self.port}", f"localhost:{self.port}"):
            raise ApiError(403, "Invalid host")
        origin = self.headers.get("Origin")
        if origin and origin not in (f"http://127.0.0.1:{self.port}", f"http://localhost:{self.port}"):
            raise ApiError(403, "Invalid origin")
        supplied = self.headers.get("X-BME-Token", "")
        if (write or protected) and not secrets.compare_digest(supplied, self.token):
            raise ApiError(403, "Local access code required")
        if write and not origin:
            raise ApiError(403, "Local request origin required")

    def _run(self, write=False):
        try:
            path = urlsplit(self.path).path
            self._check(write, path.startswith("/api/"))
            if write:
                if self.command == "DELETE":
                    self._send(200, self.service.delete(path))
                    return
                if self.command not in ("POST", "PATCH"):
                    raise ApiError(405, "Method not allowed")
                if self.command == "POST" and path.startswith("/api/investigations/") and path.endswith("/assets"):
                    parts = path.strip("/").split("/")
                    if len(parts) != 4:
                        raise ApiError(404, "Route not found")
                    try:
                        length = int(self.headers.get("Content-Length", "-1"))
                    except ValueError:
                        raise ApiError(400, "Invalid content length")
                    encoded_name = self.headers.get("X-BME-Filename", "")
                    try:
                        if not encoded_name.isascii() or re.search(r"%(?![0-9a-fA-F]{2})", encoded_name):
                            raise ValueError("Invalid filename encoding")
                        filename = unquote(encoded_name, errors="strict")
                    except ValueError as exc:
                        raise ApiError(400, "Unsafe filename") from exc
                    result = self.service.upload(parts[2], self.headers.get("X-BME-Source", ""),
                                                 filename, self.headers.get("Content-Type", ""), self.rfile, length)
                elif self.command == "POST" and path.startswith("/api/investigations/") and path.endswith("/geopackage"):
                    parts = path.strip("/").split("/")
                    if len(parts) != 4 or self.headers.get("Content-Type") not in ("application/geopackage+sqlite3", "application/octet-stream"):
                        raise ApiError(415, "GeoPackage binary content type required")
                    try:
                        length = int(self.headers.get("Content-Length", "-1"))
                        uncertainty = float(self.headers.get("X-BME-Uncertainty-M", "0"))
                    except ValueError as exc:
                        raise ApiError(400, "Invalid GeoPackage upload metadata") from exc
                    result = self.service.import_geopackage(
                        parts[2], self.rfile, length, self.headers.get("X-BME-Purpose", ""),
                        self.headers.get("X-BME-Region", ""), unquote(self.headers.get("X-BME-Source-Label", "")),
                        unquote(self.headers.get("X-BME-Table", "")), unquote(self.headers.get("X-BME-Justification", "Imported synthetic GeoPackage feature table")),
                        uncertainty)
                else:
                    if self.headers.get("Content-Type") != "application/json":
                        raise ApiError(415, "JSON content type required")
                    try:
                        length = int(self.headers.get("Content-Length", "-1"))
                    except ValueError:
                        raise ApiError(400, "Invalid content length")
                    if length < 0 or length > MAX_JSON:
                        raise ApiError(413, "Invalid JSON size")
                    try:
                        data = json.loads(self.rfile.read(length))
                    except (ValueError, UnicodeDecodeError):
                        raise ApiError(400, "Invalid JSON")
                    if not isinstance(data, dict):
                        raise ApiError(400, "JSON object required")
                    result = self.service.post(path, data) if self.command == "POST" else self.service.patch(path, data)
                self._send(201 if self.command == "POST" else 200, result)
            elif path == "/":
                page = (ROOT / "frontend" / "index.html").read_text()
                self._send(200, page, "text/html; charset=utf-8")
            elif path == "/app.js":
                self._send(200, (ROOT / "frontend" / "generated" / "app.js").read_bytes(), "text/javascript; charset=utf-8")
            elif path == "/geo.js":
                self._send(200, (ROOT / "frontend" / "generated" / "geo.js").read_bytes(), "text/javascript; charset=utf-8")
            elif path == "/probability.js":
                self._send(200, (ROOT / "frontend" / "generated" / "probability.js").read_bytes(), "text/javascript; charset=utf-8")
            elif path == "/official.js":
                self._send(200, (ROOT / "frontend" / "generated" / "official.js").read_bytes(), "text/javascript; charset=utf-8")
            elif path == "/style.css":
                self._send(200, (ROOT / "frontend" / "style.css").read_bytes(), "text/css; charset=utf-8")
            elif (match := re.fullmatch(r"/api/investigations/([^/]+)/official/export", path)):
                name, mime, content = self.service.official_export(match[1], urlsplit(self.path).query)
                self._send(200, content, mime, disposition=f'attachment; filename="{name}"')
            elif (match := re.fullmatch(r"/api/investigations/([^/]+)/assets/([^/]+)/content", path)):
                asset, content = self.service.asset_content(*match.groups())
                encoded = quote(asset["original_filename"], safe="")
                self._send(200, content, "application/octet-stream",
                           disposition=f"attachment; filename=original; filename*=UTF-8''{encoded}")
            else:
                self._send(200, self.service.get(self.path))
        except ApiError as exc:
            self._send(exc.code, {"error": exc.message})
        except (sqlite3.IntegrityError, TypeError, ValueError):
            self._send(400, {"error": "Invalid request or conflicting record"})
        except TimeoutError:
            self.close_connection = True
            try:
                self._send(408, {"error": "Request timed out"})
            except OSError:
                pass
        except OSError:
            self._send(500, {"error": "Local storage operation failed"})

    def do_GET(self):
        self._run()

    def do_POST(self):
        self._run(True)

    def do_PATCH(self):
        self._run(True)

    def do_DELETE(self):
        self._run(True)


class LimitedHTTPServer(ThreadingHTTPServer):
    """Cap request threads and close idle sockets after a short read timeout."""

    daemon_threads = True
    request_queue_size = 8

    def __init__(self, address, handler, max_connections=4, read_timeout=15):
        self._slots = threading.BoundedSemaphore(max_connections)
        self.read_timeout = read_timeout
        super().__init__(address, handler)

    def process_request(self, request, client_address):
        request.settimeout(self.read_timeout)
        if not self._slots.acquire(blocking=False):
            body = b'{"error":"Server busy; retry shortly"}'
            response = (
                b"HTTP/1.0 503 Service Unavailable\r\n"
                b"Content-Type: application/json\r\n"
                b"Cache-Control: no-store\r\n"
                b"Connection: close\r\n"
                + f"Content-Length: {len(body)}\r\n\r\n".encode() + body
            )
            try:
                request.settimeout(0.2)
                request.sendall(response)
            except OSError:
                pass
            finally:
                self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self._slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._slots.release()


def _bounded_int(env, key, default, low, high):
    try:
        value = int(env.get(key, str(default)))
    except ValueError as exc:
        raise ValueError(f"{key} must be an integer from {low} to {high}") from exc
    if not low <= value <= high:
        raise ValueError(f"{key} must be an integer from {low} to {high}")
    return value


def main():
    root = load_config()
    port = _bounded_int(os.environ, "BME_PORT", 8765, 1024, 65535)
    max_connections = _bounded_int(os.environ, "BME_MAX_CONNECTIONS", 4, 1, 16)
    read_timeout = _bounded_int(os.environ, "BME_READ_TIMEOUT_SECONDS", 15, 1, 120)
    with _single_instance(root):
        service = Service(root)
        access_code = secrets.token_urlsafe(32)
        handler = type("LocalHandler", (Handler,), {"service": service, "token": access_code, "port": port})
        try:
            server = LimitedHTTPServer(("127.0.0.1", port), handler, max_connections, read_timeout)
        except OSError as exc:
            raise SystemExit(f"Cannot bind 127.0.0.1:{port}; check whether the port is already in use") from exc
        print(f"BME synthetic development server: http://127.0.0.1:{port}/", flush=True)
        print(f"Local access code (enter in the browser): {access_code}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()


if __name__ == "__main__":
    main()
