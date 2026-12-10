"""Offline encrypted backup and restore for synthetic development data only."""
from __future__ import annotations

import argparse
import getpass
import hashlib
import json
import os
import re
import shutil
import sqlite3
import stat
import subprocess
import tempfile
import zipfile
from pathlib import Path

from backend.app import SCHEMA_VERSION, Service, _asset_paths, _digest_file, _fsync_dir, _no_symlinks, _safe_dir, _single_instance, load_config

FORMAT = "bme-synthetic-backup-v1"
MAX_FILES = 10_000
MAX_TOTAL = 2 * 1024 * 1024 * 1024
MAX_MANIFEST = 2 * 1024 * 1024
RESTORE_SCHEMAS = {3, 4, 5, 6, 7, 8, SCHEMA_VERSION}


class BackupError(ValueError):
    pass


def _synthetic_path(value: str | Path, prefix: str, suffix: str = "") -> Path:
    path = Path(value)
    if (not path.is_absolute() or path.parent != Path("/tmp")
            or not re.fullmatch(re.escape(prefix) + r"[A-Za-z0-9_-]+" + re.escape(suffix), path.name)):
        raise BackupError(f"Expected a /tmp/{prefix}* path")
    _no_symlinks(path.parent)
    return path


def _configured_root(value: str | Path) -> Path:
    root = _synthetic_path(value, "bme-synthetic-")
    return load_config({"RESEARCH_DATA_DIR": str(root), "RESEARCH_PRIVACY_MODE": "local",
                        "ALLOW_EXTERNAL_AI_DATA": "false", "ALLOW_EXTERNAL_GEOCODING": "false",
                        "ALLOW_EXTERNAL_TELEMETRY": "false", "BME_SYNTHETIC_ONLY": "true"})


def _verify_store(root: Path, db_file: Path, allowed_schemas=None):
    _no_symlinks(db_file)
    db = sqlite3.connect(db_file)
    try:
        if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise BackupError("SQLite integrity check failed")
        if db.execute("PRAGMA user_version").fetchone()[0] not in (allowed_schemas or {SCHEMA_VERSION}):
            raise BackupError("Unexpected database schema version")
        for ident, inv, size, expected in db.execute("SELECT id,investigation_id,size,sha256 FROM assets"):
            _, path = _asset_paths(root, inv, ident)
            if _digest_file(path, size) != expected:
                raise BackupError("Original asset integrity check failed")
        if db.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise BackupError("SQLite foreign-key check failed")
    finally:
        db.close()


def _workspace_files(root: Path):
    base = root / "workspaces"
    _no_symlinks(base)
    if not base.exists():
        return
    for parent, directories, filenames in os.walk(base, followlinks=False):
        folder = Path(parent)
        _no_symlinks(folder)
        for name in directories:
            _no_symlinks(folder / name)
        for name in filenames:
            path = folder / name
            _no_symlinks(path)
            if not stat.S_ISREG(path.lstat().st_mode):
                raise BackupError("Unsupported file in synthetic workspace")
            yield path


def _write_zip(root: Path, snapshot: Path, output: Path):
    manifest = {"format": FORMAT, "schema": SCHEMA_VERSION, "files": {}}
    files = [("bme.sqlite3", snapshot)]
    for path in _workspace_files(root):
        if len(files) >= MAX_FILES:
            raise BackupError("Too many files for this backup format")
        files.append((path.relative_to(root).as_posix(), path))
    total = 0
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_STORED, allowZip64=True) as archive:
        for name, path in files:
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
            try:
                info = os.fstat(fd)
                if not stat.S_ISREG(info.st_mode):
                    raise BackupError("Unsupported file in synthetic workspace")
                total += info.st_size
                if total > MAX_TOTAL:
                    raise BackupError("Synthetic backup exceeds the 2 GiB limit")
                digest = hashlib.sha256()
                with os.fdopen(fd, "rb", closefd=False) as src, archive.open(name, "w") as dst:
                    for chunk in iter(lambda: src.read(65536), b""):
                        dst.write(chunk)
                        digest.update(chunk)
                manifest["files"][name] = {"size": info.st_size, "sha256": digest.hexdigest()}
            finally:
                os.close(fd)
        encoded = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()
        if len(encoded) > MAX_MANIFEST:
            raise BackupError("Backup manifest exceeds size limit")
        archive.writestr("manifest.json", encoded)
    with output.open("rb") as src:
        os.fsync(src.fileno())


