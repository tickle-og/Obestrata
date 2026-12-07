"""Synthetic reviewed map-note lifecycle and exclusion gates."""
import sqlite3
import tempfile
import unittest
from pathlib import Path

from backend.app import ApiError, Service

try:
    import shapely  # noqa: F401
except ImportError:
    shapely = None


@unittest.skipUnless(shapely is not None, "Install requirements-geo.txt")
class MapAnnotationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="bme-synthetic-annotations-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.app = Service(self.root)
        self.inv = self.app.post("/api/investigations", {"title": "Invented map case"})["id"]
        self.base = f"/api/investigations/{self.inv}"
        self.source = self.app.post(self.base + "/sources", {
            "title": "Invented source", "creator": "", "locator": "", "acquisition_method": "Made for tests"
        })["id"]
        self.area = {"type": "Polygon", "coordinates": [[[-105.04, 39.71], [-105.03, 39.71],
                     [-105.03, 39.72], [-105.04, 39.72], [-105.04, 39.71]]]}
        self.payload = {"region": "conus", "title": "Invented small area", "note": "Unverified example",
                        "correlation_note": "Same invented report as another note",
                        "kind": "claim", "proposed_effect": "exclude", "geojson": self.area,
                        "source_id": self.source}

    def assert_status(self, code, operation):
        with self.assertRaises(ApiError) as caught:
            operation()
        self.assertEqual(caught.exception.code, code)

    def test_review_revision_exclusion_and_withdrawal(self):
        annotation = self.app.post(self.base + "/annotations", self.payload)
        ident = annotation["id"]
        self.assertEqual(annotation["review_state"], "unreviewed")
        self.assertEqual(self.app.get(self.base + "/annotations")[0]["review_state"], "unreviewed")
        self.assert_status(409, lambda: self.app.post(self.base + f"/annotations/{ident}/promote-exclusion", {}))
        self.app.post(self.base + f"/annotations/{ident}/reviews", {"decision": "accept", "note": "Reviewed synthetic area"})
        exclusion = self.app.post(self.base + f"/annotations/{ident}/promote-exclusion", {})["id"]
        self.assertEqual(exclusion, self.app.post(self.base + f"/annotations/{ident}/promote-exclusion", {})["id"])
        main = self.app.post(self.base + "/boundaries", {"region": "conus", "source_label": "Main invented area",
            "justification": "Synthetic only", "uncertainty_m": 0,
            "geojson": {"type": "Polygon", "coordinates": [[[-105.05, 39.70], [-105.00, 39.70],
                        [-105.00, 39.74], [-105.05, 39.74], [-105.05, 39.70]]]}})["id"]
        model = {"source_label": "Test model", "justification": "Synthetic comparison", "resolution_m": 1000,
                 "outside_reserve": 0.1, "regions": [{"region": "conus", "boundary_id": main,
                 "exclusion_ids": [exclusion], "weight": 1}]}
        self.app.post(self.base + "/models", model)
        self.app.post(self.base + f"/annotations/{ident}/reviews", {"decision": "withdraw", "note": "Example withdrawn"})
        self.assert_status(400, lambda: self.app.post(self.base + "/models", model))
        revision = self.app.patch(self.base + f"/annotations/{ident}", {**self.payload, "note": "Revised example"})
        self.assertEqual(revision["version"], 2)
        detail = self.app.get(self.base + f"/annotations/{ident}")
        self.assertEqual(detail["review_state"], "unreviewed")
        self.assertEqual(detail["latest"]["correlation_note"], "Same invented report as another note")
        self.assertEqual(len(detail["revisions"]), 2)
        self.assertEqual(len(detail["reviews"]), 2)
        self.assert_status(400, lambda: self.app.post(self.base + "/models", model))
        offered = next(row for row in self.app.get(self.base + "/boundaries") if row["id"] == exclusion)
        self.assertFalse(offered["available_for_model"])
        with sqlite3.connect(self.root / "bme.sqlite3") as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM investigation_boundaries WHERE annotation_revision_id IS NOT NULL").fetchone()[0], 1)

    def test_missing_conflicting_and_cross_workspace_information(self):
        for kind in ("unknown", "contradiction"):
            self.assert_status(400, lambda: self.app.post(self.base + "/annotations", {**self.payload, "kind": kind}))
            note = self.app.post(self.base + "/annotations", {**self.payload, "kind": kind,
                "proposed_effect": "none", "geojson": {"type": "Point", "coordinates": [-105.02, 39.72]}})
            self.assert_status(409, lambda: self.app.post(self.base + f"/annotations/{note['id']}/promote-exclusion", {}))
        other = self.app.post("/api/investigations", {"title": "Other invented case"})["id"]
        self.assert_status(404, lambda: self.app.post(f"/api/investigations/{other}/annotations", self.payload))
        self.assert_status(400, lambda: self.app.post(self.base + "/annotations", {**self.payload,
            "geojson": {"type": "Point", "coordinates": [-105.02, 39.72]}}))
