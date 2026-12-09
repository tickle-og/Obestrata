import hashlib
import http.client
import io
import json
import os
import socket
import sqlite3
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote

from backend.app import ApiError, Handler, LimitedHTTPServer, Service, _bounded_int, _single_instance, connect, load_config


class AppTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="bme-synthetic-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.service = Service(self.root)

    def test_config_fails_closed_and_rejects_links(self):
        env = {"RESEARCH_DATA_DIR": str(self.root), "RESEARCH_PRIVACY_MODE": "local",
               "ALLOW_EXTERNAL_AI_DATA": "false", "ALLOW_EXTERNAL_GEOCODING": "false",
               "ALLOW_EXTERNAL_TELEMETRY": "false", "BME_SYNTHETIC_ONLY": "true"}
        self.assertEqual(load_config(env), self.root)
        for key, value in (("ALLOW_EXTERNAL_AI_DATA", "true"), ("BME_SYNTHETIC_ONLY", "false"), ("RESEARCH_PRIVACY_MODE", "unknown")):
            bad = dict(env, **{key: value})
            with self.assertRaises(ValueError): load_config(bad)
        with self.assertRaises(ValueError): load_config({})
        env["RESEARCH_DATA_DIR"] = str(Path("/home/example/private-research"))
        with self.assertRaises(ValueError): load_config(env)
        env["RESEARCH_DATA_DIR"] = str(self.root / ".." / self.root.name)
        with self.assertRaises(ValueError): load_config(env)
        link = self.root.parent / (self.root.name + "-link")
        link.symlink_to(self.root, target_is_directory=True)
        self.addCleanup(link.unlink)
        env["RESEARCH_DATA_DIR"] = str(link)
        with self.assertRaises(ValueError): load_config(env)

    def test_database_symlink_is_rejected_before_open(self):
        with tempfile.TemporaryDirectory(prefix="bme-synthetic-link-") as tmp:
            root = Path(tmp)
            (root / "bme.sqlite3").symlink_to(self.root / "bme.sqlite3")
            with self.assertRaisesRegex(ValueError, "symbolic link"):
                connect(root)

    def test_workflow_persistence_isolation_and_integrity(self):
        s = self.service
        inv = s.post("/api/investigations", {"title": "Synthetic case", "objective": "Test"})["id"]
        other = s.post("/api/investigations", {"title": "Other synthetic case"})["id"]
        source = s.post(f"/api/investigations/{inv}/sources", {"title": "Invented note", "acquisition_method": "Created for test"})["id"]
        body = b"This is synthetic test evidence.\n"
        asset = s.upload(inv, source, "fixture.txt", "text/plain", io.BytesIO(body), len(body))
        self.assertEqual(asset["sha256"], hashlib.sha256(body).hexdigest())
        stored = self.root / "workspaces" / inv / "assets" / (asset["id"] + ".blob")
        self.assertEqual(stored.read_bytes(), body)
        wrong_source = s.post(f"/api/investigations/{inv}/sources", {"title": "Second invented note", "acquisition_method": "Created for test"})["id"]
        with self.assertRaises(ApiError):
            s.post(f"/api/investigations/{inv}/evidence", {"source_id": wrong_source, "asset_id": asset["id"], "title": "Wrong source", "provenance_note": "Synthetic"})
        ev = s.post(f"/api/investigations/{inv}/evidence", {"source_id": source, "asset_id": asset["id"], "title": "Test observation", "classification": "synthetic", "kind": "observation", "provenance_note": "From invented note"})["id"]
        hyp = s.post(f"/api/investigations/{inv}/hypotheses", {"statement": "Invented proposition", "test_criteria": "Check sample"})["id"]
        for relation in ("supports", "contradicts"):
            another = s.post(f"/api/investigations/{inv}/evidence", {"source_id": source, "asset_id": asset["id"], "title": f"Test {relation}", "provenance_note": "Synthetic", "kind": "inference"})["id"]
            s.post(f"/api/investigations/{inv}/links", {"evidence_id": another, "hypothesis_id": hyp, "relation": relation})
        self.assertTrue(s.get(f"/api/investigations/{inv}/assets/{asset['id']}/verify")["matches"])
        with self.assertRaises(ApiError): s.get(f"/api/investigations/{other}/assets/{asset['id']}/verify")
        with self.assertRaises(ApiError): s.post(f"/api/investigations/{other}/links", {"evidence_id": ev, "hypothesis_id": hyp, "relation": "supports"})
        with self.assertRaises(ApiError): s.post("/api/provider-requests", {"provider": "example"})
        restarted = Service(self.root)
        self.assertEqual(len(restarted.get(f"/api/investigations/{inv}/links")), 2)
        self.assertEqual(len(restarted.get("/api/investigations")), 2)
        stored.write_bytes(b"tampered")
        self.assertFalse(restarted.get(f"/api/investigations/{inv}/assets/{asset['id']}/verify")["matches"])
        with connect(self.root) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 8)

    def test_migrations_are_atomic_and_adopt_complete_legacy_schema(self):
        migration_dir = Path(__file__).resolve().parents[1] / "backend"
        first = (migration_dir / "001_initial.sql").read_text()
        second = (migration_dir / "002_import_journal.sql").read_text()
        third = (migration_dir / "003_reviews_audit.sql").read_text()
        fourth = (migration_dir / "004_record_changes.sql").read_text()
        fifth = (migration_dir / "005_geographic_foundation.sql").read_text()
        sixth = (migration_dir / "006_broad_geography.sql").read_text()
        seventh = (migration_dir / "007_geographic_annotations.sql").read_text()
        eighth = (migration_dir / "008_probability_engine.sql").read_text()
        with tempfile.TemporaryDirectory(prefix="bme-synthetic-migration-") as tmp:
            root = Path(tmp)
            db_path = root / "bme.sqlite3"
            db = sqlite3.connect(db_path)
            with self.assertRaises(sqlite3.OperationalError):
                db.executescript(first.replace("COMMIT;", "SELECT missing_function();\nCOMMIT;"))
            db.close()  # An interrupted connection rolls the uncommitted schema back.
            with sqlite3.connect(db_path) as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 0)
                self.assertEqual(db.execute("SELECT COUNT(*) FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%'").fetchone()[0], 0)
                db.executescript(first.replace("PRAGMA user_version=1;", ""))
                db.execute("INSERT INTO investigations VALUES (?,?,?,?)", ("a" * 32, "Synthetic legacy case", "Test", 1))
                db.commit()
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 0)
            Service(root)
            with sqlite3.connect(db_path) as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 8)
                self.assertEqual(db.execute("SELECT COUNT(*) FROM sqlite_schema WHERE name='asset_imports'").fetchone()[0], 1)
                self.assertEqual(db.execute("SELECT title FROM investigations").fetchone()[0], "Synthetic legacy case")
        with tempfile.TemporaryDirectory(prefix="bme-synthetic-migration-v3-") as tmp:
            root = Path(tmp)
            db_path = root / "bme.sqlite3"
            db = sqlite3.connect(db_path)
            db.executescript(first)
            db.executescript(second)
            with self.assertRaises(sqlite3.OperationalError):
                db.executescript(third.replace("COMMIT;", "SELECT missing_function();\nCOMMIT;"))
            db.close()
            with sqlite3.connect(db_path) as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 2)
                self.assertEqual(db.execute("SELECT COUNT(*) FROM sqlite_schema WHERE name='audit_events'").fetchone()[0], 0)
            Service(root)
            with sqlite3.connect(db_path) as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 8)
        with tempfile.TemporaryDirectory(prefix="bme-synthetic-migration-v4-") as tmp:
            root = Path(tmp)
            db_path = root / "bme.sqlite3"
            db = sqlite3.connect(db_path)
            db.executescript(first)
            db.executescript(second)
            db.executescript(third)
            with self.assertRaises(sqlite3.OperationalError):
                db.executescript(fourth.replace("COMMIT;", "SELECT missing_function();\nCOMMIT;"))
            db.close()
            with sqlite3.connect(db_path) as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 3)
                self.assertEqual(db.execute("SELECT COUNT(*) FROM sqlite_schema WHERE name='record_history'").fetchone()[0], 0)
            Service(root)
            with sqlite3.connect(db_path) as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 8)
        with tempfile.TemporaryDirectory(prefix="bme-synthetic-migration-v5-") as tmp:
            root = Path(tmp)
            db_path = root / "bme.sqlite3"
            db = sqlite3.connect(db_path)
            for script in (first, second, third, fourth):
                db.executescript(script)
            with self.assertRaises(sqlite3.OperationalError):
                db.executescript(fifth.replace("COMMIT;", "SELECT missing_function();\nCOMMIT;"))
            db.close()
            with sqlite3.connect(db_path) as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 4)
                self.assertEqual(db.execute("SELECT COUNT(*) FROM sqlite_schema WHERE name='geographic_grids'").fetchone()[0], 0)
            Service(root)
            with sqlite3.connect(db_path) as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 8)
        with tempfile.TemporaryDirectory(prefix="bme-synthetic-migration-v6-") as tmp:
            root = Path(tmp)
            db_path = root / "bme.sqlite3"
            db = sqlite3.connect(db_path)
            for script in (first, second, third, fourth, fifth):
                db.executescript(script)
            with self.assertRaises(sqlite3.OperationalError):
                db.executescript(sixth.replace("COMMIT;", "SELECT missing_function();\nCOMMIT;"))
            db.close()
            with sqlite3.connect(db_path) as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 5)
                self.assertEqual(db.execute("SELECT COUNT(*) FROM sqlite_schema WHERE name='geographic_models'").fetchone()[0], 0)
                self.assertEqual([row[1] for row in db.execute("PRAGMA table_info(investigation_boundaries)")].count("source_format"), 0)
            Service(root)
            with sqlite3.connect(db_path) as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 8)
        with tempfile.TemporaryDirectory(prefix="bme-synthetic-migration-v2-") as tmp:
            root = Path(tmp)
            db_path = root / "bme.sqlite3"
            db = sqlite3.connect(db_path)
            db.executescript(first)
            with self.assertRaises(sqlite3.OperationalError):
                db.executescript(second.replace("COMMIT;", "SELECT missing_function();\nCOMMIT;"))
            db.close()
            with sqlite3.connect(db_path) as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 1)
                self.assertEqual(db.execute("SELECT COUNT(*) FROM sqlite_schema WHERE name='asset_imports'").fetchone()[0], 0)
            Service(root)
            with sqlite3.connect(db_path) as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 8)
        with tempfile.TemporaryDirectory(prefix="bme-synthetic-migration-v7-") as tmp:
            root = Path(tmp)
            db_path = root / "bme.sqlite3"
            db = sqlite3.connect(db_path)
            for script in (first, second, third, fourth, fifth, sixth):
                db.executescript(script)
            with self.assertRaises(sqlite3.OperationalError):
                db.executescript(seventh.replace("COMMIT;", "SELECT missing_function();\nCOMMIT;"))
            db.close()
            with sqlite3.connect(db_path) as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 6)
                self.assertEqual(db.execute("SELECT COUNT(*) FROM sqlite_schema WHERE name='geographic_annotations'").fetchone()[0], 0)
                self.assertNotIn("annotation_revision_id", [row[1] for row in db.execute("PRAGMA table_info(investigation_boundaries)")])
            Service(root)
            with sqlite3.connect(db_path) as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 8)
        with tempfile.TemporaryDirectory(prefix="bme-synthetic-migration-v8-") as tmp:
            root = Path(tmp)
            db_path = root / "bme.sqlite3"
            db = sqlite3.connect(db_path)
            for script in (first, second, third, fourth, fifth, sixth, seventh):
                db.executescript(script)
            with self.assertRaises(sqlite3.OperationalError):
                db.executescript(eighth.replace("COMMIT;", "SELECT missing_function();\nCOMMIT;"))
            db.close()
            with sqlite3.connect(db_path) as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 7)
                self.assertEqual(db.execute("SELECT COUNT(*) FROM sqlite_schema WHERE name='probability_models'").fetchone()[0], 0)
            Service(root)
            with sqlite3.connect(db_path) as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 8)

    def test_unknown_partial_schema_is_left_untouched(self):
        with tempfile.TemporaryDirectory(prefix="bme-synthetic-partial-") as tmp:
            root = Path(tmp)
            db_path = root / "bme.sqlite3"
            with sqlite3.connect(db_path) as db:
                db.execute("CREATE TABLE investigations (unexpected TEXT)")
            with self.assertRaisesRegex(ValueError, "Unrecognized version-zero"):
                Service(root)
            with sqlite3.connect(db_path) as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 0)
                self.assertEqual(db.execute("SELECT sql FROM sqlite_schema WHERE name='investigations'").fetchone()[0],
                                 "CREATE TABLE investigations (unexpected TEXT)")

    def test_recover_sealed_stage_and_published_file(self):
        inv = self.service.post("/api/investigations", {"title": "Synthetic case"})["id"]
        src = self.service.post(f"/api/investigations/{inv}/sources", {"title": "Invented", "acquisition_method": "Created"})["id"]
        body = b"Synthetic original bytes"
        for interrupted_step in ("_publish", "_finalize_import"):
            with patch("backend.app." + interrupted_step, side_effect=OSError("simulated interruption")):
                with self.assertRaises(OSError):
                    self.service.upload(inv, src, "fixture.txt", "text/plain", io.BytesIO(body), len(body))
            with connect(self.root) as db:
                row = db.execute("SELECT id FROM asset_imports").fetchone()
                self.assertIsNotNone(row)
                ident = row["id"]
            restarted = Service(self.root)
            self.assertEqual(restarted.recovery["recovered"], 1)
            self.assertEqual(restarted.recovery["pending"], 0)
            self.assertEqual(restarted.recovery["orphaned"], 0)
            self.assertEqual((self.root / "workspaces" / inv / "assets" / (ident + ".blob")).read_bytes(), body)
            self.assertTrue(restarted.get(f"/api/investigations/{inv}/assets/{ident}/verify")["matches"])

    def test_incomplete_upload_and_orphan_are_preserved_and_reported(self):
        inv = self.service.post("/api/investigations", {"title": "Synthetic case"})["id"]
        src = self.service.post(f"/api/investigations/{inv}/sources", {"title": "Invented", "acquisition_method": "Created"})["id"]
        with self.assertRaises(ApiError):
            self.service.upload(inv, src, "fixture.txt", "text/plain", io.BytesIO(b"short"), 10)
        with connect(self.root) as db:
            ident = db.execute("SELECT id FROM asset_imports").fetchone()[0]
        stage = self.root / "workspaces" / inv / "staging" / (ident + ".part")
        self.assertEqual(stage.read_bytes(), b"short")
        orphan = self.root / "workspaces" / inv / "assets" / ("f" * 32 + ".blob")
        orphan.write_bytes(b"older synthetic original")
        restarted = Service(self.root)
        self.assertEqual(restarted.recovery["pending"], 1)
        self.assertEqual(restarted.recovery["orphaned"], 1)
        self.assertEqual(stage.read_bytes(), b"short")
        self.assertEqual(orphan.read_bytes(), b"older synthetic original")

    def test_import_reviews_and_audit_are_isolated_and_append_only(self):
        inv = self.service.post("/api/investigations", {"title": "Synthetic case"})["id"]
        other = self.service.post("/api/investigations", {"title": "Other synthetic case"})["id"]
        src = self.service.post(f"/api/investigations/{inv}/sources", {"title": "Invented", "acquisition_method": "Created"})["id"]
        with self.assertRaises(ApiError):
            self.service.upload(inv, src, "fixture.txt", "text/plain", io.BytesIO(b"short"), 10)
        pending = self.service.get(f"/api/investigations/{inv}/imports")
        self.assertEqual(len(pending), 1)
        ident = pending[0]["id"]
        self.assertIsNone(pending[0]["latest_review"])
        with self.assertRaises(ApiError):
            self.service.post(f"/api/investigations/{other}/imports/{ident}/reviews", {"decision": "investigate", "note": "Synthetic review"})
        for decision in ("investigate", "retain"):
            self.service.post(f"/api/investigations/{inv}/imports/{ident}/reviews", {"decision": decision, "note": "Synthetic review"})
        reviews = self.service.get(f"/api/investigations/{inv}/imports/{ident}/reviews")
        self.assertEqual([row["decision"] for row in reviews], ["investigate", "retain"])
        self.assertEqual(self.service.get(f"/api/investigations/{inv}/imports")[0]["latest_review"]["decision"], "retain")
        self.assertEqual(self.service.get(f"/api/investigations/{other}/audit")[0]["action"], "investigation_created")
        audit = self.service.get(f"/api/investigations/{inv}/audit")
        self.assertEqual([row["action"] for row in audit].count("import_reviewed"), 2)
        self.assertEqual(self.service.get(f"/api/investigations/{inv}/audit?page=1"), [])
        for query in ("page=", "page=-1", "page=1&page=2", "other=1"):
            with self.assertRaises(ApiError):
                self.service.get(f"/api/investigations/{inv}/audit?{query}")
        self.assertTrue(all("Synthetic review" not in str(row) for row in audit))
        with connect(self.root) as db:
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE audit_events SET action='changed' WHERE id=?", (audit[0]["id"],))
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("DELETE FROM storage_reviews WHERE id=?", (reviews[0]["id"],))

    def test_investigation_edit_archive_restore_keeps_data_and_history(self):
        inv = self.service.post("/api/investigations", {"title": "Synthetic test", "objective": "Draft"})["id"]
        source = self.service.post(f"/api/investigations/{inv}/sources", {"title": "Invented", "acquisition_method": "Created"})["id"]
        changed = self.service.patch(f"/api/investigations/{inv}", {"title": "Synthetic revised", "objective": "Revised scope"})
        self.assertEqual(changed["title"], "Synthetic revised")
        self.assertIsNotNone(self.service.patch(f"/api/investigations/{inv}", {"archived": True})["archived_at"])
        self.assertEqual(len(self.service.get(f"/api/investigations/{inv}/sources")), 1)
        for operation in (
            lambda: self.service.post(f"/api/investigations/{inv}/hypotheses", {"statement": "Invented", "test_criteria": "Check"}),
            lambda: self.service.patch(f"/api/investigations/{inv}/sources/{source}", {"title": "Changed"}),
            lambda: self.service.delete(f"/api/investigations/{inv}/sources/{source}"),
        ):
            with self.assertRaises(ApiError) as error:
                operation()
            self.assertEqual(error.exception.code, 409)
        self.assertIsNone(self.service.patch(f"/api/investigations/{inv}", {"archived": False})["archived_at"])
        self.assertEqual(self.service.get(f"/api/investigations/{inv}")["title"], "Synthetic revised")
        events = self.service.get(f"/api/investigations/{inv}/audit")
        self.assertIn("investigation_archived", [row["action"] for row in events])
        history = self.service.get(f"/api/investigations/{inv}/history")
        self.assertEqual(len(history), 3)
        self.assertEqual(json.loads(history[-1]["before_json"])["title"], "Synthetic test")
        with connect(self.root) as db:
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("DELETE FROM record_history WHERE id=?", (history[0]["id"],))

    def test_edit_and_delete_guard_references_and_preserve_prior_values(self):
        inv = self.service.post("/api/investigations", {"title": "Synthetic case"})["id"]
        other = self.service.post("/api/investigations", {"title": "Other case"})["id"]
        unused = self.service.post(f"/api/investigations/{inv}/sources", {"title": "Unused", "acquisition_method": "Created"})["id"]
        source = self.service.post(f"/api/investigations/{inv}/sources", {"title": "Invented", "acquisition_method": "Created"})["id"]
        asset = self.service.upload(inv, source, "fixture.txt", "text/plain", io.BytesIO(b"synthetic"), 9)["id"]
        evidence = self.service.post(f"/api/investigations/{inv}/evidence", {"source_id": source, "asset_id": asset,
            "title": "Observation", "provenance_note": "Original synthetic note", "classification": "synthetic"})["id"]
        hypothesis = self.service.post(f"/api/investigations/{inv}/hypotheses", {"statement": "Invented", "test_criteria": "Compare"})["id"]
        link = self.service.post(f"/api/investigations/{inv}/links", {"evidence_id": evidence, "hypothesis_id": hypothesis, "relation": "supports"})["id"]
        self.assertEqual(self.service.patch(f"/api/investigations/{inv}/sources/{source}", {"creator": "Synthetic author"})["creator"], "Synthetic author")
        self.assertEqual(self.service.patch(f"/api/investigations/{inv}/evidence/{evidence}", {"title": "Revised observation"})["title"], "Revised observation")
        self.assertEqual(self.service.patch(f"/api/investigations/{inv}/hypotheses/{hypothesis}", {"test_criteria": "Revised test"})["test_criteria"], "Revised test")
        self.assertEqual(self.service.patch(f"/api/investigations/{inv}/links/{link}", {"relation": "contradicts"})["relation"], "contradicts")
        for path in (f"sources/{source}", f"evidence/{evidence}", f"hypotheses/{hypothesis}"):
            with self.assertRaises(ApiError) as error:
                self.service.delete(f"/api/investigations/{inv}/{path}")
            self.assertEqual(error.exception.code, 409)
        with self.assertRaises(ApiError):
            self.service.patch(f"/api/investigations/{other}/evidence/{evidence}", {"title": "Wrong workspace"})
        with self.assertRaises(ApiError):
            self.service.delete(f"/api/investigations/{other}/sources/{source}")
        with self.assertRaises(ApiError):
            self.service.patch(f"/api/investigations/{inv}/evidence/{evidence}", {"asset_id": asset})
        with self.assertRaises(ApiError):
            self.service.delete(f"/api/investigations/{inv}/assets/{asset}")
        self.service.delete(f"/api/investigations/{inv}/links/{link}")
        self.service.delete(f"/api/investigations/{inv}/evidence/{evidence}")
        self.service.delete(f"/api/investigations/{inv}/hypotheses/{hypothesis}")
        self.service.delete(f"/api/investigations/{inv}/sources/{unused}")
        self.assertEqual(self.service.get(f"/api/investigations/{inv}/links"), [])
        self.assertEqual(self.service.get(f"/api/investigations/{inv}/assets")[0]["id"], asset)
        history = self.service.get(f"/api/investigations/{inv}/history")
        self.assertEqual(len(history), 8)
        self.assertEqual(json.loads(next(row for row in history if row["action"] == "evidence_deleted")["before_json"])["title"], "Revised observation")
        self.assertEqual(self.service.get(f"/api/investigations/{inv}/history?page=1"), [])

    def test_relationship_errors_and_deletion_reasons(self):
        inv = self.service.post("/api/investigations", {"title": "Synthetic case"})["id"]
        base = f"/api/investigations/{inv}"
        source = self.service.post(base + "/sources", {"title": "Invented", "acquisition_method": "Created"})["id"]
        evidence_id, idea_id = "a" * 32, "b" * 32
        with self.assertRaisesRegex(ApiError, "Evidence not found"):
            self.service.post(base + "/links", {"evidence_id": evidence_id, "hypothesis_id": idea_id})
        asset = self.service.upload(inv, source, "fixture.txt", "text/plain", io.BytesIO(b"sample"), 6)["id"]
        evidence_id = self.service.post(base + "/evidence", {"source_id": source, "asset_id": asset,
            "title": "Invented observation", "provenance_note": "Synthetic source"})["id"]
        payload = {"evidence_id": evidence_id, "hypothesis_id": idea_id, "relation": "supports"}
        with self.assertRaisesRegex(ApiError, "Hypothesis not found"):
            self.service.post(base + "/links", payload)
        payload["hypothesis_id"] = self.service.post(base + "/hypotheses", {
            "statement": "Invented idea", "test_criteria": "Check fixture"})["id"]
        self.service.post(base + "/links", payload)
        with self.assertRaisesRegex(ApiError, "connection already exists"):
            self.service.post(base + "/links", payload)
        self.assertIn("original files", self.service.get(base + "/sources")[0]["deletion_blockers"])
        self.assertIn("evidence-to-idea connections", self.service.get(base + "/evidence")[0]["deletion_blockers"])
        self.assertIn("evidence-to-idea connections", self.service.get(base + "/hypotheses")[0]["deletion_blockers"])

    def test_mismatched_or_symlinked_stage_is_not_adopted(self):
        inv = self.service.post("/api/investigations", {"title": "Synthetic case"})["id"]
        src = self.service.post(f"/api/investigations/{inv}/sources", {"title": "Invented", "acquisition_method": "Created"})["id"]
        with patch("backend.app._publish", side_effect=OSError("simulated interruption")):
            with self.assertRaises(OSError):
                self.service.upload(inv, src, "fixture.txt", "text/plain", io.BytesIO(b"original"), 8)
        with connect(self.root) as db:
            ident = db.execute("SELECT id FROM asset_imports").fetchone()[0]
        stage = self.root / "workspaces" / inv / "staging" / (ident + ".part")
        stage.write_bytes(b"modified")
        restarted = Service(self.root)
        self.assertEqual(restarted.recovery["pending"], 1)
        self.assertEqual(restarted.get(f"/api/investigations/{inv}/assets"), [])
        sentinel = self.root / "synthetic-sentinel.txt"
        sentinel.write_bytes(b"do not read this")
        stage.unlink()
        stage.symlink_to(sentinel)
        restarted = Service(self.root)
        self.assertEqual(restarted.recovery["pending"], 1)
        self.assertEqual(sentinel.read_bytes(), b"do not read this")

    def test_one_server_per_data_directory(self):
        with _single_instance(self.root):
            with self.assertRaises(SystemExit):
                with _single_instance(self.root):
                    pass

    def test_display_filenames_round_trip(self):
        inv = self.service.post("/api/investigations", {"title": "Synthetic filenames"})["id"]
        base = f"/api/investigations/{inv}"
        source = self.service.post(base + "/sources", {"title": "Invented", "acquisition_method": "Created"})["id"]
        accepted = ["Screenshot (1).png", "Map's notes.txt", "café.txt", "page,12.txt",
                    "Map’s notes.txt", "測試.txt", "100% invented.txt", "字" * 200]
        for name in accepted:
            self.service.upload(inv, source, name, "text/plain", io.BytesIO(b"x"), 1)
        self.assertCountEqual([row["original_filename"] for row in self.service.get(base + "/assets")], accepted)
        for name in ("", ".", "..", "../escape", r"folder\file", "x\x00", "x\x7f", "x\x85", "字" * 201):
            with self.subTest(name=name), self.assertRaisesRegex(ApiError, "Unsafe filename"):
                self.service.upload(inv, source, name, "text/plain", io.BytesIO(b"x"), 1)

    def test_saved_content_integrity_and_isolation(self):
        inv = self.service.post("/api/investigations", {"title": "Synthetic content"})["id"]
        other = self.service.post("/api/investigations", {"title": "Other synthetic case"})["id"]
        base = f"/api/investigations/{inv}"
        source = self.service.post(base + "/sources", {"title": "Invented", "acquisition_method": "Created"})["id"]
        body = b"Invented text"
        asset = self.service.upload(inv, source, "fixture.txt", "text/plain", io.BytesIO(body), len(body))["id"]
        row, content = self.service.asset_content(inv, asset)
        self.assertEqual(row["original_filename"], "fixture.txt")
        self.assertEqual(content, body)
        with self.assertRaises(ApiError) as caught:
            self.service.asset_content(other, asset)
        self.assertEqual(caught.exception.code, 404)
        stored = self.root / "workspaces" / inv / "assets" / (asset + ".blob")
        for tampered in (b"X" * len(body), b"short"):
            stored.write_bytes(tampered)
            with self.assertRaisesRegex(ApiError, "missing or has changed"):
                self.service.asset_content(inv, asset)
        sentinel = self.root / "invented-sentinel"
        sentinel.write_bytes(body)
        stored.unlink()
        stored.symlink_to(sentinel)
        with self.assertRaisesRegex(ApiError, "missing or has changed"):
            self.service.asset_content(inv, asset)

    def test_saved_content_http_headers(self):
        service = self.service
        inv = service.post("/api/investigations", {"title": "Synthetic content"})["id"]
        other = service.post("/api/investigations", {"title": "Other synthetic case"})["id"]
        base = f"/api/investigations/{inv}"
        source = service.post(base + "/sources", {"title": "Invented", "acquisition_method": "Created"})["id"]
        handler = type("TestHandler", (Handler,), {"service": service, "token": "test-token", "port": 0})
        server = LimitedHTTPServer(("127.0.0.1", 0), handler)
        handler.port = server.server_port
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

        def call(method, path, headers, body=None):
            connection = http.client.HTTPConnection("127.0.0.1", server.server_port)
            try:
                connection.request(method, path, headers=headers, body=body)
                response = connection.getresponse()
                return response.status, dict(response.getheaders()), response.read()
            finally:
                connection.close()

        token = {"X-BME-Token": "test-token"}
        name = "café’s 測試.txt"
        body = b"Invented original"
        upload = {**token, "Origin": f"http://127.0.0.1:{server.server_port}", "Content-Type": "text/plain",
                  "X-BME-Source": source, "X-BME-Filename": quote(name, safe="")}
        status, _, response = call("POST", base + "/assets", upload, body)
        self.assertEqual(status, 201)
        ident = json.loads(response)["id"]
        self.assertEqual(service.get(base + "/assets")[0]["original_filename"], name)
        route = f"/assets/{ident}/content"
        self.assertEqual(call("GET", base + route, {})[0], 403)
        self.assertEqual(call("GET", base + route, {**token, "Origin": "https://outside.invalid"})[0], 403)
        self.assertEqual(call("GET", f"/api/investigations/{other}" + route, token)[0], 404)
        status, headers, content = call("GET", base + route, token)
        self.assertEqual(status, 200)
        self.assertEqual(content, body)
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertEqual(headers["Content-Type"], "application/octet-stream")
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
        self.assertIn("img-src 'self' blob:", headers["Content-Security-Policy"])
        self.assertIn("filename*=UTF-8''" + quote(name, safe=""), headers["Content-Disposition"])
        for invalid_name in ("%2e%2e", "bad%2Fname", "bad%5Cname", "%0D%0A", "%ff", "%zz"):
            self.assertEqual(call("POST", base + "/assets", {**upload, "X-BME-Filename": invalid_name}, body)[0], 400)
        stored = self.root / "workspaces" / inv / "assets" / (ident + ".blob")
        stored.write_bytes(b"Tampered original")
        self.assertEqual(call("GET", base + route, token)[0], 409)

    def test_upload_validation_and_symlink_escape(self):
        inv = self.service.post("/api/investigations", {"title": "Synthetic case"})["id"]
        src = self.service.post(f"/api/investigations/{inv}/sources", {"title": "Invented", "acquisition_method": "Created"})["id"]
        for name in ("../escape.txt", "/tmp/file", "..", "file\nname"):
            with self.assertRaises(ApiError): self.service.upload(inv, src, name, "text/plain", io.BytesIO(b"a"), 1)
        target = self.root / "workspaces"
        target.symlink_to(self.root.parent, target_is_directory=True)
        with self.assertRaises(ValueError): self.service.upload(inv, src, "safe.txt", "text/plain", io.BytesIO(b"a"), 1)

    def test_browser_request_guard(self):
        handler = type("TestHandler", (Handler,), {"service": self.service, "token": "test-token", "port": 0})
        server = LimitedHTTPServer(("127.0.0.1", 0), handler)
        handler.port = server.server_port
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        def call(method, headers):
            connection = http.client.HTTPConnection("127.0.0.1", server.server_port)
            connection.request(method, "/api/investigations", body=b'{"title":"Synthetic"}', headers=headers)
            response = connection.getresponse(); result = response.status; response.read(); connection.close(); return result
        origin = f"http://127.0.0.1:{server.server_port}"
        connection = http.client.HTTPConnection("127.0.0.1", server.server_port)
        connection.request("GET", "/")
        response = connection.getresponse()
        self.assertEqual(response.status, 200)
        self.assertNotIn(b"test-token", response.read())
        connection.close()
        self.assertEqual(call("GET", {}), 403)
        self.assertEqual(call("GET", {"X-BME-Token": "test-token"}), 200)
        self.assertEqual(call("POST", {"Content-Type": "application/json"}), 403)
        self.assertEqual(call("POST", {"Content-Type": "application/json", "Origin": "https://untrusted.invalid", "X-BME-Token": "test-token"}), 403)
        self.assertEqual(call("POST", {"Content-Type": "application/json", "Origin": origin, "X-BME-Token": "test-token", "Host": "untrusted.invalid"}), 403)
        self.assertEqual(call("POST", {"Content-Type": "application/json", "Origin": origin, "X-BME-Token": "test-token"}), 201)
        inv = self.service.post("/api/investigations", {"title": "Synthetic protected case"})["id"]
        source = self.service.post(f"/api/investigations/{inv}/sources", {"title": "Invented", "acquisition_method": "Created"})["id"]
        for method, path, body in (
            ("PATCH", f"/api/investigations/{inv}", b'{"title":"Unauthorized"}'),
            ("DELETE", f"/api/investigations/{inv}/sources/{source}", None),
        ):
            connection = http.client.HTTPConnection("127.0.0.1", server.server_port)
            connection.request(method, path, body=body, headers={"Origin": origin, "Content-Type": "application/json"})
            response = connection.getresponse()
            self.assertEqual(response.status, 403)
            response.read(); connection.close()
        self.assertEqual(self.service.get(f"/api/investigations/{inv}")["title"], "Synthetic protected case")
        self.assertEqual(len(self.service.get(f"/api/investigations/{inv}/sources")), 1)

    def test_connection_limit_and_idle_timeout(self):
        handler = type("TestHandler", (Handler,), {"service": self.service, "token": "test-token", "port": 0})
        server = LimitedHTTPServer(("127.0.0.1", 0), handler, max_connections=1, read_timeout=1)
        handler.port = server.server_port
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        slow = socket.create_connection(("127.0.0.1", server.server_port), timeout=3)
        self.addCleanup(slow.close)
        slow.sendall(f"GET /api/health HTTP/1.1\r\nHost: 127.0.0.1:{server.server_port}\r\n".encode())
        deadline = time.monotonic() + 2
        while server._slots._value != 0 and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertEqual(server._slots._value, 0)
        connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=3)
        connection.request("GET", "/api/health")
        response = connection.getresponse()
        self.assertEqual(response.status, 503)
        response.read(); connection.close()
        slow.settimeout(3)
        self.assertEqual(slow.recv(1), b"")  # idle header read timed out; slot is released
        connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=3)
        connection.request("GET", "/api/health", headers={"X-BME-Token": "test-token"})
        response = connection.getresponse()
        self.assertEqual(response.status, 200)
        response.read(); connection.close()

    def test_resource_limit_configuration(self):
        self.assertEqual(_bounded_int({}, "BME_MAX_CONNECTIONS", 4, 1, 16), 4)
        for value in ("0", "17", "invalid"):
            with self.assertRaisesRegex(ValueError, "BME_MAX_CONNECTIONS"):
                _bounded_int({"BME_MAX_CONNECTIONS": value}, "BME_MAX_CONNECTIONS", 4, 1, 16)

    def test_upload_timeout_retains_interrupted_import(self):
        inv = self.service.post("/api/investigations", {"title": "Synthetic case"})["id"]
        src = self.service.post(f"/api/investigations/{inv}/sources", {"title": "Invented", "acquisition_method": "Created"})["id"]
        handler = type("TestHandler", (Handler,), {"service": self.service, "token": "test-token", "port": 0})
        server = LimitedHTTPServer(("127.0.0.1", 0), handler, max_connections=1, read_timeout=1)
        handler.port = server.server_port
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        connection = socket.create_connection(("127.0.0.1", server.server_port), timeout=3)
        self.addCleanup(connection.close)
        connection.sendall((
            f"POST /api/investigations/{inv}/assets HTTP/1.1\r\n"
            f"Host: 127.0.0.1:{server.server_port}\r\n"
            f"Origin: http://127.0.0.1:{server.server_port}\r\n"
            f"X-BME-Token: test-token\r\nX-BME-Source: {src}\r\n"
            "X-BME-Filename: fixture.txt\r\nContent-Type: text/plain\r\n"
            "Content-Length: 10\r\nConnection: close\r\n\r\nabc"
        ).encode())
        connection.settimeout(3)
        self.assertIn(b"408 Request Timeout", connection.recv(4096))
        restarted = Service(self.root)
        self.assertEqual(restarted.recovery["pending"], 1)


if __name__ == "__main__": unittest.main()
