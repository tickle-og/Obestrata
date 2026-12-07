"""Bounded, read-only extraction of synthetic vector features from a GeoPackage."""
from __future__ import annotations

import json
import sqlite3
import struct

import shapely
from shapely.geometry import mapping
from shapely.ops import unary_union

from backend import geography as geo

MAX_GPKG_BYTES = 2 * 1024 * 1024
MAX_FEATURES = 100
SUPPORTED_SRS = {4326: "EPSG:4326", 5070: "EPSG:5070", 3338: "EPSG:3338"}
ENVELOPE_BYTES = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}


def _geometry(blob, expected_srs):
    if not isinstance(blob, bytes) or len(blob) < 9 or blob[:2] != b"GP" or blob[2] != 0:
        raise geo.GeoError("Invalid GeoPackage geometry header")
    flags = blob[3]
    envelope = (flags >> 1) & 7
    if flags & 0xE0 or flags & 0x10 or envelope not in ENVELOPE_BYTES:
        raise geo.GeoError("Unsupported or empty GeoPackage geometry")
    endian = "<" if flags & 1 else ">"
    srs = struct.unpack(endian + "i", blob[4:8])[0]
    offset = 8 + ENVELOPE_BYTES[envelope]
    if srs != expected_srs or len(blob) <= offset:
        raise geo.GeoError("GeoPackage feature CRS differs from its table metadata")
    try:
        result = shapely.from_wkb(blob[offset:])
    except (shapely.errors.GEOSException, ValueError, TypeError) as exc:
        raise geo.GeoError("Invalid GeoPackage WKB geometry") from exc
    if result is None or result.is_empty or not result.is_valid or shapely.has_z(result):
        raise geo.GeoError("GeoPackage geometry must be valid, nonempty, and two-dimensional")
    return result


def extract(data: bytes, region: str, purpose: str, table_name: str = ""):
    if not isinstance(data, bytes) or not 0 < len(data) <= MAX_GPKG_BYTES:
        raise geo.GeoError("GeoPackage must be 1 byte to 2 MiB", 413)
    if not data.startswith(b"SQLite format 3\x00"):
        raise geo.GeoError("Invalid GeoPackage SQLite header")
    if region not in geo.REGIONS or purpose not in {"boundary", "reference"}:
        raise geo.GeoError("Choose a supported region and GeoPackage purpose")
    try:
        db = sqlite3.connect(":memory:")
        try:
            db.deserialize(data)
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("PRAGMA query_only=ON")
            db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, MAX_GPKG_BYTES)
            if db.execute("PRAGMA application_id").fetchone()[0] != 0x47504B47:
                raise geo.GeoError("SQLite file is not marked as a GeoPackage")
            tables = db.execute(
                "SELECT gc.table_name,gc.column_name,gc.srs_id,gc.z,gc.m "
                "FROM gpkg_geometry_columns AS gc JOIN gpkg_contents AS c "
                "ON c.table_name=gc.table_name AND c.data_type='features' "
                "JOIN sqlite_master AS sm ON sm.name=gc.table_name AND sm.type='table'"
            ).fetchall()
            selected = [row for row in tables if row[0] == table_name] if table_name else tables
            if len(selected) != 1:
                raise geo.GeoError("Specify one GeoPackage feature table")
            name, column, srs, z, m = selected[0]
            if srs not in SUPPORTED_SRS or z != 0 or m != 0:
                raise geo.GeoError("GeoPackage table requires 2D EPSG:4326, 5070, or 3338")
            if not name.isidentifier() or not column.isidentifier():
                raise geo.GeoError("Unsupported GeoPackage table or geometry column name")
            rows = db.execute(f'SELECT "{column}" FROM "{name}" LIMIT ?', (MAX_FEATURES + 1,)).fetchall()
            if not 1 <= len(rows) <= MAX_FEATURES:
                raise geo.GeoError("GeoPackage table must contain 1–100 features")
            shapes = [_geometry(row[0], srs) for row in rows]
            if sum(shapely.get_num_coordinates(item) for item in shapes) > geo.MAX_VERTICES:
                raise geo.GeoError("GeoPackage table has too many vertices", 413)
        finally:
            db.close()
    except (sqlite3.DatabaseError, sqlite3.OperationalError) as exc:
        raise geo.GeoError("Invalid or unsupported GeoPackage") from exc
    if srs != 4326:
        shapes = [geo.reproject(item, SUPPORTED_SRS[srs], "EPSG:4326") for item in shapes]
    if purpose == "boundary":
        if any(item.geom_type not in {"Polygon", "MultiPolygon"} for item in shapes):
            raise geo.GeoError("Boundary GeoPackage table must contain polygons only")
        merged = unary_union(shapes)
        geometry_json, crs, area = geo.validate_boundary(json.loads(json.dumps(mapping(merged))), region)
        return {"geometry_json": geometry_json, "crs": crs, "area_m2": area,
                "feature_count": len(shapes), "table": name}
    features = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": mapping(item), "properties": {}} for item in shapes]}
    geometry_json, _ = geo.validate_reference_layer(features, region)
    return {"geometry_json": geometry_json, "feature_count": len(shapes), "table": name}
