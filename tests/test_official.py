"""Synthetic end-to-end checks for official-source investigation records."""
import io
import json
import sqlite3
import tempfile
import unittest
import zipfile
from pathlib import Path

from backend.app import ApiError, Service, connect


def box(w, s, e, n):
    return {"type": "Polygon", "coordinates": [[[w, s], [e, s], [e, n], [w, n], [w, s]]]}


class OfficialWorkspaceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="bme-synthetic-official-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.service = Service(self.root)
        self.inv = self.service.post("/api/investigations", {"title": "Invented workspace"})["id"]
        self.base = f"/api/investigations/{self.inv}/official"

    def post(self, path, **data):
        return self.service.post(self.base + "/" + path, data)

    def get(self, path=""):
        return self.service.get(self.base + path)

    def source_and_capture(self, trust="official_site", text=b"First invented statement."):
        source = self.post("sources", title="Invented source", trust=trust)["id"]
        return source, self.capture(source, text)

    def capture(self, source, text):
        asset = self.service.upload(self.inv, source, "synthetic.txt", "text/plain", io.BytesIO(text), len(text))["id"]
        return self.post("captures", asset_id=asset, source_date="2026-01-02")["id"]

    def fact(self, capture, category="statement"):
        return self.post("facts", title="Invented statement", statement="Synthetic paraphrase",
                         excerpt="Invented passage", locator="Line 1", capture_id=capture,
                         publish=True, category=category)["id"]

    def assert_status(self, code, operation):
        with self.assertRaises(ApiError) as context:
            operation()
        self.assertEqual(context.exception.code, code)

    def test_capture_diff_facts_and_authority_are_scoped_and_versioned(self):
        source, first = self.source_and_capture(text=b"Same line\nOld invented line\n")
        updated = self.capture(source, b"Same line\nNew invented line\n")
        detail = self.get("/captures/" + updated)
        self.assertEqual(detail["previous_id"], first)
        self.assertEqual(detail["diff"], [{"kind": "removed", "text": "Old invented line"},
                                          {"kind": "added", "text": "New invented line"}])
        self.post("sources/" + source, title="Other invented edition", trust="community", edition="Hardcover")
        other_edition = self.capture(source, b"Another invented edition")
        self.assertIsNone(self.get("/captures/" + other_edition)["previous_id"])
        self.assertEqual(self.get("/captures/" + first)["capture"]["trust"], "official_site")
        official = self.fact(first)
        unofficial = self.fact(other_edition)
        data = dict(title="Invented map", kind="map", geometry=box(-106, 39, -104, 41))
        self.assert_status(409, lambda: self.post("rules", fact_id=unofficial, **data))
        linked_source = self.post("sources", title="Invented cited item", trust="creator",
                                  linked_from=first, link_note="Invented link around line 1")["id"]
        linked = self.fact(self.capture(linked_source, b"Invented cited item"))
        self.assertTrue(self.post("rules", fact_id=linked, **data)["id"])
        self.assertTrue(self.post("rules", fact_id=official, **data)["id"])
        self.assert_status(409, lambda: self.post("facts/" + official, title="Replace it"))
        draft = self.post("facts", title="Draft fact")["id"]
        self.post("facts/" + draft, title="Draft complied", statement="Invented content", locator="Field note",
                  source_id=source, publish=True)
        other = self.service.post("/api/investigations", {"title": "Other invented workspace"})["id"]
        self.assert_status(404, lambda: self.service.get(f"/api/investigations/{other}/official/captures/{first}"))

    def test_saved_html_is_inert_and_the_original_is_kept(self):
        source, first = self.source_and_capture()
        original = b'<html><head><title>Ignore this</title></head><body><p>Synthetic text.</p><script>ignore()</script><p>Second &amp; third.</p></body></html>'
        asset = self.service.upload(self.inv, source, "invented.html", "application/octet-stream",
                                    io.BytesIO(original), len(original))["id"]
        self.assertEqual(self.get()["uncatalogued_originals"][0]["id"], asset)
        capture = self.post("captures", asset_id=asset)["id"]
        self.assertEqual(self.get("/captures/" + capture)["text"], "Synthetic text.\nSecond & third.")
        self.assertEqual(self.service.asset_content(self.inv, asset)[1], original)
        self.assertEqual(self.get()["uncatalogued_originals"], [])

    def test_rule_activation_rechecks_place_and_preserves_earlier_results(self):
        source, capture = self.source_and_capture()
        fact = self.fact(capture)
        point = self.post("places", title="Invented pin", geometry={"type": "Point", "coordinates": [-105, 40]})["id"]
        area = self.post("places", title="Invented area", geometry=box(-105.2, 39.9, -104.8, 40.1))["id"]
        self.assertEqual(self.get("/places/" + point)["checks"]["search"]["status"], "unknown")
        self.assert_status(400, lambda: self.post("rules", title="Broken", fact_id=fact, kind="map", geometry={}))
        rule = self.post("rules", title="Invented search window", fact_id=fact, kind="map",
                         geometry=box(-105.5, 39.5, -104.5, 40.5))["id"]
        result = self.post(f"rules/{rule}/activate", note="Verified invented geometry")
        self.assertEqual({row["after"] for row in result["changes"]}, {"pass"})
        exclusion = self.post("rules", title="Invented exclusion", fact_id=fact, kind="exclude",
                              geometry=box(-105.1, 39.8, -104.9, 40.2))["id"]
        result = self.post(f"rules/{exclusion}/activate", note="Verified invented exclusion")
        self.assertEqual({row["after"] for row in result["changes"]}, {"fail", "unknown"})
        check = self.get("/places/" + area)["checks"]["search"]
        self.assertEqual(check["status"], "unknown")
        self.assertIn("eligible_geometry", check)
        self.assertEqual(self.get("/places/" + point)["checks"]["search"]["status"], "fail")
        distance = self.post("rules", title="Invented distance exclusion", fact_id=fact, kind="distance",
                             geometry=box(-105.1, 39.8, -104.9, 40.2))["id"]
        self.post(f"rules/{distance}/activate", note="Checked invented exclusion wording")
        self.assertEqual(self.get("/places/" + point)["checks"]["distance"]["status"], "fail")
        self.post(f"places/{point}/assessments", kind="ownership", status="pass", source_id=source,
                  checked_on="2026-01-03", note="Synthetic parcel evidence")
        detail = self.get("/places/" + point)
        self.assertEqual(detail["checks"]["ownership"]["status"], "pass")
        self.assertEqual(detail["checks"]["access"]["status"], "unknown")
        self.post("places/" + point, title="Moved invented pin", geometry={"type": "Point", "coordinates": [-105.3, 40]})
        self.assertEqual(self.get("/places/" + point)["checks"]["ownership"]["status"], "unknown")
        self.assertEqual(self.get("/places/" + point)["checks"]["search"]["status"], "pass")
        self.assertEqual(self.get("/places/" + point)["checks"]["distance"]["status"], "unknown")
        with connect(self.root) as db:
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("DELETE FROM official_rule_activations WHERE rule_id=?", (rule,))

    def test_reviewed_clue_and_visit_track_export(self):
        source, capture = self.source_and_capture()
        solved, checkpoint = self.fact(capture, "solved"), self.fact(capture, "checkpoint")
        clue = self.post("clues", title="Invented riddle", solved_fact_id=solved)["id"]
        idea = self.post("ideas", title="Invented reading", test_criteria="Check invented record",
                         clue_id=clue, checkpoint_fact_id=checkpoint, checkpoint_reason="Invented relationship")["id"]
        self.post(f"ideas/{idea}/facts", fact_id=solved, relation="challenges")
        place = self.post("places", title="Invented pin", geometry={"type": "Point", "coordinates": [-105, 40]})["id"]
        self.post(f"places/{place}/ideas", idea_id=idea)
        original = b'<gpx version="1.1"><trk><trkseg><trkpt lat="40" lon="-105"/><trkpt lat="40.1" lon="-105"/></trkseg></trk></gpx>'
        asset = self.service.upload(self.inv, source, "invented.gpx", "application/octet-stream",
                                    io.BytesIO(original), len(original))["id"]
        self.post(f"places/{place}/visits", asset_id=asset, visited_on="2026-01-04", route="Invented path",
                  coverage="Invented area searched", conditions="Invented weather", outcome="nothing_found",
                  checklist=["search"])
        detail = self.get("/places/" + place)
        self.assertEqual(detail["visits"][0]["outcome"], "nothing_found")
        self.assertTrue(json.loads(detail["visits"][0]["checklist_json"])["search"]["reviewed_for_visit"])
        self.assertIn(b"<LineString>", self.service.official_export(self.inv, f"format=kml&place={place}")[2])
        self.assertIn(b"Invented statement", self.service.official_export(self.inv, "format=csv")[2])
        with zipfile.ZipFile(io.BytesIO(self.service.official_export(self.inv, "format=zip")[2])) as bundle:
            self.assertEqual(bundle.read(f"originals/{asset}.blob"), original)
            self.assertIn("records/fact_links.csv", bundle.namelist())
            self.assertIn("manifest.json", bundle.namelist())

    def test_migration_9_is_atomic_and_preserves_version_8(self):
        directory = Path(__file__).resolve().parents[1] / "backend"
        migration = (directory / "009_official_workspace.sql").read_text()
        with tempfile.TemporaryDirectory(prefix="bme-synthetic-v8-") as tmp:
            root = Path(tmp)
            with sqlite3.connect(root / "bme.sqlite3") as db:
                for script in sorted(directory.glob("00[1-8]_*.sql")):
                    db.executescript(script.read_text())
                db.execute("INSERT INTO investigations (id,title,objective,created_at) VALUES (?,?,?,?)",
                           ("a" * 32, "Invented version 8", "", 1))
            db = connect(root)
            with self.assertRaises(sqlite3.OperationalError):
                db.executescript(migration.replace("COMMIT;", "SELECT missing_function();\nCOMMIT;"))
            db.close()
            with connect(root) as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 8)
                self.assertEqual(db.execute("SELECT count(*) FROM sqlite_schema WHERE name LIKE 'official_%'").fetchone()[0], 0)
            restored = Service(root)
            self.assertEqual(restored.get("/api/investigations")[0]["title"], "Invented version 8")
            with connect(root) as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 9)
                self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
