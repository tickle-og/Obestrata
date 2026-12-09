"""Independent numeric and lifecycle checks for synthetic probability snapshots."""
import io
import math
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.app import ApiError, Service

try:
    import shapely  # noqa: F401
except ImportError:
    shapely = None


@unittest.skipUnless(shapely is not None, "Install requirements-geo.txt")
class ProbabilityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="bme-synthetic-probability-")
        self.addCleanup(self.temp.cleanup)
        self.app = Service(Path(self.temp.name))
        self.inv = self.app.post("/api/investigations", {"title": "Invented probability case"})["id"]
        self.base = f"/api/investigations/{self.inv}"
        self.h1 = self.app.post(self.base + "/hypotheses", {
            "statement": "Invented idea one", "test_criteria": "Compare the invented observations"})["id"]
        self.h2 = self.app.post(self.base + "/hypotheses", {
            "statement": "Invented idea two", "test_criteria": "Compare the invented observations"})["id"]
        self.source1, self.evidence1 = self.make_evidence("First")
        self.source2, self.evidence2 = self.make_evidence("Second")
        outer = {"type": "Polygon", "coordinates": [[[-105.05, 39.70], [-105.01, 39.70],
                 [-105.01, 39.74], [-105.05, 39.74], [-105.05, 39.70]]]}
        boundary = self.app.post(self.base + "/boundaries", {
            "region": "conus", "source_label": "Invented study area",
            "justification": "Synthetic math test", "uncertainty_m": 0, "geojson": outer})["id"]
        self.geographic_model = self.app.post(self.base + "/models", {
            "source_label": "Invented base map", "justification": "Synthetic math test",
            "resolution_m": 1000, "outside_reserve": 0.1,
            "regions": [{"region": "conus", "boundary_id": boundary, "weight": 1}]})["id"]
        self.scenarios = [
            {"hypothesis_id": self.h1, "prior_weight": 0.5,
             "location_priors": {"conus": 0.9, "outside": 0.1}},
            {"hypothesis_id": self.h2, "prior_weight": 0.5,
             "location_priors": {"conus": 0.9, "outside": 0.1}},
        ]

    def make_evidence(self, name):
        source = self.app.post(self.base + "/sources", {
            "title": f"Invented {name} source", "acquisition_method": "Created for math test"})["id"]
        asset = self.app.upload(self.inv, source, f"{name}.txt", "text/plain", io.BytesIO(b"synthetic"),
                                len(b"synthetic"))["id"]
        evidence = self.app.post(self.base + "/evidence", {
            "title": f"Invented {name} evidence", "source_id": source, "asset_id": asset,
            "classification": "synthetic", "kind": "observation",
            "provenance_note": "Synthetic fixture"})["id"]
        return source, evidence

    def root_model(self, updates=None):
        return self.app.post(self.base + "/probability-models", {
            "title": "Invented comparison", "reason": "Explicit starting assumptions",
            "geographic_model_id": self.geographic_model,
            "scenarios": self.scenarios, "updates": updates or []})["id"]

    def outside_update(self):
        return {"evidence_id": self.evidence1, "target": "outside",
                "annotation_revision_id": None, "dependency_group": "report one",
                "independence_note": "One invented independent report",
                "likelihoods": {self.h1: 2, self.h2: 1}}

    def area_update(self, revision_id):
        return {"evidence_id": self.evidence2, "target": "area",
                "annotation_revision_id": revision_id, "dependency_group": "report two",
                "independence_note": "Different invented source",
                "likelihoods": {self.h1: 4, self.h2: 1}}

    def assert_status(self, status, operation):
        with self.assertRaises(ApiError) as caught:
            operation()
        self.assertEqual(caught.exception.code, status)

    def test_square_starting_shares_use_comparison_priors_with_exclusion(self):
        primary = self.app.get(self.base + "/boundaries")[0]["id"]
        hole = {"type": "Polygon", "coordinates": [[[-105.042, 39.712], [-105.024, 39.712],
                [-105.024, 39.722], [-105.042, 39.722], [-105.042, 39.712]]]}
        exclusion = self.app.post(self.base + "/boundaries", {
            "region": "conus", "source_label": "Invented exclusion", "justification": "Synthetic",
            "uncertainty_m": 0, "geojson": hole})["id"]
        self.geographic_model = self.app.post(self.base + "/models", {
            "source_label": "Invented clipped map", "justification": "Synthetic",
            "resolution_m": 1000, "outside_reserve": 0.1,
            "regions": [{"region": "conus", "boundary_id": primary, "weight": 1,
                         "exclusion_ids": [exclusion]}]})["id"]
        self.scenarios[0]["location_priors"] = {"conus": 0.3, "outside": 0.7}
        self.scenarios[1]["location_priors"] = {"conus": 0.7, "outside": 0.3}
        comparison = self.root_model()
        detail = self.app.get(self.base + f"/models/{self.geographic_model}/regions/conus")
        x0, y0, x1, y1 = detail["projected_bounds"]
        squares = self.app.get(self.base + f"/probability-models/{comparison}/regions/conus/cells"
                               f"?xmin={x0}&ymin={y0}&xmax={x1}&ymax={y1}")
        self.assertTrue(any(row["effective_area_m2"] < row["nominal_area_m2"] for row in squares))
        for square in squares:
            self.assertAlmostEqual(square["starting_share"], square["result_share"], places=12)
        self.assertAlmostEqual(sum(row["starting_share"] for row in squares), 0.5)
        self.assertAlmostEqual(sum(row["prior_probability"] for row in squares), 0.9)

    def test_engine_revalidation_creates_linked_current_versions_atomically(self):
        from backend import geography
        model = self.root_model([self.outside_update()])
        path = self.base + f"/probability-models/{model}"
        old = self.app.get(path)
        boundary = self.app.get(self.base + "/boundaries")[0]
        with patch.object(geography, "ENGINE_VERSION", "synthetic-new-engine"):
            self.assert_status(409, lambda: self.app.get(path))
            self.assertTrue(self.app.get(self.base + "/probability-models")[0]["needs_revalidation"])
            result = self.app.post(path + "/revalidate", {})
            self.assertAlmostEqual(result["areas"][0]["difference_m2"], 0)
            new = self.app.get(self.base + f"/probability-models/{result['id']}")
            self.assertEqual(new["model"]["parent_id"], model)
            self.assertNotEqual(new["model"]["geographic_model_id"], self.geographic_model)
            self.assertEqual(new["summary"], old["summary"])
            self.assert_status(409, lambda: self.app.get(path))
            self.assert_status(409, lambda: self.app.post(path + "/revalidate", {}))
            self.assertIn(boundary["id"], [row["id"] for row in self.app.get(self.base + "/boundaries")])
        self.assertEqual(self.app.get(path), old)

    def test_exact_outside_update_and_reversible_version(self):
        root = self.root_model()
        root_detail = self.app.get(self.base + f"/probability-models/{root}")
        self.assertEqual(root_detail["summary"]["outside"]["result_share"], 0.1)
        revised = self.app.post(self.base + f"/probability-models/{root}/versions", {
            "title": "Invented outside update", "reason": "Apply one synthetic likelihood",
            "add_updates": [self.outside_update()]})["id"]
        detail = self.app.get(self.base + f"/probability-models/{revised}")
        summary = detail["summary"]
        expected_normalizer = 1.05
        self.assertTrue(math.isclose(summary["hypotheses"][0]["result_share"], 0.55 / expected_normalizer))
        self.assertTrue(math.isclose(summary["hypotheses"][1]["result_share"], 0.50 / expected_normalizer))
        self.assertTrue(math.isclose(summary["outside"]["result_share"], 0.15 / expected_normalizer))
        self.assertTrue(math.isclose(summary["regions"][0]["result_share"], 0.90 / expected_normalizer))
        self.assertTrue(math.isclose(sum(x["result_share"] for x in summary["hypotheses"]), 1))
        self.assertTrue(math.isclose(summary["outside"]["result_share"] +
                                     sum(x["result_share"] for x in summary["regions"]), 1))
        sensitivity = self.app.get(self.base + f"/probability-models/{revised}/sensitivity")
        self.assertEqual(len(sensitivity["leave_one_out"]), 1)
        self.assertTrue(math.isclose(sensitivity["leave_one_out"][0]["outside"]["result_share"], 0.1))
        removed = self.app.post(self.base + f"/probability-models/{revised}/versions", {
            "title": "Invented reversal", "reason": "Remove the update",
            "remove_update_ids": [detail["updates"][0]["id"]]})["id"]
        self.assertEqual(self.app.get(self.base + f"/probability-models/{removed}")["summary"]["update_count"], 0)
        self.assertEqual(self.app.get(self.base + f"/probability-models/{revised}")["summary"]["update_count"], 1)
        self.assertEqual(self.app.get(self.base + f"/probability-models/{root}")["summary"]["update_count"], 0)

    def test_accepted_area_update_cells_and_dependency_gates(self):
        polygon = {"type": "Polygon", "coordinates": [[[-105.05, 39.70], [-105.03, 39.70],
                   [-105.03, 39.74], [-105.05, 39.74], [-105.05, 39.70]]]}
        note = self.app.post(self.base + "/annotations", {
            "title": "Invented left half", "note": "Synthetic observation", "correlation_note": "",
            "region": "conus", "kind": "observation", "proposed_effect": "none",
            "source_id": self.source2, "evidence_id": self.evidence2, "geojson": polygon})
        root = self.root_model()
        self.assert_status(409, lambda: self.app.post(self.base + f"/probability-models/{root}/versions", {
            "title": "Unreviewed", "reason": "Must fail",
            "add_updates": [self.area_update(note["revision_id"])]}))
        self.app.post(self.base + f"/annotations/{note['id']}/reviews", {
            "decision": "accept", "note": "Invented area checked"})
        revised = self.app.post(self.base + f"/probability-models/{root}/versions", {
            "title": "Invented area update", "reason": "Use reviewed synthetic area",
            "add_updates": [self.area_update(note["revision_id"])]})["id"]
        detail = self.app.get(self.base + f"/probability-models/{revised}")
        self.assertGreater(detail["summary"]["regions"][0]["result_share"], 0.9)
        geographic = self.app.get(self.base + f"/models/{self.geographic_model}/regions/conus")
        x0, y0, x1, y1 = geographic["projected_bounds"]
        cells = self.app.get(self.base + f"/probability-models/{revised}/regions/conus/cells?xmin={x0}&ymin={y0}&xmax={x1}&ymax={y1}")
        self.assertTrue(cells)
        self.assertTrue(math.isclose(sum(cell["result_share"] for cell in cells),
                                     detail["summary"]["regions"][0]["result_share"], rel_tol=1e-9))
        self.assertTrue(any(cell["result_share"] > cell["prior_probability"] for cell in cells))
        self.assert_status(400, lambda: self.app.post(self.base + f"/probability-models/{revised}/versions", {
            "title": "Duplicate", "reason": "Must fail", "add_updates": [self.area_update(note["revision_id"])]}))
        second = {**self.outside_update(), "dependency_group": "report two"}
        self.assert_status(400, lambda: self.app.post(self.base + f"/probability-models/{revised}/versions", {
            "title": "Correlated", "reason": "Must fail", "add_updates": [second]}))
        self.app.patch(self.base + f"/annotations/{note['id']}", {
            "title": "Invented left half revised", "note": "New version", "correlation_note": "",
            "region": "conus", "kind": "observation", "proposed_effect": "none",
            "source_id": self.source2, "evidence_id": self.evidence2, "geojson": polygon})
        self.assert_status(409, lambda: self.app.post(self.base + f"/probability-models/{root}/versions", {
            "title": "Stale", "reason": "Must fail", "add_updates": [self.area_update(note["revision_id"])]}))
        self.assertEqual(self.app.get(self.base + f"/probability-models/{revised}")["summary"]["update_count"], 1)

    def test_invalid_priors_likelihoods_and_cross_workspace_references(self):
        bad = [dict(item) for item in self.scenarios]
        bad[0]["prior_weight"] = 0.6
        self.assert_status(400, lambda: self.app.post(self.base + "/probability-models", {
            "title": "Bad", "reason": "Bad", "geographic_model_id": self.geographic_model,
            "scenarios": bad}))
        wrong = {**self.outside_update(), "likelihoods": {self.h1: 0, self.h2: 1}}
        self.assert_status(400, lambda: self.root_model([wrong]))
        other = self.app.post("/api/investigations", {"title": "Other invented case"})["id"]
        self.assert_status(404, lambda: self.app.post(f"/api/investigations/{other}/probability-models", {
            "title": "Wrong", "reason": "Wrong", "geographic_model_id": self.geographic_model,
            "scenarios": self.scenarios}))

    def test_synthetic_bayesian_calibration_identity(self):
        # In a two-idea toy world, P(E|H1)=0.8 and P(E|H2)=0.2.
        # Averaging the two possible posteriors by predictive outcome frequency
        # must recover the 0.5 starting share. This verifies normalization;
        # it does not establish empirical calibration for real investigations.
        scenarios = [{**row, "location_priors": {"conus": 0, "outside": 1}} for row in self.scenarios]
        shares = []
        for label, likelihoods in (("E", {self.h1: 0.8, self.h2: 0.2}),
                                   ("not E", {self.h1: 0.2, self.h2: 0.8})):
            model = self.app.post(self.base + "/probability-models", {
                "title": f"Invented outcome {label}", "reason": "Synthetic enumeration",
                "geographic_model_id": self.geographic_model, "scenarios": scenarios,
                "updates": [{**self.outside_update(), "likelihoods": likelihoods}]})["id"]
            shares.append(self.app.get(self.base + f"/probability-models/{model}")["summary"]["hypotheses"][0]["result_share"])
        self.assertTrue(math.isclose(shares[0], 0.8))
        self.assertTrue(math.isclose(shares[1], 0.2))
        self.assertTrue(math.isclose(0.5 * shares[0] + 0.5 * shares[1], 0.5))
