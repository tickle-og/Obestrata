"""Local, synthetic-data-only investigation service. No third-party dependencies."""
from __future__ import annotations

import hashlib
import html
import json
import os
import re
import secrets
import sqlite3
import stat
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
MAX_JSON = 64 * 1024
MAX_ASSET = 20 * 1024 * 1024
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
    return resolved


def _safe_dir(path: Path) -> None:
    _no_symlinks(path)
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    if stat.S_IMODE(path.stat().st_mode) & 0o077:
        raise ApiError(500, "Data storage permissions are too broad")


def connect(root: Path):
    db = sqlite3.connect(root / "bme.sqlite3", timeout=5)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    return db


def migrate(root: Path):
    _safe_dir(root)
    db = connect(root)
    try:
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version > 1:
            raise ValueError("Database schema is newer than this application")
        if version == 0:
            db.executescript((ROOT / "backend" / "001_initial.sql").read_text())
            db.execute("PRAGMA user_version=1")
            db.commit()
    finally:
        db.close()
    os.chmod(root / "bme.sqlite3", 0o600)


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
        raise ApiError(404, f"{table[:-1].capitalize()} not found in this investigation")


def _investigation(db, inv):
    if not db.execute("SELECT 1 FROM investigations WHERE id=?", (inv,)).fetchone():
        raise ApiError(404, "Investigation not found")


def _rows(db, query, params=()):
    return [dict(r) for r in db.execute(query, params).fetchall()]


