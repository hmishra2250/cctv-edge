"""Regression coverage for retention accounting, NVR reuse and budgets."""
import contextlib
import io
import json
import unittest
from dataclasses import replace

from plan_site import Site, main, plan


class SitePlanTests(unittest.TestCase):
    def test_continuous_reference_counts_and_headroom(self):
        for cameras in (2, 4, 8, 16):
            with self.subTest(cameras=cameras):
                result = plan(Site(cameras=cameras))
                self.assertAlmostEqual(result["edge_video_raw_tb"], cameras * 2 * 7 * .0108)
                self.assertAlmostEqual(result["edge_capacity_tb"], cameras * 2 * 7 * .0108 / .8)

    def test_event_retention_counts_overlap_once(self):
        result = plan(Site(cameras=1, bitrate_mbps=1, retention_days=7,
                           event_days=30, event_duty_factor=.1, free_fraction=0))
        self.assertAlmostEqual(result["edge_capacity_tb"], .0108 * (7 + 23 * .1))
        shorter = plan(Site(event_days=3))
        self.assertEqual(shorter["edge_capacity_tb"], plan(Site())["edge_capacity_tb"])

    def test_motion_and_events_duties(self):
        result = plan(Site(mode="motion", duty_factor=.25, event_days=30, event_duty_factor=.1))
        self.assertAlmostEqual(result["edge_video_raw_tb"], 4 * 2 * .0108 * (7 * .25 + 23 * .1))
        result = plan(Site(mode="events", event_duty_factor=.1, event_days=30))
        self.assertAlmostEqual(result["edge_video_raw_tb"], 4 * 2 * .0108 * 30 * .1)

    def test_event_only_horizon_has_no_motion_overlap_constraint(self):
        result = plan(Site(mode="motion", retention_days=0, duty_factor=0,
                           event_days=30, event_duty_factor=.1))
        self.assertAlmostEqual(result["edge_video_raw_tb"], 4 * 2 * .0108 * 30 * .1)

    def test_nvr_reuse_keeps_continuous_and_event_storage_separate(self):
        result = plan(Site(reuse_nvr=True, event_days=30, event_duty_factor=.1,
                           available_tb=.1, nvr_available_tb=1, compute_inr=10000,
                           storage_inr_per_tb=5000, fixed_overhead_inr=2000))
        self.assertAlmostEqual(result["nvr_capacity_tb"], .756)
        self.assertAlmostEqual(result["edge_capacity_tb"], .324)
        self.assertAlmostEqual(result["additional_nvr_capacity_tb"], 0)
        self.assertAlmostEqual(result["storage_inr"], .224 * 5000)
        self.assertAlmostEqual(result["estimated_total_inr"], 13120)
        self.assertTrue(any("Edge storage capacity" in message for message in result["warnings"]))

    def test_nvr_unknown_capacity_is_budgeted(self):
        result = plan(Site(reuse_nvr=True))
        self.assertEqual(result["edge_capacity_tb"], 0)
        self.assertEqual(result["additional_nvr_capacity_tb"], result["nvr_capacity_tb"])
        self.assertTrue(any("unknown" in message for message in result["warnings"]))

    def test_invalid_inputs_cannot_create_misleading_capacity(self):
        for changes in (
            {"cameras": 0}, {"cameras": 1.5}, {"cameras": True},
            {"bitrate_mbps": 0}, {"retention_days": -1}, {"bitrate_mbps": float("nan")},
            {"event_days": float("inf")}, {"free_fraction": 1}, {"duty_factor": 1.1},
            {"compute_inr": -1}, {"available_tb": -1}, {"mode": "invalid"},
            {"mode": "motion", "duty_factor": .1, "event_days": 30, "event_duty_factor": .2},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                plan(replace(Site(), **changes))

    def test_cli_outputs_json_and_includes_limitations(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(main(["--cameras", "16", "--json"]), 0)
        result = json.loads(output.getvalue())
        self.assertEqual(result["cameras"], 16)
        self.assertTrue(any("Fixed overhead is excluded" in warning for warning in result["warnings"]))
        self.assertTrue(any("simultaneous motion" in warning for warning in result["warnings"]))


if __name__ == "__main__":
    unittest.main()
