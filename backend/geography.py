"""Synthetic-only, bounded equal-area geographic foundation.

Boundaries are stored as WGS84 GeoJSON. Cells are virtual projected-meter squares:
only a requested window is intersected with the boundary. No external data is read.
"""
from __future__ import annotations

import json
import math
import re

import pyproj
import shapely
from pyproj import Transformer, network
from pyproj.exceptions import ProjError
from shapely.errors import GEOSException
from shapely.geometry import box, mapping, shape

network.set_network_enabled(False)

REGIONS = {
    "conus": {"crs": "EPSG:5070", "bounds": (-125.0, 24.0, -66.0, 50.0)},
    "alaska": {"crs": "EPSG:3338", "bounds": (-180.0, 50.0, -129.0, 72.0)},
}
RESOLUTIONS_M = {20, 100, 250, 1000, 10000}
MAX_VERTICES = 2000
MAX_VIEW_CELLS = 400
ENGINE_VERSION = f"pyproj={pyproj.__version__};proj={pyproj.proj_version_str};shapely={shapely.__version__};geos={shapely.geos_version_string}"


class GeoError(ValueError):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def number(value, name: str, low: float, high: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise GeoError(f"Invalid {name}")
    result = float(value)
    if not math.isfinite(result) or not low <= result <= high:
        raise GeoError(f"Invalid {name}")
    return result


def _rings(geometry, region):
    if not isinstance(geometry, dict) or geometry.get("type") not in ("Polygon", "MultiPolygon"):
        raise GeoError("A GeoJSON Polygon or MultiPolygon is required")
    if "crs" in geometry:
        raise GeoError("GeoJSON must use WGS84 longitude/latitude, without a crs field")
    polygons = [geometry.get("coordinates")] if geometry["type"] == "Polygon" else geometry.get("coordinates")
    if not isinstance(polygons, list) or not polygons:
        raise GeoError("Invalid GeoJSON coordinates")
    bounds = REGIONS[region]["bounds"]
    count = 0
    for polygon in polygons:
        if not isinstance(polygon, list) or not polygon:
            raise GeoError("Invalid polygon rings")
        for ring in polygon:
            if not isinstance(ring, list) or len(ring) < 4:
                raise GeoError("Polygon rings must have at least four points")
            if ring[0] != ring[-1]:
                raise GeoError("Polygon rings must be closed")
            count += len(ring)
            if count > MAX_VERTICES:
                raise GeoError("Boundary has too many vertices", 413)
            for point in ring:
                if not isinstance(point, list) or len(point) != 2:
                    raise GeoError("Coordinates must be longitude/latitude pairs")
                lon = number(point[0], "longitude", -180, 180)
                lat = number(point[1], "latitude", -90, 90)
                if not (bounds[0] <= lon <= bounds[2] and bounds[1] <= lat <= bounds[3]):
                    raise GeoError("Boundary is outside the selected region's supported area")


def _transformer(crs: str, inverse=False):
    return Transformer.from_crs(crs if inverse else "EPSG:4326",
                                "EPSG:4326" if inverse else crs, always_xy=True)


def projected(geometry, crs: str):
    transformer = _transformer(crs)
    try:
        result = shapely.transform(geometry, lambda x, y: transformer.transform(x, y, errcheck=True), interleaved=False)
    except (ProjError, GEOSException, ValueError, OverflowError) as exc:
        raise GeoError("Boundary projection failed") from exc
    if result.is_empty or not result.is_valid or not math.isfinite(result.area) or result.area <= 0:
        raise GeoError("Projected boundary is invalid or empty")
    return result


def validate_boundary(raw, region: str):
    if region not in REGIONS:
        raise GeoError("Choose CONUS or Alaska")
    if not isinstance(raw, dict):
        raise GeoError("GeoJSON object required")
    if "crs" in raw:
        raise GeoError("GeoJSON must use WGS84 longitude/latitude, without a crs field")
    if raw.get("type") == "Feature":
        raw = raw.get("geometry")
    _rings(raw, region)
    try:
        wgs = shape(raw)
    except (TypeError, ValueError, KeyError, IndexError, GEOSException) as exc:
        raise GeoError("Invalid GeoJSON geometry") from exc
    if wgs.is_empty or not wgs.is_valid or wgs.area <= 0:
        raise GeoError("Boundary topology is invalid or empty")
    crs = REGIONS[region]["crs"]
    local = projected(wgs, crs)
    return json.dumps(mapping(wgs), separators=(",", ":")), crs, local.area


def boundary_geometry(row):
    if row["engine_version"] != ENGINE_VERSION:
        raise GeoError("Geographic engine version changed; review this boundary before analysis", 409)
    try:
        geometry = shape(json.loads(row["geometry_json"]))
    except (TypeError, ValueError, KeyError, IndexError, GEOSException) as exc:
        raise GeoError("Stored boundary geometry is invalid", 409) from exc
    return projected(geometry, row["crs"])


def grid_metadata(grid, boundary):
    if grid["engine_version"] != ENGINE_VERSION:
        raise GeoError("Geographic engine version changed; review this grid before analysis", 409)
    local = boundary_geometry(boundary)
    return {
        "id": grid["id"], "investigation_id": grid["investigation_id"],
        "boundary_id": grid["boundary_id"], "boundary_version": boundary["version"],
        "region": boundary["region"], "crs": boundary["crs"],
        "resolution_m": grid["resolution_m"], "outside_reserve": grid["outside_reserve"],
        "boundary_area_m2": boundary["projected_area_m2"],
        "projected_bounds": list(local.bounds), "projected_boundary": mapping(local),
        "model_label": "Uncalibrated area-weighted initial prior",
        "created_at": grid["created_at"],
    }


def cell_id(ix: int, iy: int) -> str:
    return f"{ix}:{iy}"


def _cell(grid, boundary, local, inverse, ix: int, iy: int):
    step = grid["resolution_m"]
    x0, y0 = ix * step, iy * step
    cut = local.intersection(box(x0, y0, x0 + step, y0 + step))
    effective = cut.area
    if effective <= 0:
        return None
    centroid = cut.centroid
    lon, lat = inverse.transform(centroid.x, centroid.y, errcheck=True)
    return {
        "id": cell_id(ix, iy), "grid_id": grid["id"], "investigation_id": grid["investigation_id"],
        "ix": ix, "iy": iy, "projected_bounds": [x0, y0, x0 + step, y0 + step],
        "projected_geometry": mapping(cut), "centroid_projected": [centroid.x, centroid.y],
        "centroid_lonlat": [lon, lat],
        "nominal_area_m2": step * step, "effective_area_m2": effective,
        "prior_probability": (1 - grid["outside_reserve"]) * effective / boundary["projected_area_m2"],
        "outside_reserve": grid["outside_reserve"], "status": "uninvestigated",
        "model_label": "Uncalibrated area-weighted initial prior",
    }


def cells_in_window(grid, boundary, bounds):
    if grid["engine_version"] != ENGINE_VERSION:
        raise GeoError("Geographic engine version changed; review this grid before analysis", 409)
    if not isinstance(bounds, (list, tuple)) or len(bounds) != 4:
        raise GeoError("Projected viewport bounds are required")
    xmin, ymin, xmax, ymax = [number(value, "viewport coordinate", -20_000_000, 20_000_000) for value in bounds]
    if xmin >= xmax or ymin >= ymax:
        raise GeoError("Invalid viewport bounds")
    local = boundary_geometry(boundary)
    left, bottom, right, top = local.bounds
    xmin, ymin, xmax, ymax = max(xmin, left), max(ymin, bottom), min(xmax, right), min(ymax, top)
    if xmin >= xmax or ymin >= ymax:
        return []
    step = grid["resolution_m"]
    first_x, last_x = math.floor(xmin / step), math.ceil(xmax / step) - 1
    first_y, last_y = math.floor(ymin / step), math.ceil(ymax / step) - 1
    if (last_x - first_x + 1) * (last_y - first_y + 1) > MAX_VIEW_CELLS:
        raise GeoError("Zoom in: this view exceeds the 400-cell limit", 413)
    cells = []
    inverse = _transformer(boundary["crs"], inverse=True)
    for iy in range(first_y, last_y + 1):
        for ix in range(first_x, last_x + 1):
            cell = _cell(grid, boundary, local, inverse, ix, iy)
            if cell is not None:
                cells.append(cell)
    return cells


def get_cell(grid, boundary, identifier: str):
    if grid["engine_version"] != ENGINE_VERSION:
        raise GeoError("Geographic engine version changed; review this grid before analysis", 409)
    match = re.fullmatch(r"(-?\d{1,9}):(-?\d{1,9})", identifier)
    if not match:
        raise GeoError("Invalid cell ID")
    local = boundary_geometry(boundary)
    return _cell(grid, boundary, local, _transformer(boundary["crs"], inverse=True), int(match[1]), int(match[2]))
