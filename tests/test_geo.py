"""Synthetic geographic foundation checks; no private research or network data."""
import importlib.util
import math
import sqlite3
import tempfile
import unittest
from pathlib import Path

from backend.app import ApiError, Service

HAS_GEO = bool(importlib.util.find_spec("pyproj") and importlib.util.find_spec("shapely"))


@unittest.skipUnless(HAS_GEO, "Install requirements-geo.txt in the project virtual environment")
class GeographicFoundationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="bme-synthetic-geographic-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.app = Service(self.root)
        self.inv = self.app.post("/api/investigations", {"title": "Invented geographic test"})["id"]
        self.polygon = {"type": "Polygon", "coordinates": [[
            [-105.05, 39.70], [-105.00, 39.70], [-105.00, 39.74],
            [-105.05, 39.74], [-105.05, 39.70],
        ]]}

    def boundary(self, geometry=None, region="conus"):
        return self.app.post(f"/api/investigations/{self.inv}/boundaries", {
            "region": region, "source_label": "Invented test outline", "justification": "Synthetic fixture",
            "uncertainty_m": 100, "geojson": self.polygon if geometry is None else geometry,
        })

    def grid(self, boundary_id, resolution=1000, reserve=0.2):
        return self.app.post(f"/api/investigations/{self.inv}/grids", {
            "boundary_id": boundary_id, "resolution_m": resolution, "outside_reserve": reserve,
        })

    def test_partial_cells_have_nonzero_prior_and_total_mass_with_reserve(self):
        from pyproj import network
        self.assertFalse(network.is_network_enabled())
        boundary = self.boundary()
        grid = self.grid(boundary["id"])
        detail = self.app.get(f"/api/investigations/{self.inv}/grids/{grid['id']}")
        self.assertEqual(detail["crs"], "EPSG:5070")
        self.assertEqual(detail["model_label"], "Uncalibrated area-weighted initial prior")
        x0, y0, x1, y1 = detail["projected_bounds"]
        cells = self.app.get(f"/api/investigations/{self.inv}/grids/{grid['id']}/cells?xmin={x0}&ymin={y0}&xmax={x1}&ymax={y1}")
        self.assertGreater(len(cells), 10)
        self.assertTrue(all(cell["prior_probability"] > 0 for cell in cells))
        self.assertTrue(any(cell["effective_area_m2"] < cell["nominal_area_m2"] * 0.99 for cell in cells))
        self.assertTrue(math.isclose(sum(cell["effective_area_m2"] for cell in cells), detail["boundary_area_m2"], rel_tol=1e-10))
        self.assertTrue(math.isclose(sum(cell["prior_probability"] for cell in cells) + detail["outside_reserve"], 1, rel_tol=1e-10))
        same = self.app.get(f"/api/investigations/{self.inv}/grids/{grid['id']}/cells/{cells[0]['id']}")
        self.assertEqual(same["prior_probability"], cells[0]["prior_probability"])
        self.assertEqual(same["status"], "uninvestigated")

    def test_invalid_geometry_and_grid_parameters_fail_closed(self):
        bowtie = {"type": "Polygon", "coordinates": [[
            [-105.05, 39.70], [-105.00, 39.74], [-105.05, 39.74],
            [-105.00, 39.70], [-105.05, 39.70],
        ]]}
        outside = {"type": "Polygon", "coordinates": [[
            [-150, 62], [-149, 62], [-149, 63], [-150, 63], [-150, 62],
        ]]}
        for geometry in (bowtie, outside, {"type": "Point", "coordinates": [-105, 39]},
                         {"type": "Polygon", "crs": "EPSG:3857", "coordinates": self.polygon["coordinates"]}):
            with self.assertRaises(ApiError):
                self.boundary(geometry)
        self.assertEqual(self.app.get(f"/api/investigations/{self.inv}/boundaries"), [])
        boundary = self.boundary()
        for resolution, reserve in ((999, 0.1), (1000, 1), (1000, -0.1), (True, 0.1)):
            with self.assertRaises(ApiError):
                self.grid(boundary["id"], resolution, reserve)

    def test_boundaries_are_versioned_isolated_and_projection_specific(self):
        first = self.boundary()
        second = self.boundary({"type": "Feature", "geometry": self.polygon, "properties": {"test": True}})
        self.assertEqual([first["version"], second["version"]], [1, 2])
        alaska = {"type": "Polygon", "coordinates": [[
            [-151.0, 60.0], [-150.9, 60.0], [-150.9, 60.1], [-151.0, 60.1], [-151.0, 60.0],
        ]]}
        third = self.boundary(alaska, "alaska")
        self.assertEqual(third["crs"], "EPSG:3338")
        grid = self.grid(first["id"])
        other = self.app.post("/api/investigations", {"title": "Separate synthetic workspace"})["id"]
        with self.assertRaises(ApiError):
            self.app.get(f"/api/investigations/{other}/grids/{grid['id']}")
        with self.assertRaises(ApiError):
            self.app.post(f"/api/investigations/{other}/grids", {"boundary_id": first["id"], "resolution_m": 1000, "outside_reserve": 0.1})
        self.assertEqual(len(self.app.get(f"/api/investigations/{self.inv}/boundaries")), 3)
        actions = [item["action"] for item in self.app.get(f"/api/investigations/{self.inv}/audit")]
        self.assertEqual(actions.count("boundary_created"), 3)
        self.assertEqual(actions.count("grid_created"), 1)

    def test_large_virtual_grid_is_bounded_without_bulk_cell_rows(self):
        large = {"type": "Polygon", "coordinates": [[
            [-110, 36], [-105, 36], [-105, 41], [-110, 41], [-110, 36],
        ]]}
        boundary = self.boundary(large)
        grid = self.grid(boundary["id"])
        detail = self.app.get(f"/api/investigations/{self.inv}/grids/{grid['id']}")
        x0, y0, x1, y1 = detail["projected_bounds"]
        with self.assertRaises(ApiError) as error:
            self.app.get(f"/api/investigations/{self.inv}/grids/{grid['id']}/cells?xmin={x0}&ymin={y0}&xmax={x1}&ymax={y1}")
        self.assertEqual(error.exception.code, 413)
        sample = self.app.get(f"/api/investigations/{self.inv}/grids/{grid['id']}/cells?xmin={x0}&ymin={y0}&xmax={x0+10000}&ymax={y0+10000}")
        self.assertLessEqual(len(sample), 100)
        with sqlite3.connect(self.root / "bme.sqlite3") as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM geographic_grids").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM investigation_boundaries").fetchone()[0], 1)

    def test_changed_engine_version_blocks_silent_recalculation(self):
        boundary = self.boundary()
        grid = self.grid(boundary["id"])
        with sqlite3.connect(self.root / "bme.sqlite3") as db:
            db.execute("UPDATE investigation_boundaries SET engine_version='different' WHERE id=?", (boundary["id"],))
        with self.assertRaises(ApiError) as error:
            self.app.get(f"/api/investigations/{self.inv}/grids/{grid['id']}")
        self.assertEqual(error.exception.code, 409)


if __name__ == "__main__":
    unittest.main()
