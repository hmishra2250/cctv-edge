import unittest
from plan_site import Site, plan


class ScaleTests(unittest.TestCase):
    def test_every_count_and_above_128(self):
        for n in [*range(1, 260), 425, 1025, 10001]:
            with self.subTest(n=n):
                p = plan(Site(cameras=n))
                self.assertEqual(p["cameras"], n)
                self.assertAlmostEqual(p["edge_capacity_tb"], n * .189)
                self.assertEqual(p["recording_mbps"], n * 2)
                self.assertEqual(p["node_count"], (n + 15) // 16)
                self.assertLessEqual(p["max_node_cameras"], 16)
                self.assertGreaterEqual(p["node_count"] * p["max_node_cameras"], n)
                self.assertEqual(p["recorder_units"], (n + 127) // 128)
                self.assertGreaterEqual(p["spare_channels"], 0)

    def test_non_power_installations(self):
        for n, layout in [(1, "1 × 4"), (6, "1 × 8"), (12, "1 × 16"), (15, "1 × 16"),
                          (24, "1 × 32"), (96, "1 × 128"), (129, "1 × 128 + 1 × 4"),
                          (257, "2 × 128 + 1 × 4")]:
            self.assertEqual(plan(Site(cameras=n))["recorder_layout"], layout)
        self.assertEqual(plan(Site(cameras=19, recorder_channels=10))["recorder_layout"], "2 × 10")

    def test_stream_budget(self):
        p = plan(Site(cameras=128, recorder_channels=128, recorder_mbps=400, peak_mbps=4))
        self.assertEqual(p["recorder_units"], 2)
        self.assertEqual(p["usable_channels_per_recorder"], 100)
        self.assertEqual(p["spare_channels"], 72)
        self.assertEqual(p["peak_recording_mbps"], 512)
        self.assertAlmostEqual(p["edge_capacity_tb"], 24.192)
        self.assertEqual(plan(Site(cameras=10, bitrate_mbps=.1, peak_mbps=.3,
                                    recorder_mbps=3, recorder_channels=10))["recorder_units"], 1)

    def test_scale_cost_and_override(self):
        s = plan(Site(cameras=128))
        self.assertEqual(s["node_count"], 8)
        self.assertEqual(s["compute_inr"], 8 * 35000)
        q = plan(Site(cameras=22, cameras_per_node=8, compute_inr=65000))
        self.assertEqual(q["node_count"], 3)
        self.assertEqual(q["compute_inr"], 65000)
        self.assertEqual(q["node_layout"], "1 × 8 + 2 × 7")

    def test_bad_constraints(self):
        for changes in (dict(peak_mbps=1),dict(recorder_mbps=10),dict(recorder_channels=0),
                        dict(recorder_channels=8,recorder_mbps=1),dict(cameras_per_node=2.5),
                        dict(cameras_per_node=True),dict(peak_mbps=float("nan")),
                        dict(recorder_channels=16,recorder_mbps=float("inf"))):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                plan(Site(**changes))

    def test_matrix_uses_actual_cameras_not_recorder_size(self):
        from site_matrix import export
        import csv
        import io
        out = io.StringIO()
        export(out, [15, 128, 129], Site(event_days=30, peak_mbps=4))
        rows = list(csv.DictReader(io.StringIO(out.getvalue())))
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]["recorder_comparison"], "1 × 16")
        self.assertEqual(float(rows[0]["continuous_TB"]), 2.835)
        self.assertEqual(float(rows[1]["events_only_edge_TB"]), 5.184)
        self.assertEqual(float(rows[2]["design_peak_in_Mbps"]), 516)


class DetectorBudgetTests(unittest.TestCase):
    def test_detector_limits_only_analytics(self):
        base = plan(Site(cameras=17))
        screened = plan(Site(cameras=17, detector_p95_ms=35, detect_fps=5, regions_per_frame=2))
        self.assertEqual(screened['effective_cameras_per_node'], 2)
        self.assertEqual(screened['node_count'], 9)
        self.assertEqual(screened['busy_detector_ms_per_second'], 700)
        for key in ['edge_capacity_tb', 'recorder_layout', 'recording_mbps']:
            self.assertEqual(screened[key], base[key])

    def test_fractional_limit_and_manual_cap(self):
        for n in (1, 7, 128, 129, 500):
            a = plan(Site(cameras=n, detector_p95_ms=12.5, detect_fps=4, cameras_per_node=16))
            self.assertEqual(a['node_count'], (n+13)//14)
            b = plan(Site(cameras=n, detector_p95_ms=12.5, detect_fps=4, cameras_per_node=3))
            self.assertEqual(b['node_count'], (n+2)//3)

    def test_invalid_and_overloaded_inputs(self):
        for values in [dict(detector_p95_ms=500), dict(detector_p95_ms=0), dict(detect_fps=float('nan')),
                       dict(detector_reserve=1), dict(regions_per_frame=1.2), dict(regions_per_frame=False)]:
            with self.assertRaises(ValueError):
                plan(Site(**values))
