import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import check_frigate_capture as check

ROOT = Path(__file__).resolve().parent
FIXTURES = ROOT / 'fixtures/frigate-capture'


class FrigateCaptureTests(unittest.TestCase):
    def setUp(self):
        self.samples = check.load_capture(FIXTURES / 'pass.jsonl')
        self.expected = {'front': 3, 'gate': 3}

    def test_complete_capture_with_detector_activity(self):
        report = check.evaluate(self.samples, self.expected, require_detector=True)
        self.assertEqual(report['status'], 'pass')
        self.assertEqual(report['duration_seconds'], 330)
        self.assertEqual(report['cameras']['front']['detector_activity'], 'observed')

    def test_missing_feed_and_sampled_skips_fail(self):
        report = check.evaluate(check.load_capture(FIXTURES / 'fail.jsonl'), self.expected)
        self.assertEqual(report['status'], 'fail')
        self.assertEqual({x['issue'] for x in report['failures']},
                         {'missing_feed', 'process_fps_below_target', 'skipped_fps_above_limit'})
        self.assertTrue(all(x['samples'] == [7] for x in report['failures']))

    def test_short_capture_cannot_pass(self):
        report = check.evaluate(check.load_capture(FIXTURES / 'incomplete.jsonl'), self.expected)
        self.assertEqual(report['status'], 'insufficient_evidence')
        self.assertIn('too_few_samples', report['evidence_gaps'])

    def test_duplicate_or_reversed_timestamps_cannot_pass(self):
        for timestamp in (self.samples[0][0], self.samples[0][0] - 1):
            rows = self.samples.copy()
            rows[1] = (timestamp, rows[1][1])
            report = check.evaluate(rows, self.expected)
            self.assertEqual(report['status'], 'insufficient_evidence')
            self.assertIn('timestamps_not_strictly_increasing', report['evidence_gaps'])

    def test_large_sample_gap_cannot_pass(self):
        rows = self.samples.copy()
        rows[-1] = (rows[-1][0] + 120, rows[-1][1])
        self.assertIn('sample_gap_too_large', check.evaluate(rows, self.expected)['evidence_gaps'])

    def test_quiet_scene_requires_separate_detector_test(self):
        for _, stats in self.samples:
            for camera in stats['cameras'].values():
                camera['detection_fps'] = 0
        report = check.evaluate(self.samples, self.expected)
        self.assertEqual(report['status'], 'pass')
        self.assertEqual(report['cameras']['front']['detector_activity'], 'unobserved')
        self.assertEqual(check.evaluate(self.samples, self.expected, require_detector=True)['status'],
                         'insufficient_evidence')

    def test_detector_timing_must_coincide_with_request(self):
        for _, stats in self.samples:
            stats['detectors'] = {'ov': {'inference_speed': 0}}
        self.assertEqual(check.evaluate(self.samples, self.expected, require_detector=True)['status'],
                         'insufficient_evidence')
        self.samples[3][1]['detectors']['ov']['inference_speed'] = 9
        self.assertEqual(check.evaluate(self.samples, self.expected, require_detector=True)['status'], 'pass')

    def test_invalid_metric_never_counts_as_zero(self):
        for value in (None, True, '3', float('nan'), float('inf'), -1):
            with self.subTest(value=value):
                rows = copy.deepcopy(self.samples)
                rows[5][1]['cameras']['front']['skipped_fps'] = value
                report = check.evaluate(rows, self.expected)
                self.assertEqual(report['status'], 'insufficient_evidence')
                self.assertIn({'camera': 'front', 'issue': 'missing_or_invalid_metrics', 'samples': [6]},
                              report['evidence_gaps'])

    def test_valid_breach_preserved_alongside_missing_metric(self):
        self.samples[0][1]['cameras']['front']['camera_fps'] = 0
        del self.samples[0][1]['cameras']['front']['process_fps']
        self.assertEqual(check.evaluate(self.samples, self.expected)['status'], 'fail')

    def test_thresholds_and_different_targets(self):
        self.assertEqual(check.evaluate(self.samples, {'front': 5})['status'], 'fail')
        self.assertEqual(check.evaluate(self.samples, {'front': 3.3})['status'], 'pass')
        self.assertEqual(check.evaluate(self.samples, {'front': 3.3}, min_ratio=1)['status'], 'fail')
        self.samples[0][1]['cameras']['front']['skipped_fps'] = 0.1
        self.assertEqual(check.evaluate(self.samples, self.expected, max_skipped_fps=0.1)['status'], 'pass')

    def test_invalid_policy(self):
        for kwargs in ({'min_samples': 1}, {'min_seconds': 0}, {'max_gap': float('nan')},
                       {'min_ratio': 1.1}, {'max_skipped_fps': -1}):
            with self.assertRaises(ValueError):
                check.evaluate(self.samples, self.expected, **kwargs)
        with self.assertRaises(ValueError):
            check.evaluate(self.samples, {})

    def test_malformed_envelope_and_unzoned_timestamp(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'capture.jsonl'
            for body in ('not json', '[]', '{}', '{"captured_at":"2026-12-19T00:00:00","stats":{"cameras":{}}}'):
                path.write_text(body)
                with self.assertRaises(ValueError):
                    check.load_capture(path)

    def run_cli(self, *args):
        return subprocess.run([sys.executable, str(ROOT / 'check_frigate_capture.py'), *map(str, args)],
                              capture_output=True, text=True, timeout=5)

    def test_cli_exit_codes(self):
        for name, code, status in [('pass', 0, 'pass'), ('fail', 1, 'fail'),
                                   ('incomplete', 2, 'insufficient_evidence')]:
            result = self.run_cli(FIXTURES / f'{name}.jsonl', '--camera', 'front=3', '--camera', 'gate=3')
            self.assertEqual(result.returncode, code, result.stderr)
            self.assertEqual(json.loads(result.stdout)['status'], status)

    def test_cli_duplicate_camera_and_private_payload(self):
        result = self.run_cli(FIXTURES / 'pass.jsonl', '--camera', 'front=3', '--camera', 'front=5')
        self.assertEqual(result.returncode, 2)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'capture.jsonl'
            path.write_text('sensitive-source-placeholder')
            result = self.run_cli(path, '--camera', 'front=3')
        self.assertEqual(result.returncode, 2)
        self.assertNotIn('sensitive-source-placeholder', result.stdout + result.stderr)

    def test_empty_capture(self):
        report = check.evaluate([], self.expected)
        self.assertEqual(report['status'], 'insufficient_evidence')
        self.assertIsNone(report['cameras']['front']['min_process_fps'])


class StatsCollectorTests(unittest.TestCase):
    def test_filtered_capture_feeds_offline_checker(self):
        import capture_frigate_stats as collector
        stats = check.load_capture(FIXTURES / 'pass.jsonl')[0][1]
        stats["cameras"]["front"]["unexpected"] = "SECRET"
        stats["detectors"]["unlisted-SECRET"] = {"inference_speed": "SECRET"}
        sample = collector.snapshot(stats, ["front", "missing"])
        self.assertNotIn("SECRET", json.dumps(sample))
        self.assertEqual(set(sample["stats"]["cameras"]), {"front"})
        self.assertEqual(check.evaluate([(i * 30, sample["stats"]) for i in range(12)],
                                        {"front": 3})["status"], "pass")

    def test_interruption_invalidates_capture_without_echoing_server_error(self):
        import capture_frigate_stats as collector
        from unittest.mock import patch
        from io import StringIO
        with patch.object(sys, 'argv', ['capture', 'front']), patch.object(sys, 'stdout', StringIO()) as out, \
                patch.object(sys, 'stderr', StringIO()) as err, \
                patch.object(collector, 'read_local', side_effect=ValueError("SECRET")):
            self.assertEqual(collector.main(), 2)
            self.assertIn("capture_interrupted", out.getvalue())
            self.assertNotIn("SECRET", out.getvalue() + err.getvalue())


if __name__ == '__main__':
    unittest.main()
