"""Portable harness checks without starting containers or hardware inference."""
import importlib.util
import json
import os
from pathlib import Path
import runpy
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('portable_helpers', HERE / 'helpers.py')
helpers = importlib.util.module_from_spec(spec)
spec.loader.exec_module(helpers)


class PortableTests(unittest.TestCase):
    def test_decoder_thread_limit_only_applies_to_detection_inputs(self):
        template = json.loads((HERE/'config.json').read_text())
        for count in (1, 2, 8, 128):
            data = helpers.configuration(template, count, 'software', 'GPU', '1')
            for cam in data['cameras'].values():
                for entry in cam['ffmpeg']['inputs']:
                    self.assertEqual('-threads 1' in entry['input_args'], 'detect' in entry['roles'])
        with self.assertRaises(ValueError):
            helpers.configuration(template, 8, 'vaapi', 'GPU', '1')
        with self.assertRaises(ValueError):
            helpers.configuration(template, 8, 'software', 'GPU', '-1')

    def test_software_host_needs_no_intel_device(self):
        env = {'FRIGATE_SMOKE_ENCODER': 'software', 'FRIGATE_SMOKE_DECODE': 'software',
               'FRIGATE_SMOKE_DETECTOR': 'CPU'}
        self.assertFalse(helpers.needs_intel(env))
        self.assertTrue(helpers.needs_intel(env, 'openvino'))
        self.assertTrue(helpers.needs_intel({}))
        for key, value in [('FRIGATE_SMOKE_ENCODER', 'vaapi'),
                           ('FRIGATE_SMOKE_DECODE', 'vaapi'), ('FRIGATE_SMOKE_DETECTOR', 'GPU')]:
            self.assertTrue(helpers.needs_intel({**env, key: value}))
        with self.assertRaises(ValueError):
            helpers.needs_intel({**env, 'FRIGATE_SMOKE_ENCODER': 'auto'})

    def test_any_camera_count_has_unique_paths_and_valid_roles(self):
        template = json.loads((HERE / 'config.json').read_text())
        for count in (1, 3, 4, 5, 8, 16, 32, 64, 128):
            self.assertEqual(helpers.options({'FRIGATE_SMOKE_CAMERAS': str(count)})[0], count)
            specs = helpers.camera_specs(count)
            self.assertEqual(len(specs), count)
            config = helpers.configuration(template, count, 'software', 'CPU')
            self.assertEqual(set(config['cameras']), {row['id'] for row in specs})
            paths = [item['path'] for row in config['cameras'].values()
                     for item in row['ffmpeg']['inputs']]
            self.assertEqual(len(set(paths)), count * 2)
            self.assertTrue(all(row['ffmpeg']['hwaccel_args'] == []
                                for row in config['cameras'].values()))
        self.assertEqual(helpers.timeout_seconds(1, 3), 240)

    def test_cpu_fixture_preserves_source_and_bounds_threads(self):
        for codec in ('h264', 'hevc'):
            original = helpers.motion_command('/tmp/fixture.mp4', codec, 127)
            converted = helpers.fixture_command(original, codec, 'software')
            self.assertEqual(original, helpers.fixture_command(original, codec, 'vaapi'))
            self.assertNotIn('/dev/dri/renderD128', converted)
            self.assertNotIn('-vaapi_device', converted)
            self.assertNotIn('hwupload', ' '.join(converted))
            self.assertIn('format=yuv420p', ' '.join(converted))
            self.assertEqual(converted[converted.index('-c:v') + 1],
                             'libx264' if codec == 'h264' else 'libx265')
            self.assertEqual(converted[converted.index('-threads') + 1], '1')
            self.assertEqual(converted[converted.index('-t') + 1], '20')
            if codec == 'hevc':
                self.assertIn('pools=none:frame-threads=1', converted)
        main = ['ffmpeg', '-init_hw_device', 'vaapi=va:/dev/dri/renderD128',
                '-filter_hw_device', 'va', '-vf', 'format=nv12,hwupload',
                '-c:v', 'h264_vaapi', '-qp', '26', '/tmp/main.mp4']
        converted = helpers.fixture_command(main, 'h264', 'software')
        self.assertNotIn('-init_hw_device', converted)
        self.assertNotIn('-filter_hw_device', converted)
        self.assertNotIn('-qp', converted)
        self.assertEqual(converted[converted.index('-crf') + 1], '26')

    def test_space_check_refuses_underfunded_run(self):
        expected = helpers.required_space_bytes(5, 45, 'software')
        self.assertGreater(expected, helpers.required_space_bytes(5, 45))
        self.assertGreater(helpers.required_space_bytes(128, 45), expected)
        with patch.object(helpers.shutil, 'disk_usage') as disk:
            disk.return_value.free = expected - 1
            with self.assertRaisesRegex(ValueError, 'Scratch needs'):
                helpers.check_space('/tmp', 5, 45, 'software')
            disk.return_value.free = expected
            self.assertEqual(helpers.check_space('/tmp', 5, 45, 'software'), expected)

    def run_guard(self, disk_free):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            sensor = root / 'sensor'
            sensor.write_text('61000')
            env = {'FRIGATE_SMOKE_ROOT': directory, 'FRIGATE_SMOKE_SENSOR': str(sensor),
                   'FRIGATE_SMOKE_AC': 'desktop-mains'}
            with patch.dict(os.environ, env), patch.object(sys, 'argv',
                    ['guard.py', '--phase', 'fixture', '--', 'driver']), \
                    patch('time.monotonic', side_effect=range(0, 2000, 40)), \
                    patch('time.sleep'), patch('signal.signal'), patch('os.killpg') as stop, \
                    patch('subprocess.Popen') as start, patch('shutil.disk_usage') as disk, \
                    patch('builtins.print'), self.assertRaises(SystemExit) as finished:
                child = start.return_value
                child.pid = 1122
                child.returncode = 0
                child.poll.side_effect = [None, 0]
                disk.return_value.free = disk_free
                runpy.run_path(str(HERE / 'guard.py'))
            result = json.loads((root / 'fixture-phase-result.json').read_text())
            rows = [json.loads(row) for row in (root / 'phase-monitor.jsonl').read_text().splitlines()]
            return result, rows, finished.exception.code, stop.called

    def test_desktop_mains_acknowledgement_remains_visible(self):
        result, rows, exit_code, stopped = self.run_guard(4 * 1024**3)
        self.assertEqual(exit_code, 0)
        self.assertFalse(stopped)
        self.assertFalse(result['power_verified'])
        self.assertFalse(rows[0]['power_verified'])
        self.assertTrue(rows[0]['ac'])

    def test_guard_stops_its_child_when_scratch_fills(self):
        result, _, exit_code, stopped = self.run_guard(255 * 1024**2)
        self.assertEqual(exit_code, 75)
        self.assertTrue(stopped)
        self.assertEqual(result['reason'], 'scratch_space_limit')


if __name__ == '__main__':
    unittest.main()
