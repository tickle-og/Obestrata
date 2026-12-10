import hashlib
import io
import json
import shutil
import sqlite3
import tempfile
import unittest
import uuid
import zipfile
from pathlib import Path

from backend.app import SCHEMA_VERSION, Service, load_config
from backend.backup import BackupError, FORMAT, _extract_verified, _gpg, create_backup, restore_backup


@unittest.skipUnless(shutil.which("gpg"), "GnuPG is required for encrypted backup tests")
class BackupTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="bme-synthetic-backup-test-"))
        self.archive = Path("/tmp") / ("bme-synthetic-backup-" + uuid.uuid4().hex + ".gpg")
        self.restored = Path("/tmp") / ("bme-synthetic-restored-" + uuid.uuid4().hex)
        self.addCleanup(self.archive.unlink, missing_ok=True)
        self.addCleanup(shutil.rmtree, self.restored, ignore_errors=True)
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.password = b"synthetic-backup-test-passphrase"
        self.app = Service(self.root)
        self.inv = self.app.post("/api/investigations", {"title": "Synthetic backup case"})["id"]
        self.src = self.app.post(f"/api/investigations/{self.inv}/sources", {"title": "Invented", "acquisition_method": "Created"})["id"]

    def test_encrypted_roundtrip_preserves_original_and_pending_bytes(self):
        body = b"Synthetic original for backup test"
        asset = self.app.upload(self.inv, self.src, "fixture.txt", "text/plain", io.BytesIO(body), len(body))
        with self.assertRaises(Exception):
            self.app.upload(self.inv, self.src, "partial.txt", "text/plain", io.BytesIO(b"partial"), 20)
        capture = self.app.post(f"/api/investigations/{self.inv}/official/captures", {"asset_id": asset["id"]})["id"]
        create_backup(self.root, self.archive, self.password)
        self.assertEqual(self.archive.stat().st_mode & 0o777, 0o600)
        self.assertNotIn(body, self.archive.read_bytes())
        restore_backup(self.archive, self.restored, self.password)
        restored = Service(self.restored)
        self.assertEqual(len(restored.get("/api/investigations")), 1)
        self.assertTrue(restored.get(f"/api/investigations/{self.inv}/assets/{asset['id']}/verify")["matches"])
        self.assertEqual(restored.get(f"/api/investigations/{self.inv}/official/captures/{capture}")["text"], body.decode())
        self.assertEqual(restored.recovery["pending"], 1)
        self.assertTrue(restored.get(f"/api/investigations/{self.inv}/audit"))

    def test_wrong_passphrase_and_existing_destination_fail_closed(self):
        create_backup(self.root, self.archive, self.password)
        with self.assertRaises(BackupError):
            restore_backup(self.archive, self.restored, b"incorrect-synthetic-passphrase")
        self.assertFalse(self.restored.exists())
        self.restored.mkdir(mode=0o700)
        sentinel = self.restored / "keep.txt"
        sentinel.write_text("synthetic sentinel")
        with self.assertRaises(BackupError):
            restore_backup(self.archive, self.restored, self.password)
        self.assertEqual(sentinel.read_text(), "synthetic sentinel")

    def test_tampered_original_refuses_backup(self):
        body = b"Synthetic original"
        asset = self.app.upload(self.inv, self.src, "fixture.txt", "text/plain", io.BytesIO(body), len(body))
        stored = self.root / "workspaces" / self.inv / "assets" / (asset["id"] + ".blob")
        stored.write_bytes(b"tampered")
        with self.assertRaises(BackupError):
            create_backup(self.root, self.archive, self.password)
        self.assertFalse(self.archive.exists())

    def test_malformed_asset_identifier_cannot_escape_backup_root(self):
        with sqlite3.connect(self.root / "bme.sqlite3") as db:
            db.execute("PRAGMA foreign_keys=OFF")
            db.execute("INSERT INTO assets VALUES (?,?,?,?,?,?,?,?,?)",
                       ("f" * 32, "../../outside", "e" * 32, "synthetic.txt", "text/plain", 1,
                        hashlib.sha256(b"x").hexdigest(), "original", 1))
        with self.assertRaises(ValueError):
            create_backup(self.root, self.archive, self.password)
        self.assertFalse(self.archive.exists())

    def test_unsafe_archive_path_is_rejected(self):
        name = "workspaces/../escape"
        payload = b"synthetic"
        manifest = {"format": FORMAT, "schema": SCHEMA_VERSION, "files": {
            "bme.sqlite3": {"size": 1, "sha256": hashlib.sha256(b"x").hexdigest()},
            name: {"size": len(payload), "sha256": hashlib.sha256(payload).hexdigest()}}}
        with tempfile.TemporaryDirectory(prefix="bme-synthetic-archive-test-") as tmp:
            plain = Path(tmp) / "unsafe.zip"
            target = Path(tmp) / "target"
            target.mkdir(mode=0o700)
            with zipfile.ZipFile(plain, "w", compression=zipfile.ZIP_STORED) as archive:
                archive.writestr("bme.sqlite3", b"x")
                archive.writestr(name, payload)
                archive.writestr("manifest.json", json.dumps(manifest))
            with self.assertRaises(BackupError):
                _extract_verified(plain, target)
            self.assertFalse((Path(tmp) / "escape").exists())

    def test_failed_restore_cannot_be_launched_as_empty_data(self):
        with tempfile.TemporaryDirectory(prefix="bme-synthetic-invalid-backup-") as tmp:
            work = Path(tmp)
            plain = work / "invalid.zip"
            with zipfile.ZipFile(plain, "w") as archive:
                archive.writestr("unrelated.txt", "synthetic")
            _gpg(plain, self.archive, self.password, False, work / "gnupg")
            with self.assertRaises(BackupError):
                restore_backup(self.archive, self.restored, self.password)
            self.assertTrue((self.restored / ".restore-incomplete").exists())
            env = {"RESEARCH_DATA_DIR": str(self.restored), "RESEARCH_PRIVACY_MODE": "local",
                   "ALLOW_EXTERNAL_AI_DATA": "false", "ALLOW_EXTERNAL_GEOCODING": "false",
                   "ALLOW_EXTERNAL_TELEMETRY": "false", "BME_SYNTHETIC_ONLY": "true"}
            with self.assertRaisesRegex(ValueError, "Restore is incomplete"):
                load_config(env)

    def test_schema_three_archive_restores_then_migrates_on_launch(self):
        self.assert_prior_archive_migrates(3)

    def test_schema_eight_archive_restores_then_migrates_on_launch(self):
        self.assert_prior_archive_migrates(8)

    def assert_prior_archive_migrates(self, schema):
        with tempfile.TemporaryDirectory(prefix="bme-synthetic-legacy-archive-") as tmp:
            work = Path(tmp)
            database = work / "bme.sqlite3"
            migration_dir = Path(__file__).resolve().parents[1] / "backend"
            with sqlite3.connect(database) as db:
                for script in sorted(migration_dir.glob("00[1-8]_*.sql"))[:schema]:
                    db.executescript(script.read_text())
                db.execute("INSERT INTO investigations (id,title,objective,created_at) VALUES (?,?,?,?)",
                           ("a" * 32, "Synthetic legacy case", "Created for test", 1))
            payload = database.read_bytes()
            manifest = {"format": FORMAT, "schema": schema, "files": {
                "bme.sqlite3": {"size": len(payload), "sha256": hashlib.sha256(payload).hexdigest()}}}
            plain = work / "legacy.zip"
            with zipfile.ZipFile(plain, "w", compression=zipfile.ZIP_STORED) as archive:
                archive.writestr("bme.sqlite3", payload)
                archive.writestr("manifest.json", json.dumps(manifest))
            _gpg(plain, self.archive, self.password, False, work / "gnupg")
            restore_backup(self.archive, self.restored, self.password)
            restored = Service(self.restored)
            self.assertEqual(restored.get("/api/investigations")[0]["title"], "Synthetic legacy case")
            with sqlite3.connect(self.restored / "bme.sqlite3") as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)


if __name__ == "__main__":
    unittest.main()
