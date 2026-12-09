"""Bounded, local Bayesian scenario calculations over virtual geographic cells.

All likelihood ratios and priors are explicit user assumptions. No external
observations, calibration data, or provider calls enter this engine.
"""
from __future__ import annotations

import json
import math
import re

MAX_SCENARIOS = 4
MAX_UPDATES = 6
MIN_LR = 0.0001
MAX_LR = 10000.0
ID = re.compile(r"[0-9a-f]{32}\Z")


class ProbabilityError(ValueError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def _number(value, name, low=0, high=1):
    if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
        raise ProbabilityError(f"Invalid {name}")
    return float(value)


def _sum_one(values, name):
    if not math.isclose(sum(values), 1.0, rel_tol=0, abs_tol=1e-9):
        raise ProbabilityError(f"{name} must add up to 1")


def _model_regions(db, inv, geographic_model_id, geo):
    if not isinstance(geographic_model_id, str) or not ID.fullmatch(geographic_model_id):
        raise ProbabilityError("Choose a saved map model")
    model = db.execute("SELECT * FROM geographic_models WHERE investigation_id=? AND id=?",
                       (inv, geographic_model_id)).fetchone()
    if model is None:
        raise ProbabilityError("Map model not found in this investigation", 404)
    if model["engine_version"] != geo.ENGINE_VERSION:
        raise ProbabilityError("Geographic engine changed; review the map model", 409)
    regions = [row["region"] for row in db.execute(
        "SELECT region FROM geographic_model_regions WHERE investigation_id=? AND model_id=? ORDER BY region",
        (inv, geographic_model_id))]
    if not regions:
        raise ProbabilityError("Map model has no regions", 409)
    return model, regions


def prepare_scenarios(db, inv, geographic_model_id, raw, geo):
    _, regions = _model_regions(db, inv, geographic_model_id, geo)
    if not isinstance(raw, list) or not 1 <= len(raw) <= MAX_SCENARIOS:
        raise ProbabilityError("Choose one to four ideas to compare")
    result, seen = [], set()
    for item in raw:
        if not isinstance(item, dict):
            raise ProbabilityError("Invalid idea entry")
        ident = item.get("hypothesis_id")
        if not isinstance(ident, str) or not ID.fullmatch(ident) or ident in seen:
            raise ProbabilityError("Choose distinct ideas in this investigation")
        if not db.execute("SELECT 1 FROM hypotheses WHERE investigation_id=? AND id=?", (inv, ident)).fetchone():
            raise ProbabilityError("Idea not found in this investigation", 404)
        seen.add(ident)
        weight = _number(item.get("prior_weight"), "starting idea share")
        if weight <= 0:
            raise ProbabilityError("Each idea needs a positive starting share")
        locations = item.get("location_priors")
        if not isinstance(locations, dict) or set(locations) != set(regions) | {"outside"}:
            raise ProbabilityError("Give each mapped part and outside area a starting share")
        locations = {key: _number(locations[key], f"starting share for {key}") for key in [*regions, "outside"]}
        _sum_one(locations.values(), "Location shares for each idea")
        result.append({"hypothesis_id": ident, "prior_weight": weight, "location_priors": locations})
    _sum_one((item["prior_weight"] for item in result), "Starting idea shares")
    return result


def prepare_updates(db, inv, scenarios, raw, geo):
    if not isinstance(raw, list) or len(raw) > MAX_UPDATES:
        raise ProbabilityError("Use no more than six evidence updates")
    ideas = {item["hypothesis_id"] for item in scenarios}
    result, seen_evidence, seen_sources, seen_groups = [], set(), set(), set()
    for item in raw:
        if not isinstance(item, dict):
            raise ProbabilityError("Invalid evidence update")
        evidence_id = item.get("evidence_id")
        if not isinstance(evidence_id, str) or not ID.fullmatch(evidence_id):
            raise ProbabilityError("Choose an evidence entry")
        evidence = db.execute("SELECT * FROM evidence WHERE investigation_id=? AND id=?", (inv, evidence_id)).fetchone()
        if evidence is None:
            raise ProbabilityError("Evidence not found in this investigation", 404)
        if evidence["kind"] == "unknown":
            raise ProbabilityError("Missing information cannot change a probability model")
        if evidence_id in seen_evidence or evidence["source_id"] in seen_sources:
            raise ProbabilityError("An evidence entry or source can be used only once per version")
        seen_evidence.add(evidence_id)
        seen_sources.add(evidence["source_id"])
        group = item.get("dependency_group")
        if not isinstance(group, str) or not 1 <= len(group.strip()) <= 100:
            raise ProbabilityError("Name the evidence dependency group")
        group = group.strip().casefold()
        if group in seen_groups:
            raise ProbabilityError("A dependency group can be used only once per version")
        seen_groups.add(group)
        note = item.get("independence_note")
        if not isinstance(note, str) or not 1 <= len(note.strip()) <= 2000:
            raise ProbabilityError("Explain the likelihood and possible overlap with other evidence")
        target = item.get("target")
        if target not in ("area", "outside"):
            raise ProbabilityError("Choose an area or outside as the evidence target")
        revision_id = item.get("annotation_revision_id")
        if target == "area":
            if not isinstance(revision_id, str) or not ID.fullmatch(revision_id):
                raise ProbabilityError("Choose an accepted map note version")
            revision = db.execute("SELECT * FROM geographic_annotation_revisions WHERE id=? AND investigation_id=?",
                                  (revision_id, inv)).fetchone()
            if revision is None:
                raise ProbabilityError("Map note not found in this investigation", 404)
            if revision["engine_version"] != geo.ENGINE_VERSION:
                raise ProbabilityError("Geographic engine changed; revise the map note", 409)
            latest = db.execute("SELECT MAX(version) FROM geographic_annotation_revisions WHERE investigation_id=? AND annotation_id=?",
                                (inv, revision["annotation_id"])).fetchone()[0]
            review = db.execute("SELECT decision FROM geographic_annotation_reviews WHERE revision_id=? ORDER BY created_at DESC,rowid DESC LIMIT 1",
                                (revision_id,)).fetchone()
            if (revision["version"] != latest or review is None or review["decision"] != "accept" or
                    revision["evidence_id"] != evidence_id or revision["kind"] == "unknown" or
                    json.loads(revision["geometry_json"])["type"] not in ("Polygon", "MultiPolygon")):
                raise ProbabilityError("Use a current accepted area note linked to this evidence", 409)
        elif revision_id is not None:
            raise ProbabilityError("Outside-area updates cannot use a map note")
        likelihoods = item.get("likelihoods")
        if not isinstance(likelihoods, dict) or set(likelihoods) != ideas:
            raise ProbabilityError("Give a likelihood ratio for every idea")
        likelihoods = {ident: _number(likelihoods[ident], "likelihood ratio", MIN_LR, MAX_LR) for ident in ideas}
        result.append({"evidence_id": evidence_id, "source_id": evidence["source_id"], "target": target,
                       "annotation_revision_id": revision_id, "dependency_group": group,
                       "independence_note": note.strip(), "likelihoods": likelihoods})
    return result


def _region_parts(db, inv, geographic_model_id, updates, geo):
    regions = db.execute("SELECT * FROM geographic_model_regions WHERE investigation_id=? AND model_id=? ORDER BY region",
                         (inv, geographic_model_id)).fetchall()
    region_names = {row["region"] for row in regions}
    for update in updates:
        if update["target"] == "area":
            revision = db.execute("SELECT region FROM geographic_annotation_revisions WHERE investigation_id=? AND id=?",
                                  (inv, update["annotation_revision_id"])).fetchone()
            if revision is None or revision["region"] not in region_names:
                raise ProbabilityError("Map note must be in a part included in the model", 400)
    result = {}
    for row in regions:
        primary = db.execute("SELECT * FROM investigation_boundaries WHERE investigation_id=? AND id=?",
                             (inv, row["boundary_id"])).fetchone()
        exclusions = db.execute(
            "SELECT b.* FROM geographic_model_exclusions x JOIN investigation_boundaries b ON b.id=x.boundary_id "
            "WHERE x.investigation_id=? AND x.model_id=? AND x.region=? ORDER BY b.id",
            (inv, geographic_model_id, row["region"])).fetchall()
        if primary is None:
            raise ProbabilityError("Saved map area is missing", 409)
        geo.model_region_metadata(
            db.execute("SELECT * FROM geographic_models WHERE id=?", (geographic_model_id,)).fetchone(),
            row, primary, exclusions)
        eligible = geo.eligible_geometry(primary, exclusions)
        pieces = [(eligible, 0)]
        for index, update in enumerate(updates):
            if update["target"] != "area":
                continue
            revision = db.execute("SELECT * FROM geographic_annotation_revisions WHERE investigation_id=? AND id=?",
                                  (inv, update["annotation_revision_id"])).fetchone()
            if revision is None or revision["engine_version"] != geo.ENGINE_VERSION:
                raise ProbabilityError("Saved map note geometry is unavailable or incompatible", 409)
            if revision["region"] != row["region"]:
                continue
            area = geo.reproject(geo.shape(json.loads(revision["geometry_json"])),
                                 "EPSG:4326", geo.REGIONS[row["region"]]["crs"])
            area = area.intersection(eligible)
            if area.is_empty:
                raise ProbabilityError("Map note does not overlap the modeled area", 400)
            next_pieces = []
            for geometry, mask in pieces:
                inside = geometry.intersection(area)
                outside = geometry.difference(area)
                if not inside.is_empty and inside.area > 0:
                    next_pieces.append((inside, mask | (1 << index)))
                if not outside.is_empty and outside.area > 0:
                    next_pieces.append((outside, mask))
            pieces = next_pieces
            if len(pieces) > 1 << MAX_UPDATES:
                raise ProbabilityError("Map update overlap is too complex", 413)
        result[row["region"]] = {"row": row, "primary": primary, "exclusions": exclusions,
                                 "eligible": eligible, "pieces": pieces}
    return result


def evaluate(db, inv, geographic_model_id, scenarios, updates, geo, include_parts=False):
    """Normalize joint idea/location mass after bounded likelihood operations."""
    _model_regions(db, inv, geographic_model_id, geo)
    parts = _region_parts(db, inv, geographic_model_id, updates, geo)
    hypothesis_mass = {item["hypothesis_id"]: 0.0 for item in scenarios}
    region_mass = {region: 0.0 for region in parts}
    outside_mass = 0.0
    density = {region: [] for region in parts}
    for region, part in parts.items():
        for geometry, mask in part["pieces"]:
            combined = 0.0
            for scenario in scenarios:
                ident = scenario["hypothesis_id"]
                factor = math.prod(update["likelihoods"][ident] for index, update in enumerate(updates)
                                   if update["target"] == "area" and mask & (1 << index))
                mass = scenario["prior_weight"] * scenario["location_priors"][region] * (
                    geometry.area / part["eligible"].area) * factor
                hypothesis_mass[ident] += mass
                region_mass[region] += mass
                combined += scenario["prior_weight"] * scenario["location_priors"][region] * factor / part["eligible"].area
            density[region].append((geometry, combined))
    for scenario in scenarios:
        ident = scenario["hypothesis_id"]
        factor = math.prod(update["likelihoods"][ident] for update in updates if update["target"] == "outside")
        mass = scenario["prior_weight"] * scenario["location_priors"]["outside"] * factor
        hypothesis_mass[ident] += mass
        outside_mass += mass
    normalizer = sum(hypothesis_mass.values())
    if not math.isfinite(normalizer) or normalizer <= 0:
        raise ProbabilityError("Evidence updates cannot be normalized", 409)
    summary = {
        "hypotheses": [{"hypothesis_id": item["hypothesis_id"], "starting_share": item["prior_weight"],
                        "result_share": hypothesis_mass[item["hypothesis_id"]] / normalizer}
                       for item in scenarios],
        "regions": [{"region": region,
                     "starting_share": sum(item["prior_weight"] * item["location_priors"][region] for item in scenarios),
                     "result_share": mass / normalizer}
                    for region, mass in region_mass.items()],
        "outside": {"starting_share": sum(item["prior_weight"] * item["location_priors"]["outside"] for item in scenarios),
                    "result_share": outside_mass / normalizer},
        "update_count": len(updates),
        "meaning": "Normalized conditional shares under entered priors and likelihood ratios; not calibrated containment probabilities",
    }
    if include_parts:
        return summary, parts, density, normalizer
    return summary


def cells(db, inv, geographic_model_id, scenarios, updates, geo, region, bounds):
    summary, parts, density, normalizer = evaluate(
        db, inv, geographic_model_id, scenarios, updates, geo, include_parts=True)
    if region not in parts:
        raise ProbabilityError("Part not in this map model", 404)
    model = db.execute("SELECT * FROM geographic_models WHERE id=?", (geographic_model_id,)).fetchone()
    part = parts[region]
    rows = geo.model_region_cells(model, part["row"], part["primary"], part["exclusions"], bounds)
    starting_mass = next(item["starting_share"] for item in summary["regions"] if item["region"] == region)
    starting_density = starting_mass / part["eligible"].area
    for row in rows:
        row["starting_share"] = row["effective_area_m2"] * starting_density
        row["outside_result_share"] = summary["outside"]["result_share"]
        geometry = geo.shape(row["projected_geometry"])
        row["result_share"] = sum(geometry.intersection(piece).area * weight for piece, weight in density[region]) / normalizer
        row["probability_model_meaning"] = summary["meaning"]
    return rows


def sensitivity(db, inv, geographic_model_id, scenarios, updates, geo):
    full = evaluate(db, inv, geographic_model_id, scenarios, updates, geo)
    baseline = evaluate(db, inv, geographic_model_id, scenarios, [], geo)
    omitted = []
    for index, update in enumerate(updates):
        result = evaluate(db, inv, geographic_model_id, scenarios, updates[:index] + updates[index + 1:], geo)
        omitted.append({"update_id": update["id"], "evidence_id": update["evidence_id"],
                        "hypotheses": result["hypotheses"], "regions": result["regions"],
                        "outside": result["outside"]})
    return {"full": full, "without_updates": baseline, "leave_one_out": omitted}