def _gpg(source: Path, output: Path, passphrase: bytes, decrypt: bool, home: Path):
    if len(passphrase) < 12:
        raise BackupError("Backup passphrase must contain at least 12 bytes")
    if not shutil.which("gpg"):
        raise BackupError("GnuPG is required for encrypted backup and restore")
    home.mkdir(mode=0o700)
    operation = ["--decrypt"] if decrypt else ["--symmetric", "--cipher-algo", "AES256"]
    command = ["gpg", "--no-options", "--homedir", str(home), "--batch", "--yes", "--no-tty",
               "--pinentry-mode", "loopback", "--no-symkey-cache", "--passphrase-fd", "0",
               "--output", str(output), *operation, str(source)]
    try:
        result = subprocess.run(command, input=passphrase + b"\n", stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, timeout=120, check=False)
    finally:
        if shutil.which("gpgconf"):
            try:
                subprocess.run(["gpgconf", "--homedir", str(home), "--kill", "gpg-agent"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5, check=False)
            except (OSError, subprocess.TimeoutExpired):
                pass
    if result.returncode != 0:
        raise BackupError("Backup encryption or decryption failed")


def create_backup(data_dir: str | Path, output: str | Path, passphrase: bytes) -> Path:
    root = _configured_root(data_dir)
    destination = _synthetic_path(output, "bme-synthetic-backup-", ".gpg")
    if destination.exists() or destination.is_symlink():
        raise BackupError("Backup destination already exists")
    with _single_instance(root):
        Service(root)  # Reconcile sealed imports before taking an offline snapshot.
        _verify_store(root, root / "bme.sqlite3")
        with tempfile.TemporaryDirectory(prefix=".backup-", dir=root) as temporary:
            work = Path(temporary)
            snapshot = work / "snapshot.sqlite3"
            source_db = sqlite3.connect(root / "bme.sqlite3")
            target_db = sqlite3.connect(snapshot)
            try:
                source_db.backup(target_db)
            finally:
                target_db.close()
                source_db.close()
            _verify_store(root, snapshot)
            plain = work / "snapshot.zip"
            _write_zip(root, snapshot, plain)
            encrypted = work / "encrypted.gpg"
            _gpg(plain, encrypted, passphrase, False, work / "gnupg")
            os.chmod(encrypted, 0o600)
            with encrypted.open("rb") as src:
                os.fsync(src.fileno())
            os.link(encrypted, destination, follow_symlinks=False)
            _fsync_dir(destination.parent)
    return destination


def _archive_name(name: str) -> bool:
    if name == "bme.sqlite3":
        return True
    parts = Path(name).parts
    return (len(parts) >= 3 and parts[0] == "workspaces" and all(part not in ("", ".", "..") for part in parts)
            and Path(name).as_posix() == name and not name.startswith("/") and "\\" not in name and "\x00" not in name)


def _extract_verified(plain: Path, destination: Path):
    with zipfile.ZipFile(plain) as archive:
        infos = archive.infolist()
        if len(infos) > MAX_FILES + 1 or len({item.filename for item in infos}) != len(infos):
            raise BackupError("Invalid backup entry count or duplicate names")
        if "manifest.json" not in {item.filename for item in infos}:
            raise BackupError("Backup manifest is missing")
        with archive.open("manifest.json") as src:
            manifest_bytes = src.read(MAX_MANIFEST + 1)
        if len(manifest_bytes) > MAX_MANIFEST:
            raise BackupError("Backup manifest exceeds size limit")
        try:
            manifest = json.loads(manifest_bytes)
            files = manifest["files"]
        except (ValueError, KeyError, TypeError) as exc:
            raise BackupError("Invalid backup manifest") from exc
        if (manifest.get("format") != FORMAT or type(manifest.get("schema")) is not int
                or manifest["schema"] not in RESTORE_SCHEMAS or not isinstance(files, dict)):
            raise BackupError("Unsupported backup format or schema")
        if set(files) != {item.filename for item in infos} - {"manifest.json"} or "bme.sqlite3" not in files:
            raise BackupError("Backup entries do not match manifest")
        total = 0
        for info in infos:
            if info.filename == "manifest.json":
                continue
            name = info.filename
            if not _archive_name(name) or info.compress_type != zipfile.ZIP_STORED:
                raise BackupError("Unsafe or compressed backup entry")
            mode = info.external_attr >> 16
            if mode and stat.S_IFMT(mode) not in (0, stat.S_IFREG):
                raise BackupError("Unsupported backup entry type")
            details = files[name]
            if (not isinstance(details, dict) or not isinstance(details.get("size"), int)
                    or details["size"] < 0 or not isinstance(details.get("sha256"), str)
                    or not re.fullmatch(r"[0-9a-f]{64}", details["sha256"])):
                raise BackupError("Invalid backup file manifest")
            total += details["size"]
            if total > MAX_TOTAL or info.file_size != details["size"]:
                raise BackupError("Backup size limit or manifest mismatch")
        for info in infos:
            if info.filename == "manifest.json":
                continue
            target = destination / info.filename
            _safe_dir(target.parent)
            digest = hashlib.sha256()
            remaining = files[info.filename]["size"]
            fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, "wb") as dst, archive.open(info) as src:
                while remaining:
                    chunk = src.read(min(65536, remaining))
                    if not chunk:
                        raise BackupError("Truncated backup entry")
                    dst.write(chunk)
                    digest.update(chunk)
                    remaining -= len(chunk)
                if src.read(1) or digest.hexdigest() != files[info.filename]["sha256"]:
                    raise BackupError("Backup file checksum mismatch")
                dst.flush()
                os.fsync(dst.fileno())
            _fsync_dir(target.parent)
        return manifest["schema"]


