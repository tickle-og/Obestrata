"""Measure synthetic probability operations on the current local machine."""
import io
import json
import resource
import statistics
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.app import Service


def rectangle(x0, y0, x1, y1):
    return {"type": "Polygon", "coordinates": [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]]}


def measure(operation, repeats):
    timings = []
    result = None
    for _ in range(repeats):
        started = time.perf_counter()
        result = operation()
        timings.append((time.perf_counter() - started) * 1000)
    return statistics.median(timings), result


def main():
    with tempfile.TemporaryDirectory(prefix="bme-synthetic-probability-benchmark-") as temp:
        app = Service(Path(temp))
        inv = app.post("/api/investigations", {"title": "Invented probability benchmark"})["id"]
        base = f"/api/investigations/{inv}"
        hypotheses = [app.post(base + "/hypotheses", {
            "statement": f"Invented idea {n}", "test_criteria": "Synthetic measurement"})["id"]
            for n in (1, 2)]
        evidence = []
        sources = []
        for n in (1, 2):
            source = app.post(base + "/sources", {
                "title": f"Invented source {n}", "acquisition_method": "Created for benchmark"})["id"]
            data = f"synthetic evidence {n}".encode()
            asset = app.upload(inv, source, f"fixture-{n}.txt", "text/plain", io.BytesIO(data), len(data))["id"]
            item = app.post(base + "/evidence", {
                "source_id": source, "asset_id": asset, "title": f"Invented observation {n}",
                "classification": "synthetic", "kind": "observation",
                "provenance_note": "Synthetic fixture"})["id"]
            sources.append(source)
            evidence.append(item)
        boundary = app.post(base + "/boundaries", {
            "region": "conus", "source_label": "Invented benchmark area",
            "justification": "Synthetic measurement", "uncertainty_m": 0,
            "geojson": rectangle(-105.12, 39.65, -105.00, 39.75)})["id"]
        geographic = app.post(base + "/models", {
            "source_label": "Invented base map", "justification": "Synthetic measurement",
            "resolution_m": 1000, "outside_reserve": 0.1,
            "regions": [{"region": "conus", "boundary_id": boundary, "weight": 1}]})["id"]
        note = app.post(base + "/annotations", {
            "region": "conus", "title": "Invented half area", "note": "Synthetic measurement",
            "correlation_note": "Separate invented source", "kind": "observation",
            "proposed_effect": "none", "source_id": sources[0], "evidence_id": evidence[0],
            "geojson": rectangle(-105.12, 39.65, -105.06, 39.75)})
        app.post(base + f"/annotations/{note['id']}/reviews", {
            "decision": "accept", "note": "Reviewed invented fixture"})
        likelihoods = {hypotheses[0]: 2, hypotheses[1]: 0.5}
        model = app.post(base + "/probability-models", {
            "geographic_model_id": geographic, "title": "Invented comparison",
            "reason": "Synthetic performance measurement",
            "scenarios": [{"hypothesis_id": hypothesis, "prior_weight": 0.5,
                           "location_priors": {"conus": 0.9, "outside": 0.1}}
                          for hypothesis in hypotheses],
            "updates": [
                {"evidence_id": evidence[0], "target": "area",
                 "annotation_revision_id": note["revision_id"], "dependency_group": "source one",
                 "independence_note": "One reviewed invented map observation",
                 "likelihoods": likelihoods},
                {"evidence_id": evidence[1], "target": "outside",
                 "annotation_revision_id": None, "dependency_group": "source two",
                 "independence_note": "Separate invented source",
                 "likelihoods": {hypotheses[0]: 0.75, hypotheses[1]: 1.25}},
            ]})["id"]
        region = app.get(base + f"/models/{geographic}/regions/conus")
        x0, y0, x1, y1 = region["projected_bounds"]
        detail_path = base + f"/probability-models/{model}"
        cells_path = detail_path + f"/regions/conus/cells?xmin={x0}&ymin={y0}&xmax={x1}&ymax={y1}"
        detail_ms, detail = measure(lambda: app.get(detail_path), 10)
        cells_ms, cells = measure(lambda: app.get(cells_path), 10)
        sensitivity_ms, sensitivity = measure(lambda: app.get(detail_path + "/sensitivity"), 5)
        print(json.dumps({
            "synthetic_only": True, "hypotheses": 2, "updates": 2,
            "cells_returned": len(cells),
            "detail_median_ms": round(detail_ms, 2),
            "cells_median_ms": round(cells_ms, 2),
            "sensitivity_median_ms": round(sensitivity_ms, 2),
            "rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            "mass_sum": round(detail["summary"]["outside"]["result_share"] +
                              sum(row["result_share"] for row in detail["summary"]["regions"]), 12),
            "leave_one_out_count": len(sensitivity["leave_one_out"]),
        }, sort_keys=True))


if __name__ == "__main__":
    main()
