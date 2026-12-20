"""Offline checks for the synthetic harness; never invoke Docker or FFmpeg."""
import copy
import datetime as dt
import importlib.util
import json
import os
import runpy
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
HARNESS = ROOT / 'scripts/frigate-smoke'


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


helpers = load_module('smoke_helpers', HARNESS / 'helpers.py')
reviewer = load_module('capture_reviewer', ROOT / 'scripts/check_frigate_capture.py')


class GuardTests(unittest.TestCase):
    def test_thermal_stop_persists_even_when_docker_times_out(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            sensor = root / 'temp'
            sensor.write_text('61000')
            ac = root / 'ac'
            ac.write_text('1')
            env = dict(FRIGATE_SMOKE_ROOT=folder, FRIGATE_SMOKE_SENSOR=str(sensor),
                       FRIGATE_SMOKE_AC=str(ac))
            argv = ['guard.py', '--phase', 'fixture', '--container', 'test-container', '--', 'driver']
            with patch.dict(os.environ, env), patch.object(sys, 'argv', argv), \
                    patch('time.monotonic', side_effect=range(0, 2000, 40)), patch('time.sleep'), \
                    patch('signal.signal'), patch('os.killpg') as stop, patch('subprocess.Popen') as start, \
                    patch('subprocess.run', side_effect=subprocess.TimeoutExpired('docker', 15)) as docker, \
                    patch('builtins.print'), self.assertRaises(SystemExit) as terminated:
                child = start.return_value
                child.pid = 1122
                child.returncode = -15
                child.poll.side_effect = lambda: sensor.write_text('91000') and None
                runpy.run_path(str(HARNESS / 'guard.py'))
            self.assertEqual(terminated.exception.code, 75)
            stop.assert_called_once_with(1122, 15)
            child.wait.assert_called_once()
            self.assertEqual(docker.call_count, 2)
            result = json.loads((root / 'fixture-phase-result.json').read_text())
            self.assertEqual(result['reason'], 'thermal_limit')
            self.assertEqual(result['cleanup_errors'], ['kill TimeoutExpired', 'rm TimeoutExpired'])


class ConfigurationTests(unittest.TestCase):
    def setUp(self):
        self.template = json.loads((HARNESS / 'config.json').read_text())

    def test_defaults_preserve_two_camera_configuration(self):
        self.assertEqual(helpers.options({}), (2, 0.5, 3))
        config = helpers.configuration(self.template, 2)
        self.assertEqual(config, self.template)
        config['detect']['fps'] = 99
        self.assertEqual(self.template['detect']['fps'], 3)
        self.assertEqual(helpers.timeout_seconds(2, 3), 240)
        self.assertEqual(helpers.timeout_seconds(2, 10), 240)

    def test_detector_choice_is_independent_of_decoder(self):
        for mode in ('vaapi', 'software'):
            before = helpers.configuration(self.template, 5, mode)
            after = helpers.configuration(self.template, 5, mode, 'CPU')
            self.assertEqual(after['detectors']['ov']['device'], 'CPU')
            before['detectors']['ov']['device'] = 'CPU'
            self.assertEqual(before, after)
        with self.assertRaises(ValueError):
            helpers.configuration(self.template, 5, 'software', 'AUTO')

    def test_software_clears_both_decoder_defaults(self):
        for count in (2, 5):
            config = helpers.configuration(self.template, count, 'software')
            self.assertEqual(config['ffmpeg']['hwaccel_args'], [])
            for camera in config['cameras'].values():
                self.assertEqual(camera['ffmpeg']['hwaccel_args'], [])
            self.assertEqual(config['detectors'], self.template['detectors'])
        with self.assertRaises(ValueError):
            helpers.configuration(self.template, 5, 'auto')

    def test_five_camera_inputs_are_separate_and_globals_unchanged(self):
        config = helpers.configuration(self.template, 5)
        self.assertEqual({k: v for k, v in config.items() if k != 'cameras'},
                         {k: v for k, v in self.template.items() if k != 'cameras'})
        specs = helpers.camera_specs(5)
        self.assertEqual(list(config['cameras']), [spec['id'] for spec in specs])
        self.assertEqual([spec['codec'] for spec in specs], ['h264', 'hevc', 'h264', 'hevc', 'h264'])
        paths = []
        for spec in specs:
            ffmpeg = config['cameras'][spec['id']]['ffmpeg']
            self.assertEqual(ffmpeg['hwaccel_args'], 'preset-vaapi')
            self.assertEqual([item['roles'] for item in ffmpeg['inputs']], [['detect'], ['record']])
            self.assertEqual([item['path'] for item in ffmpeg['inputs']],
                             ['/synthetic/' + spec['detect'], '/synthetic/' + spec['record']])
            paths.extend(item['path'] for item in ffmpeg['inputs'])
        self.assertEqual(len(set(paths)), 10)

    def test_independent_detection_commands_have_distinct_motion_and_codec(self):
        commands = [helpers.motion_command('/tmp/' + spec['detect'], spec['codec'], i)
                    for i, spec in enumerate(helpers.camera_specs(5))]
        self.assertEqual(len({cmd[cmd.index('-filter_complex') + 1] for cmd in commands}), 5)
        for cmd, spec in zip(commands, helpers.camera_specs(5)):
            self.assertEqual(cmd[cmd.index('-c:v') + 1], spec['codec'] + '_vaapi')
            self.assertEqual(cmd[cmd.index('-threads') + 1], '1')
            self.assertEqual(cmd[cmd.index('-t') + 1], '20')
            self.assertIn('/dev/dri/renderD128', cmd)
        with self.assertRaises(ValueError):
            helpers.motion_command('/tmp/no', 'h264', 128)
        with self.assertRaises(ValueError):
            helpers.motion_command('/tmp/no', 'av1', 0)

    def test_options_and_timeouts_are_bounded(self):
        self.assertEqual(helpers.options({'FRIGATE_SMOKE_CAMERAS': '5',
                                         'FRIGATE_SMOKE_CORES': '2',
                                         'FRIGATE_SMOKE_SAMPLES': '45'}), (5, 2, 45))
        self.assertEqual(helpers.timeout_seconds(5, 45), 700)
        for key, values in {'FRIGATE_SMOKE_CAMERAS': ['0', '-1', '129', '2.5'],
                            'FRIGATE_SMOKE_CORES': ['0', '3', 'nan'],
                            'FRIGATE_SMOKE_SAMPLES': ['2', '46', '3.5']}.items():
            for value in values:
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    helpers.options({key: value})
        for count in (0, -1, 129):
            with self.assertRaises(ValueError):
                helpers.configuration(self.template, count)
        for count, samples in ((129, 45), (5, 46)):
            with self.assertRaises(ValueError):
                helpers.timeout_seconds(count, samples)

    def test_prepare_cli_generates_five_without_mutating_template(self):
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / 'smoke/config'
            destination.mkdir(parents=True)
            env = {**os.environ, 'FRIGATE_SMOKE_CAMERAS': '5',
                   'FRIGATE_SMOKE_CORES': '2', 'FRIGATE_SMOKE_SAMPLES': '45'}
            subprocess.run([sys.executable, str(HARNESS / 'helpers.py'), 'prepare', directory],
                           env=env, check=True, capture_output=True)
            self.assertEqual(json.loads((destination / 'config.yml').read_text()),
                             helpers.configuration(self.template, 5))
            timeout = subprocess.run([sys.executable, str(HARNESS / 'helpers.py'), 'timeout'],
                                     env=env, check=True, capture_output=True, text=True)
            self.assertEqual(timeout.stdout.strip(), '700')
        self.assertEqual(json.loads((HARNESS / 'config.json').read_text()), self.template)


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.names = [spec['id'] for spec in helpers.camera_specs(5)]
        self.camera = dict(camera_fps=3, process_fps=3, skipped_fps=0, detection_fps=0.8)
        self.stats = {'cameras': {name: dict(self.camera) for name in self.names},
                      'detectors': {'private-detector-name': {'inference_speed': 10}},
                      'service': {'secret': 'not retained'}}

    def legacy_sample(self):
        return {'camera': dict(self.camera),
                'other_cameras': {name: dict(self.camera) for name in self.names[1:]},
                'detectors': {'ov': {'inference_speed': 10}}}

    def test_archive_requires_correct_camera_and_recording_profile(self):
        camera = 'synthetic_hevc'
        event = {'camera': camera}
        info = {'status': 200, 'bytes': 100}
        sub = {'streams': [{'codec_name': 'hevc', 'nb_read_frames': '8', 'width': 640, 'height': 360}]}
        main = {'streams': [{'codec_name': 'h264', 'nb_read_frames': '8', 'width': 1920, 'height': 1080}]}
        self.assertTrue(helpers.archive_check(camera, 2, event, info, sub)['ok'])
        self.assertFalse(helpers.archive_check(camera, 5, event, info, sub)['ok'])
        self.assertTrue(helpers.archive_check(camera, 5, event, info, main)['ok'])
        self.assertFalse(helpers.archive_check('synthetic', 5, event, info, main)['ok'])
        self.assertFalse(helpers.archive_check(camera, 5, event, {}, main)['ok'])
        self.assertFalse(helpers.archive_check(camera, 5, event, info, {})['ok'])
        main['streams'][0]['nb_read_frames'] = 'N/A'
        self.assertFalse(helpers.archive_check(camera, 5, event, info, main)['ok'])

    def test_decoder_recovery_does_not_erase_crashes(self):
        log = ('Ffmpeg process crashed unexpectedly for synthetic_hevc.\n' * 2
               + 'Ffmpeg process crashed unexpectedly for synthetic_4.\n'
               + 'recovered\n' * 160)
        errors = helpers.decoder_errors(log, self.names)
        self.assertEqual(errors['crashes_by_camera']['synthetic_hevc'], 2)
        self.assertEqual(errors['crashes_by_camera']['synthetic_4'], 1)
        self.assertEqual(errors['crashes'], 3)
        self.assertFalse(helpers.decoder_ok(errors))
        for message in ('Unable to read frames from ffmpeg process.', 'Failed to sync surface',
                        'FFmpeg process crashed unexpectedly for unknown.'):
            self.assertFalse(helpers.decoder_ok(helpers.decoder_errors(message, self.names)))
        self.assertTrue(helpers.decoder_ok(helpers.decoder_errors('healthy', self.names)))

    def test_snapshot_retains_only_allowlisted_valid_metrics(self):
        self.stats['cameras']['unrelated-camera'] = dict(self.camera)
        self.stats['cameras']['synthetic']['rtsp_url'] = 'private'
        self.stats['cameras']['synthetic']['camera_fps'] = float('nan')
        self.stats['cameras']['synthetic']['skipped_fps'] = True
        self.stats['detectors']['private-detector-name']['pid'] = 123
        snapshot = helpers.snapshot(self.stats, self.names, '2026-12-20T00:00:00+00:00')
        self.assertEqual(set(snapshot), {'captured_at', 'stats'})
        self.assertEqual(set(snapshot['stats']), {'cameras', 'detectors'})
        self.assertEqual(set(snapshot['stats']['cameras']), set(self.names))
        self.assertEqual(snapshot['stats']['cameras']['synthetic'],
                         {'process_fps': 3, 'detection_fps': 0.8})
        self.assertEqual(snapshot['stats']['detectors'], {'0': {'inference_speed': 10}})
        self.assertNotIn('private', json.dumps(snapshot, allow_nan=False))
        with self.assertRaises(ValueError):
            helpers.snapshot({}, self.names)

    def test_forty_five_jsonl_rows_pass_existing_reviewer(self):
        start = dt.datetime(2026, 12, 20, tzinfo=dt.timezone.utc)
        with tempfile.TemporaryDirectory() as directory:
            capture = Path(directory) / 'capture.jsonl'
            with capture.open('w') as stream:
                for index in range(45):
                    stamp = (start + dt.timedelta(seconds=8 * index)).isoformat()
                    stream.write(json.dumps(helpers.snapshot(self.stats, self.names, stamp),
                                            allow_nan=False, separators=(',', ':')) + '\n')
            rows = reviewer.load_capture(capture)
            report = reviewer.evaluate(rows, dict.fromkeys(self.names, 3), require_detector=True)
        self.assertEqual(report['status'], 'pass')
        self.assertEqual(report['samples'], 45)
        self.assertEqual(report['duration_seconds'], 352)

    def test_missing_invalid_or_inactive_camera_cannot_pass_steady_checks(self):
        samples = [self.legacy_sample() for _ in range(3)]
        self.assertTrue(all(helpers.steady_checks(samples, self.names).values()))
        for field, value in [('process_fps', 2.7), ('skipped_fps', 0.1),
                             ('camera_fps', None), ('camera_fps', 0), ('detection_fps', float('nan'))]:
            broken = copy.deepcopy(samples)
            for row in broken:
                row['other_cameras']['synthetic_5'][field] = value
            with self.subTest(field=field):
                self.assertFalse(helpers.steady_checks(broken, self.names)['synthetic_5_steady'])
        broken = copy.deepcopy(samples)
        del broken[1]['other_cameras']['synthetic_5']
        self.assertFalse(helpers.steady_checks(broken, self.names)['synthetic_5_steady'])
        for row in samples:
            row['other_cameras']['synthetic_5']['detection_fps'] = 0
        self.assertFalse(helpers.steady_checks(samples, self.names)['synthetic_5_steady'])
        self.assertFalse(any(helpers.steady_checks(samples[:2], self.names).values()))

    def test_filtered_missing_metrics_remain_insufficient_evidence(self):
        self.stats['cameras']['synthetic_5']['process_fps'] = float('nan')
        rows = [(index * 8, helpers.snapshot(self.stats, self.names)['stats'])
                for index in range(45)]
        report = reviewer.evaluate(rows, dict.fromkeys(self.names, 3), require_detector=True)
        self.assertEqual(report['status'], 'insufficient_evidence')
        self.assertIn({'camera': 'synthetic_5', 'issue': 'missing_or_invalid_metrics',
                       'samples': list(range(1, 46))}, report['evidence_gaps'])

    def test_startup_skips_are_retained_for_stricter_capture_review(self):
        rows = [(index * 8, helpers.snapshot(self.stats, self.names)['stats'])
                for index in range(45)]
        rows[0][1]['cameras']['synthetic_5']['skipped_fps'] = 0.5
        report = reviewer.evaluate(rows, dict.fromkeys(self.names, 3), require_detector=True)
        self.assertEqual(report['status'], 'fail')
        self.assertIn({'camera': 'synthetic_5', 'issue': 'skipped_fps_above_limit',
                       'samples': [1]}, report['failures'])

    def test_detector_timing_and_requests_must_coincide(self):
        samples = [self.legacy_sample() for _ in range(3)]
        for sample in samples:
            sample['detectors']['ov']['inference_speed'] = 0
        samples[0]['detectors']['ov']['inference_speed'] = 10
        samples[0]['other_cameras']['synthetic_5']['detection_fps'] = 0
        self.assertFalse(helpers.steady_checks(samples, self.names)['synthetic_5_steady'])

    def test_interrupted_marker_is_rejected_by_reviewer(self):
        with tempfile.TemporaryDirectory() as directory:
            capture = Path(directory) / 'capture.jsonl'
            capture.write_text(json.dumps(helpers.snapshot(self.stats, self.names)) +
                               '\n{"error":"capture_interrupted"}\n')
            with self.assertRaisesRegex(ValueError, 'line 2'):
                reviewer.load_capture(capture)


if __name__ == '__main__':
    unittest.main()
