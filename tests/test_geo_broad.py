"""Synthetic combined geography, drawing, reference, and GeoPackage checks."""
import io
import http.client
import json
import math
import sqlite3
import struct
import tempfile
import threading
import unittest
from pathlib import Path

from backend.app import ApiError, Handler, LimitedHTTPServer, Service

try:
    import shapely
    from shapely.geometry import Polygon
except ImportError:
    shapely = None


@unittest.skipUnless(shapely is not None, "Install requirements-geo.txt")
class BroadGeographyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="bme-synthetic-broad-geo-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.app = Service(self.root)
        self.inv = self.app.post("/api/investigations", {"title": "Invented broad geography"})["id"]

    def boundary(self, region, ring):
        return self.app.post(f"/api/investigations/{self.inv}/boundaries", {
            "region": region, "source_label": "Synthetic polygon", "justification": "Invented fixture",
            "uncertainty_m": 100, "geojson": {"type": "Polygon", "coordinates": [ring]},
        })["id"]

    def _rectangle(self, x0, y0, x1, y1):
        return [[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]

    def _geopackage_bytes(self):
        with tempfile.TemporaryDirectory(prefix="bme-synthetic-gpkg-") as tmp:
            path = Path(tmp) / "invented.gpkg"
            with sqlite3.connect(path) as db:
                db.execute("PRAGMA application_id=1196444487")  # 'GPKG'
                db.execute("CREATE TABLE gpkg_contents (table_name TEXT,data_type TEXT)")
                db.execute("CREATE TABLE gpkg_geometry_columns (table_name TEXT,column_name TEXT,srs_id INTEGER,z INTEGER,m INTEGER)")
                db.execute("CREATE TABLE invented_features (id INTEGER PRIMARY KEY,geom BLOB)")
                db.execute("INSERT INTO gpkg_contents VALUES ('invented_features','features')")
                db.execute("INSERT INTO gpkg_geometry_columns VALUES ('invented_features','geom',4326,0,0)")
                polygon = Polygon(self._rectangle(-105.05, 39.70, -105.00, 39.74))
                blob = b"GP\x00\x01" + struct.pack("<i", 4326) + shapely.to_wkb(polygon)
                db.execute("INSERT INTO invented_features(geom) VALUES (?)", (blob,))
                db.commit()
            return path.read_bytes()

    def test_two_region_mass_and_exclusion_are_normalized(self):
        conus = self.boundary("conus", self._rectangle(-105.05, 39.70, -105.00, 39.74))
        exclude = self.boundary("conus", self._rectangle(-105.04, 39.71, -105.03, 39.72))
        alaska = self.boundary("alaska", self._rectangle(-151.05, 60.00, -151.00, 60.04))
        model = self.app.post(f"/api/investigations/{self.inv}/models", {
            "source_label": "Two invented regions", "justification": "Independent synthetic starting assumption",
            "resolution_m": 1000, "outside_reserve": 0.2,
            "regions": [
                {"region": "conus", "boundary_id": conus, "exclusion_ids": [exclude], "weight": 0.6},
                {"region": "alaska", "boundary_id": alaska, "weight": 0.4},
            ],
        })
        summary = self.app.get(f"/api/investigations/{self.inv}/models/{model['id']}")
        self.assertEqual({row["region"] for row in summary["regions"]}, {"conus", "alaska"})
        self.assertTrue(math.isclose(sum(row["probability"] for row in summary["regions"]) + 0.2, 1))
        total = 0.0
        for region, expected in (("conus", 0.48), ("alaska", 0.32)):
            path = f"/api/investigations/{self.inv}/models/{model['id']}/regions/{region}"
            detail = self.app.get(path)
            self.assertEqual(detail["crs"], "EPSG:5070" if region == "conus" else "EPSG:3338")
            self.assertTrue(math.isclose(detail["region_probability"], expected))
            self.assertGreater(detail["candidate_cell_upper_bound"], 0)
            x0, y0, x1, y1 = detail["projected_bounds"]
            cells = self.app.get(f"{path}/cells?xmin={x0}&ymin={y0}&xmax={x1}&ymax={y1}")
            self.assertTrue(cells)
            self.assertTrue(all(cell["id"].startswith(region + ":") and cell["region"] == region for cell in cells))
            self.assertTrue(all(cell["prior_probability"] > 0 for cell in cells))
            self.assertTrue(math.isclose(sum(cell["effective_area_m2"] for cell in cells), detail["eligible_area_m2"], rel_tol=1e-10))
            self.assertTrue(math.isclose(sum(cell["prior_probability"] for cell in cells), expected, rel_tol=1e-10))
            total += sum(cell["prior_probability"] for cell in cells)
        self.assertTrue(math.isclose(total + 0.2, 1, rel_tol=1e-10))
        conus_detail = self.app.get(f"/api/investigations/{self.inv}/models/{model['id']}/regions/conus")
        self.assertLess(conus_detail["eligible_area_m2"], self.app.get(f"/api/investigations/{self.inv}/boundaries")[2]["projected_area_m2"])
        self.assertEqual(len(self.app.get(f"/api/investigations/{self.inv}/models")), 1)
        with sqlite3.connect(self.root / "bme.sqlite3") as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM geographic_model_regions").fetchone()[0], 2)

    def test_model_rejects_bad_weights_regions_and_cross_workspace_references(self):
        conus = self.boundary("conus", self._rectangle(-105.05, 39.70, -105.00, 39.74))
        alaska = self.boundary("alaska", self._rectangle(-151.05, 60.00, -151.00, 60.04))
        base = {"source_label": "Invented", "justification": "Synthetic", "resolution_m": 50000,
                "outside_reserve": 0.1, "regions": [{"region": "conus", "boundary_id": conus, "weight": 1}]}
        for changed in (
            {"regions": [{"region": "conus", "boundary_id": conus, "weight": 0.9}]},
            {"regions": [{"region": "conus", "boundary_id": alaska, "weight": 1}]},
            {"regions": [{"region": "conus", "boundary_id": conus, "exclusion_ids": [alaska], "weight": 1}]},
            {"resolution_m": 123}, {"outside_reserve": 1},
        ):
            with self.assertRaises(ApiError):
                self.app.post(f"/api/investigations/{self.inv}/models", {**base, **changed})
        other = self.app.post("/api/investigations", {"title": "Another invented workspace"})["id"]
        with self.assertRaises(ApiError):
            self.app.post(f"/api/investigations/{other}/models", base)
        first = self.app.post(f"/api/investigations/{self.inv}/models", base)
        second = self.app.post(f"/api/investigations/{self.inv}/models", base)
        self.assertEqual([first["version"], second["version"]], [1, 2])
        with sqlite3.connect(self.root / "bme.sqlite3") as db:
            db.execute("UPDATE geographic_models SET engine_version='different' WHERE id=?", (first["id"],))
        with self.assertRaises(ApiError) as error:
            self.app.get(f"/api/investigations/{self.inv}/models/{first['id']}/regions/conus")
        self.assertEqual(error.exception.code, 409)
        with self.assertRaises(ApiError) as error:
            self.app.get(f"/api/investigations/{self.inv}/models/{first['id']}")
        self.assertEqual(error.exception.code, 409)

    def test_drawing_and_offline_reference_layer(self):
        boundary_id = self.boundary("conus", self._rectangle(-105.05, 39.70, -105.00, 39.74))
        grid = self.app.post(f"/api/investigations/{self.inv}/grids", {
            "boundary_id": boundary_id, "resolution_m": 1000, "outside_reserve": 0.1})
        detail = self.app.get(f"/api/investigations/{self.inv}/grids/{grid['id']}")
        x0, y0, x1, y1 = detail["projected_bounds"]
        result = self.app.post(f"/api/investigations/{self.inv}/drawn-boundaries", {
            "region": "conus", "source_label": "Drawn synthetic exclusion", "justification": "Invented shape",
            "uncertainty_m": 100, "projected_points": [[x0+100, y0+100], [x0+300, y0+100], [x0+300, y0+300]],
        })
        self.assertEqual(result["version"], 2)
        layer = self.app.post(f"/api/investigations/{self.inv}/reference-layers", {
            "region": "conus", "source_label": "Invented linework",
            "geojson": {"type": "LineString", "coordinates": [[-105.04, 39.71], [-105.01, 39.73]]},
        })
        shown = self.app.get(f"/api/investigations/{self.inv}/reference-layers/{layer['id']}")
        self.assertEqual(shown["source_format"], "geojson")
        self.assertEqual(shown["projected_geometry"]["type"], "GeometryCollection")
        with self.assertRaises(ApiError):
            self.app.post(f"/api/investigations/{self.inv}/reference-layers", {
                "region": "conus", "source_label": "Bad point", "geojson": {"type": "Point", "coordinates": [-105, 39]}})

    def test_synthetic_geopackage_import_records_hash_and_rejects_bad_header(self):
        data = self._geopackage_bytes()
        result = self.app.import_geopackage(self.inv, io.BytesIO(data), len(data), "boundary", "conus", "Invented package")
        self.assertEqual(result["feature_count"], 1)
        self.assertEqual(len(result["source_sha256"]), 64)
        self.assertEqual(self.app.get(f"/api/investigations/{self.inv}/boundaries")[0]["source_format"], "geopackage")
        layer = self.app.import_geopackage(self.inv, io.BytesIO(data), len(data), "reference", "conus", "Invented package layer")
        self.assertEqual(layer["source_format"], "geopackage")
        with self.assertRaises(ApiError):
            self.app.import_geopackage(self.inv, io.BytesIO(b"not a package"), 13, "boundary", "conus", "Bad")

    def test_geopackage_binary_route_requires_local_access_and_imports(self):
        data = self._geopackage_bytes()
        handler = type("GeoTestHandler", (Handler,), {"service": self.app, "token": "synthetic-test-token", "port": 0})
        server = LimitedHTTPServer(("127.0.0.1", 0), handler)
        handler.port = server.server_port
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        origin = f"http://127.0.0.1:{server.server_port}"
        path = f"/api/investigations/{self.inv}/geopackage"
        headers = {"Origin": origin, "Content-Type": "application/geopackage+sqlite3",
                   "X-BME-Purpose": "boundary", "X-BME-Region": "conus",
                   "X-BME-Source-Label": "Invented%20package"}
        connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
        connection.request("POST", path, body=data, headers=headers)
        response = connection.getresponse()
        self.assertEqual(response.status, 403)
        response.read(); connection.close()
        connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
        connection.request("POST", path, body=data, headers={**headers, "X-BME-Token": "synthetic-test-token"})
        response = connection.getresponse()
        self.assertEqual(response.status, 201)
        result = json.loads(response.read())
        connection.close()
        self.assertEqual(result["feature_count"], 1)
        self.assertEqual(self.app.get(f"/api/investigations/{self.inv}/boundaries")[0]["source_label"], "Invented package")


if __name__ == "__main__":
    unittest.main()
