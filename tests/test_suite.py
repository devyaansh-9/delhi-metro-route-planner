"""
Unit & Integration Test Suite for Delhi Metro Route Planner & Statistical Analytics.

Run with:
    python -m unittest discover -s tests -v
"""

import os
import unittest
import pandas as pd

from backend.gtfs_loader import load_gtfs, parse_gtfs_time_seconds
from backend.datalog_engine import DatalogRouteEngine
from backend.analytics import (
    manual_variance,
    manual_covariance,
    manual_correlation,
    run_preprocessing_pipeline,
)
from backend.main import health, get_network, plan_route, analytics_demo, get_knowledge_base
from backend.models import RoutePlanRequest

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GTFS_DIR = os.path.join(BASE_DIR, "data", "gtfs")
SAMPLE_CSV = os.path.join(BASE_DIR, "data", "sample_dataset.csv")


class TestGTFSAndDatalogRouting(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.network = load_gtfs(GTFS_DIR)
        cls.engine = DatalogRouteEngine(cls.network)

    def test_gtfs_time_over_24h(self):
        self.assertEqual(parse_gtfs_time_seconds("25:30:00"), 25 * 3600 + 30 * 60)
        self.assertGreater(self.network.late_night_trips, 0)

    def test_gtfs_mappings_use_integers(self):
        self.assertEqual(len(self.network.routes), 7)
        for rid, stops in self.network.route_to_stops.items():
            self.assertIsInstance(rid, int)
            self.assertTrue(all(isinstance(s, int) for s in stops))

    def test_direct_route_sorted_and_capped(self):
        # Hauz Khas (112) -> Kashmere Gate (105) on Yellow Line (1001)
        direct = self.engine.query_direct(112, 105, limit=5)
        self.assertTrue(len(direct) >= 1)
        self.assertLessEqual(len(direct), 5)
        self.assertEqual(direct[0][0], 1001)
        fares = [f for _, f in direct]
        self.assertEqual(fares, sorted(fares))

    def test_transfer1_distinct_routes(self):
        # Rithala (301, Red) -> Rajiv Chowk (108, Yellow/Blue) via Kashmere Gate (105)
        t1 = self.engine.query_transfer1(301, 108, limit=5)
        self.assertTrue(len(t1) >= 1)
        self.assertLessEqual(len(t1), 5)
        for r1, z, r2, fare in t1:
            self.assertNotEqual(r1, r2)
            self.assertGreater(fare, 0)
        fares = [item[3] for item in t1]
        self.assertEqual(fares, sorted(fares))

    def test_transfer2_distinct_routes(self):
        # Rithala (301, Red) -> IGI Airport T3 (703, Airport Express)
        t2 = self.engine.query_transfer2(301, 703, limit=5)
        self.assertTrue(len(t2) >= 1)
        self.assertLessEqual(len(t2), 5)
        for r1, z1, r2, z2, r3, fare in t2:
            self.assertEqual(len({r1, r2, r3}), 3)
            self.assertNotEqual(z1, z2)
        fares = [item[5] for item in t2]
        self.assertEqual(fares, sorted(fares))

    def test_avoid_stop_excludes_segment(self):
        # Dwarka Sec 21 (201) -> Botanical Garden (210) on Blue Line passes Rajiv Chowk (108)
        direct_normal = self.engine.query_direct(201, 210)
        self.assertEqual(len(direct_normal), 1)
        direct_avoid = self.engine.query_avoid_stop(201, 210, avoid_stop=108)
        self.assertEqual(direct_avoid, [])
        # 1-transfer Blue -> Magenta via Janakpuri West bypasses Rajiv Chowk completely!
        t1_avoid = self.engine.query_transfer1(201, 210, avoid_stop=108)
        self.assertTrue(len(t1_avoid) >= 1)


class TestFromScratchAnalytics(unittest.TestCase):
    def test_manual_variance_covariance_correlation(self):
        x = [2.0, 4.0, 6.0, 8.0, 10.0]
        y = [4.0, 8.0, 12.0, 16.0, 20.0]
        self.assertAlmostEqual(manual_variance(x), 10.0, places=6)
        self.assertAlmostEqual(manual_covariance(x, y), 20.0, places=6)
        self.assertAlmostEqual(manual_correlation(x, y), 1.0, places=6)
        self.assertAlmostEqual(manual_correlation(x, [-v for v in y]), -1.0, places=6)

    def test_full_preprocessing_pipeline(self):
        df = pd.read_csv(SAMPLE_CSV)
        result = run_preprocessing_pipeline(df, outlier_col="yield", corr_threshold=0.90)
        self.assertEqual(result["row_count"], 120)
        self.assertGreater(result["outliers"]["before"]["outlier_count"], 0)
        self.assertEqual(result["outliers"]["after"]["outlier_count"], 0)
        self.assertGreaterEqual(len(result["dropped_features"]), 2)


class TestAPIEndpoints(unittest.TestCase):
    def test_health_and_network(self):
        h = health()
        self.assertEqual(h["status"], "ok")
        self.assertEqual(h["routes"], 7)
        net = get_network()
        self.assertEqual(net["stats"]["total_lines"], 7)

    def test_plan_route_and_analytics_endpoints(self):
        plan = plan_route(RoutePlanRequest(origin_id=112, dest_id=105, avoid_stop_id=None, limit=5))
        self.assertTrue(len(plan["direct"]) >= 1)
        an = analytics_demo(outlier_col="yield", corr_threshold=0.90)
        self.assertIn("correlation_matrix", an)
        kb = get_knowledge_base()
        self.assertGreater(kb["facts"]["RouteHasStop"], 50)


if __name__ == "__main__":
    unittest.main()