class Service:
    def __init__(self, root: Path):
        self.root = root
        migrate(root)

    def get(self, path):
        parts = path.strip("/").split("/")
        with connect(self.root) as db:
            if parts == ["api", "health"]:
                return {"status": "ok", "schema": 1, "mode": "synthetic-only"}
            if parts == ["api", "investigations"]:
                return _rows(db, "SELECT * FROM investigations ORDER BY created_at DESC")
            if len(parts) >= 3 and parts[:2] == ["api", "investigations"]:
                inv = parts[2]
                _investigation(db, inv)
                if len(parts) == 3:
                    return dict(db.execute("SELECT * FROM investigations WHERE id=?", (inv,)).fetchone())
                if len(parts) == 4 and parts[3] in ("sources", "assets", "evidence", "hypotheses"):
                    return _rows(db, f"SELECT * FROM {parts[3]} WHERE investigation_id=? ORDER BY created_at DESC", (inv,))
                if len(parts) == 4 and parts[3] == "links":
                    return _rows(db, "SELECT * FROM evidence_hypotheses WHERE investigation_id=? ORDER BY created_at DESC", (inv,))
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
        with connect(self.root) as db:
            if parts == ["api", "investigations"]:
                ident = _id()
                db.execute("INSERT INTO investigations VALUES (?,?,?,?)", (ident, _text(data, "title"), _text(data, "objective", 2000, False), _now()))
                return {"id": ident}
            if len(parts) != 4 or parts[:2] != ["api", "investigations"]:
                raise ApiError(404, "Route not found")
            inv, kind = parts[2:]
            _investigation(db, inv)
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
                db.execute("INSERT INTO evidence_hypotheses VALUES (?,?,?,?,?,?)", (ident, inv, evidence_id, hypothesis_id, _enum(data, "relation", {"supports", "contradicts"}), _now()))
            else:
                raise ApiError(404, "Route not found")
            return {"id": ident}

    def upload(self, inv, source_id, filename, mime, stream, length):
        if not isinstance(length, int) or length < 1 or length > MAX_ASSET:
            raise ApiError(413, "Asset must be between 1 byte and 20 MB")
        if not isinstance(filename, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._ -]{0,199}", filename) or filename in (".", ".."):
            raise ApiError(400, "Unsafe filename")
        if mime not in ("text/plain", "application/pdf", "image/png", "image/jpeg", "application/octet-stream"):
            raise ApiError(400, "Unsupported MIME type")
        with connect(self.root) as db:
            _investigation(db, inv)
            _exists(db, "sources", inv, source_id)
            ident = _id()
            folder = self.root / "workspaces" / inv / "assets"
            _safe_dir(folder)
            target = folder / (ident + ".blob")
            digest = hashlib.sha256()
            fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            try:
                with os.fdopen(fd, "wb") as dst:
                    remaining = length
                    while remaining:
                        chunk = stream.read(min(65536, remaining))
                        if not chunk:
                            raise ApiError(400, "Incomplete upload")
                        dst.write(chunk)
                        digest.update(chunk)
                        remaining -= len(chunk)
                    dst.flush()
                    os.fsync(dst.fileno())
                db.execute("INSERT INTO assets VALUES (?,?,?,?,?,?,?,?,?)", (ident, inv, source_id, filename, mime, length, digest.hexdigest(), "original", _now()))
            except Exception:
                target.unlink(missing_ok=True)
                raise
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
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")

    def _send(self, code, body, content_type="application/json"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self._security_headers()
        self.end_headers()
        self.wfile.write(body)

    def _check(self, write=False):
        host = self.headers.get("Host", "")
        if host not in (f"127.0.0.1:{self.port}", f"localhost:{self.port}"):
            raise ApiError(403, "Invalid host")
        origin = self.headers.get("Origin")
        if origin and origin not in (f"http://127.0.0.1:{self.port}", f"http://localhost:{self.port}"):
            raise ApiError(403, "Invalid origin")
        if write and (not origin or self.headers.get("X-BME-Token") != self.token):
            raise ApiError(403, "Local request token and origin required")

    def _run(self, write=False):
        try:
            self._check(write)
            path = urlsplit(self.path).path
            if write:
                if self.command != "POST":
                    raise ApiError(405, "Method not allowed")
                if path.startswith("/api/investigations/") and path.endswith("/assets"):
                    parts = path.strip("/").split("/")
                    if len(parts) != 4:
                        raise ApiError(404, "Route not found")
                    try:
                        length = int(self.headers.get("Content-Length", "-1"))
                    except ValueError:
                        raise ApiError(400, "Invalid content length")
                    result = self.service.upload(parts[2], self.headers.get("X-BME-Source", ""), self.headers.get("X-BME-Filename", ""), self.headers.get("Content-Type", ""), self.rfile, length)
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
                    result = self.service.post(path, data)
                self._send(201, result)
            elif path == "/":
                page = (ROOT / "frontend" / "index.html").read_text().replace("__BME_TOKEN__", html.escape(self.token, quote=True))
                self._send(200, page, "text/html; charset=utf-8")
            elif path == "/app.js":
                self._send(200, (ROOT / "frontend" / "generated" / "app.js").read_bytes(), "text/javascript; charset=utf-8")
            elif path == "/style.css":
                self._send(200, (ROOT / "frontend" / "style.css").read_bytes(), "text/css; charset=utf-8")
            else:
                self._send(200, self.service.get(path))
        except ApiError as exc:
            self._send(exc.code, {"error": exc.message})
        except (sqlite3.IntegrityError, TypeError, ValueError):
            self._send(400, {"error": "Invalid request or conflicting record"})
        except OSError:
            self._send(500, {"error": "Local storage operation failed"})

    def do_GET(self):
        self._run()

    def do_POST(self):
        self._run(True)


def main():
    root = load_config()
    port = int(os.environ.get("BME_PORT", "8765"))
    if not 1024 <= port <= 65535:
        raise ValueError("BME_PORT must be 1024-65535")
    service = Service(root)
    handler = type("LocalHandler", (Handler,), {"service": service, "token": secrets.token_urlsafe(32), "port": port})
    try:
        server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    except OSError as exc:
        raise SystemExit(f"Cannot bind 127.0.0.1:{port}; check whether the port is already in use") from exc
    print(f"BME synthetic development server: http://127.0.0.1:{port}/", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
