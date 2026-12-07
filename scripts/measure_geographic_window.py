"""One synthetic local geographic-window baseline on the current machine."""
import json
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.app import Service


def rss_kib():
    for line in Path("/proc/self/status").read_text().splitlines():
        if line.startswith("VmRSS:"):
            return int(line.split()[1])
    return None


def measure(operation):
    start = time.perf_counter()
    result = operation()
    return (time.perf_counter() - start) * 1000, result


def main():
    with tempfile.TemporaryDirectory(prefix="bme-synthetic-geo-benchmark-") as tmp:
        root = Path(tmp)
        service = Service(root)
        inv = service.post("/api/investigations", {"title": "Invented geographic benchmark"})["id"]
        geometry = {"type": "Polygon", "coordinates": [[
            [-105.2, 39.6], [-104.8, 39.6], [-104.8, 40.0], [-105.2, 40.0], [-105.2, 39.6],
        ]]}
        boundary_ms, boundary = measure(lambda: service.post(f"/api/investigations/{inv}/boundaries", {
            "region": "conus", "source_label": "Synthetic benchmark outline",
            "justification": "Invented for performance measurement", "uncertainty_m": 100,
            "geojson": geometry,
        }))
        grid_ms, grid = measure(lambda: service.post(f"/api/investigations/{inv}/grids", {
            "boundary_id": boundary["id"], "resolution_m": 1000, "outside_reserve": 0.1,
        }))
        detail_ms, detail = measure(lambda: service.get(f"/api/investigations/{inv}/grids/{grid['id']}"))
        x0, y0, x1, y1 = detail["projected_bounds"]
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        path = f"/api/investigations/{inv}/grids/{grid['id']}/cells?xmin={cx-9500}&ymin={cy-9500}&xmax={cx+9500}&ymax={cy+9500}"
        samples = []
        cells = []
        for _ in range(5):
            elapsed, cells = measure(lambda: service.get(path))
            samples.append(elapsed)
        print(json.dumps({
            "conditions": {"cpu_count": os.cpu_count(), "window_m": 19000, "resolution_m": 1000,
                           "samples": len(samples), "scope": "direct local Service calls; no browser or HTTP"},
            "measurements": {"boundary_create_ms": round(boundary_ms, 2), "grid_create_ms": round(grid_ms, 2),
                             "grid_detail_ms": round(detail_ms, 2), "window_cell_count": len(cells),
                             "window_median_ms": round(statistics.median(samples), 2),
                             "window_max_ms": round(max(samples), 2), "process_rss_kib": rss_kib(),
                             "sqlite_bytes": (root / "bme.sqlite3").stat().st_size},
        }, indent=2))


if __name__ == "__main__":
    main()
