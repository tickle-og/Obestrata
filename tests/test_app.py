import hashlib
import http.client
import io
import json
import os
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

from backend.app import ApiError, Handler, Service, connect, load_config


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
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 1)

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
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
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
        self.assertEqual(call("POST", {"Content-Type": "application/json"}), 403)
        self.assertEqual(call("POST", {"Content-Type": "application/json", "Origin": "https://untrusted.invalid", "X-BME-Token": "test-token"}), 403)
        self.assertEqual(call("POST", {"Content-Type": "application/json", "Origin": origin, "X-BME-Token": "test-token", "Host": "untrusted.invalid"}), 403)
        self.assertEqual(call("POST", {"Content-Type": "application/json", "Origin": origin, "X-BME-Token": "test-token"}), 201)


if __name__ == "__main__": unittest.main()
