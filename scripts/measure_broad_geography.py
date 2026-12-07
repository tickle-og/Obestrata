"""Synthetic two-CRS, large-area virtual-grid baseline on this machine."""
import json
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.app import Service


def timed(operation):
    start = time.perf_counter()
    value = operation()
    return (time.perf_counter() - start) * 1000, value


def rectangle(x0, y0, x1, y1):
    return {"type": "Polygon", "coordinates": [[
        [x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0],
    ]]}


def rss_kib():
    for line in Path("/proc/self/status").read_text().splitlines():
        if line.startswith("VmRSS:"):
            return int(line.split()[1])
    return None


def main():
    with tempfile.TemporaryDirectory(prefix="bme-synthetic-broad-benchmark-") as tmp:
        root = Path(tmp)
        app = Service(root)
        inv = app.post("/api/investigations", {"title": "Invented broad area benchmark"})["id"]

        def boundary(region, geometry, label):
            return app.post(f"/api/investigations/{inv}/boundaries", {
                "region": region, "geojson": geometry, "source_label": label,
                "justification": "Synthetic performance fixture", "uncertainty_m": 1000,
            })["id"]

        conus = boundary("conus", rectangle(-124, 32, -100, 49), "Invented broad CONUS")
        alaska = boundary("alaska", rectangle(-170, 56, -135, 70), "Invented broad Alaska")
        exclusion = boundary("conus", rectangle(-111, 39, -110, 40), "Invented exclusion")
        create_ms, model = timed(lambda: app.post(f"/api/investigations/{inv}/models", {
            "source_label": "Invented two-region baseline", "justification": "Synthetic only",
            "resolution_m": 1000, "outside_reserve": 0.1,
            "regions": [
                {"region": "conus", "boundary_id": conus, "exclusion_ids": [exclusion], "weight": 0.6},
                {"region": "alaska", "boundary_id": alaska, "weight": 0.4},
            ],
        }))
        summary_ms, summary = timed(lambda: app.get(f"/api/investigations/{inv}/models/{model['id']}"))
        regions = {}
        for region in ("conus", "alaska"):
            path = f"/api/investigations/{inv}/models/{model['id']}/regions/{region}"
            detail_ms, detail = timed(lambda: app.get(path))
            x0, y0, x1, y1 = detail["projected_bounds"]
            cx, cy = (x0+x1)/2, (y0+y1)/2
            cells_path = f"{path}/cells?xmin={cx-9500}&ymin={cy-9500}&xmax={cx+9500}&ymax={cy+9500}"
            samples = [timed(lambda: app.get(cells_path)) for _ in range(5)]
            regions[region] = {
                "crs": detail["crs"], "eligible_area_km2": round(detail["eligible_area_m2"] / 1_000_000, 2),
                "candidate_cell_upper_bound": detail["candidate_cell_upper_bound"],
                "region_probability": detail["region_probability"],
                "detail_ms": round(detail_ms, 2), "window_cells": len(samples[-1][1]),
                "window_median_ms": round(statistics.median(value[0] for value in samples), 2),
                "window_max_ms": round(max(value[0] for value in samples), 2),
            }
        print(json.dumps({
            "conditions": {"cpu_count": os.cpu_count(), "resolution_m": 1000,
                           "window_m": 19000, "samples_per_region": 5,
                           "scope": "direct local Service calls, no HTTP or browser"},
            "measurements": {"model_create_ms": round(create_ms, 2),
                             "summary_ms": round(summary_ms, 2), "regions": regions,
                             "total_mass": sum(row["probability"] for row in summary["regions"]) + summary["outside_reserve"],
                             "process_rss_kib": rss_kib(),
                             "sqlite_bytes": (root / "bme.sqlite3").stat().st_size},
        }, indent=2))


if __name__ == "__main__":
    main()
