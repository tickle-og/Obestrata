"""Measure a small synthetic workflow on this WSL host; prints no research data."""
from __future__ import annotations

import json
import os
import select
import shutil
import signal
import socket
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[1]


def free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def start(root: Path, port: int):
    env = {**os.environ, "BME_SYNTHETIC_DIR": str(root), "BME_PORT": str(port)}
    started = time.perf_counter()
    process = subprocess.Popen(["bash", "./run-dev.sh"], cwd=ROOT, env=env,
                               stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE)
    token = None
    output = b""
    deadline = time.monotonic() + 40
    while time.monotonic() < deadline and token is None:
        if process.poll() is not None:
            raise RuntimeError("Synthetic server exited before startup")
        ready, _, _ = select.select([process.stdout], [], [], 0.5)
        if ready:
            output += os.read(process.stdout.fileno(), 4096)
            marker = b"Local access code (enter in the browser): "
            if marker in output:
                token = output.split(marker, 1)[1].split(b"\n", 1)[0].decode().strip()
    if token is None:
        stop(process)
        raise RuntimeError("Synthetic server startup timed out")
    return process, token, round((time.perf_counter() - started) * 1000, 1)


def stop(process):
    if process.poll() is None:
        process.send_signal(signal.SIGINT)
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.terminate()
            process.wait(timeout=5)
    if process.stdout:
        process.stdout.close()
    if process.stderr:
        process.stderr.close()


def rss_kib(pid):
    for line in Path(f"/proc/{pid}/status").read_text().splitlines():
        if line.startswith("VmRSS:"):
            return int(line.split()[1])
    raise RuntimeError("Process RSS unavailable")


def call(base, token, method, path, payload=None, extra_headers=None):
    headers = {"X-BME-Token": token}
    if method == "POST":
        headers["Origin"] = base
    if extra_headers:
        headers.update(extra_headers)
    if isinstance(payload, dict):
        payload = json.dumps(payload).encode()
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(base + path, data=payload, headers=headers, method=method)
    before = time.perf_counter()
    with urllib.request.urlopen(request, timeout=10) as response:
        result = json.loads(response.read())
    return result, round((time.perf_counter() - before) * 1000, 2)


def main():
    data_dir = Path(tempfile.mkdtemp(prefix="bme-synthetic-performance-"))
    process = None
    measurements = {}
    try:
        port = free_port()
        base = f"http://127.0.0.1:{port}"
        process, token, measurements["startup_ms"] = start(data_dir, port)
        measurements["idle_backend_rss_kib"] = rss_kib(process.pid)
        _, measurements["health_ms"] = call(base, token, "GET", "/api/health")
        inv, measurements["create_investigation_ms"] = call(base, token, "POST", "/api/investigations", {"title": "Synthetic performance case"})
        inv = inv["id"]
        source, measurements["create_source_ms"] = call(base, token, "POST", f"/api/investigations/{inv}/sources",
            {"title": "Invented source", "acquisition_method": "Created for performance measurement"})
        source = source["id"]
        body = b"x" * (1024 * 1024)
        asset, measurements["import_1mib_ms"] = call(base, token, "POST", f"/api/investigations/{inv}/assets", body,
            {"Content-Type": "application/octet-stream", "X-BME-Source": source, "X-BME-Filename": "synthetic.bin"})
        evidence, measurements["create_evidence_ms"] = call(base, token, "POST", f"/api/investigations/{inv}/evidence",
            {"source_id": source, "asset_id": asset["id"], "title": "Synthetic observation", "classification": "synthetic", "kind": "observation", "provenance_note": "Invented source"})
        hypothesis, measurements["create_hypothesis_ms"] = call(base, token, "POST", f"/api/investigations/{inv}/hypotheses",
            {"statement": "Invented proposition", "test_criteria": "Compare synthetic records"})
        _, measurements["link_evidence_ms"] = call(base, token, "POST", f"/api/investigations/{inv}/links",
            {"evidence_id": evidence["id"], "hypothesis_id": hypothesis["id"], "relation": "supports"})
        result, measurements["verify_1mib_ms"] = call(base, token, "GET", f"/api/investigations/{inv}/assets/{asset['id']}/verify")
        if not result["matches"]:
            raise RuntimeError("Synthetic original failed verification")
        listing = [call(base, token, "GET", f"/api/investigations/{inv}/evidence")[1] for _ in range(20)]
        measurements["list_evidence_median_ms"] = round(median(listing), 2)
        measurements["list_evidence_p95_ms"] = sorted(listing)[18]
        measurements["after_workflow_backend_rss_kib"] = rss_kib(process.pid)
        stop(process)
        process = None
        process, token, measurements["restart_ms"] = start(data_dir, port)
        restored, measurements["list_after_restart_ms"] = call(base, token, "GET", f"/api/investigations/{inv}/evidence")
        if len(restored) != 1:
            raise RuntimeError("Synthetic record did not survive restart")
        print(json.dumps({"conditions": {"cpu_count": os.cpu_count(), "asset_mib": 1, "list_samples": 20,
                "scope": "loopback HTTP, Python backend and TypeScript compilation at startup"},
                "measurements": measurements}, indent=2))
    finally:
        if process is not None:
            stop(process)
        shutil.rmtree(data_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