def restore_backup(archive_path: str | Path, data_dir: str | Path, passphrase: bytes) -> Path:
    archive = _synthetic_path(archive_path, "bme-synthetic-backup-", ".gpg")
    destination = _synthetic_path(data_dir, "bme-synthetic-")
    _no_symlinks(archive)
    if not archive.is_file() or destination.exists() or destination.is_symlink():
        raise BackupError("Archive missing or restore destination already exists")
    with tempfile.TemporaryDirectory(prefix="bme-decrypt-") as temporary:
        work = Path(temporary)
        plain = work / "decrypted.zip"
        _gpg(archive, plain, passphrase, True, work / "gnupg")
        destination.mkdir(mode=0o700)
        marker = destination / ".restore-incomplete"
        try:
            fd = os.open(marker, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, "w") as stream:
                stream.write("Synthetic restore is incomplete; do not launch this directory.\n")
                stream.flush()
                os.fsync(stream.fileno())
            _fsync_dir(destination)
        except Exception:
            marker.unlink(missing_ok=True)
            destination.rmdir()  # Only an empty directory created above can be removed.
            raise
        try:
            schema = _extract_verified(plain, destination)
            _verify_store(destination, destination / "bme.sqlite3", {schema})
            marker.unlink()
            _fsync_dir(destination)
        except Exception:
            # Keep partial bytes and the marker for explicit human review.
            raise
    return destination


def main():
    parser = argparse.ArgumentParser(description="Offline encrypted backup of synthetic BME development data")
    sub = parser.add_subparsers(dest="action", required=True)
    create = sub.add_parser("create")
    create.add_argument("--data-dir", required=True)
    create.add_argument("--output", required=True)
    restore = sub.add_parser("restore")
    restore.add_argument("--input", required=True)
    restore.add_argument("--data-dir", required=True)
    args = parser.parse_args()
    password = getpass.getpass("Backup passphrase: ").encode()
    if args.action == "create":
        confirm = getpass.getpass("Confirm passphrase: ").encode()
        if password != confirm:
            raise SystemExit("Passphrases do not match")
        create_backup(args.data_dir, args.output, password)
        print("Encrypted synthetic backup created")
    else:
        restore_backup(args.input, args.data_dir, password)
        print("Synthetic backup restored and verified")


if __name__ == "__main__":
    main()
