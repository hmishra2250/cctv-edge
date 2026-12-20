import importlib.util
import json
import os
import shutil
import subprocess
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('camera_config', Path(__file__).resolve().parents[1] / 'scripts/camera_config.py')
config = importlib.util.module_from_spec(spec)
spec.loader.exec_module(config)


class CameraFixtures:

    def load(self, *items):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'cameras.json'
            path.write_text(json.dumps({'cameras': items}))
            return config.load(path)

    def legacy(self, **extra):
        return dict(id='front', name='Front', channel=1, host='192.0.2.10', **extra)

class CameraConfigTests(CameraFixtures, unittest.TestCase):
    def test_legacy_frigate_uses_main_for_detection_and_recording(self):
        camera = self.load(self.legacy())[0]
        rendered = config.render('cameras:\n  # @cameras:frigate', [camera])
        self.assertIn('rtsp://go2rtc:8554/front_high_src', rendered)
        self.assertIn('roles: [detect, record]', rendered)
        self.assertIn('hwaccel_args: preset-intel-qsv-h265', rendered)
        self.assertNotIn('front_low_src', rendered)

    def test_compute_changes_preserve_source_roles_and_allow_no_gpu(self):
        root = Path(__file__).resolve().parents[1] / 'config'
        cameras = self.load(self.legacy(detect_stream='low'))
        for name in ('frigate', 'frigate-night-replay'):
            template = (root / f'{name}.yaml.template').read_text()
            for device in ('CPU', 'GPU', 'NPU'):
                with patch.dict(os.environ, dict(EDGE_INFERENCE=device, EDGE_DECODE='software')):
                    text = config.render(template, cameras)
                self.assertIn(f'device: {device}', text)
                self.assertNotIn('@openvino', text)
                self.assertNotIn('hwaccel_args: preset-', text)
                if name == 'frigate':
                    self.assertIn('front_high_src\n          roles: [record]', text)
                    self.assertIn('front_low_src\n          roles: [detect]', text)
            self.assertEqual(cameras[0]['hwaccel'], 'qsv')
            with patch.dict(os.environ, dict(EDGE_INFERENCE='AUTO')):
                with self.assertRaises(SystemExit):
                    config.render(template, cameras)

    def test_archive_is_explicit_live_only_and_independent_of_detection(self):
        root = Path(__file__).resolve().parents[1] / 'config'
        live = (root / 'frigate.yaml.template').read_text()
        replay = (root / 'frigate-night-replay.yaml.template').read_text()
        cameras = self.load(self.legacy(detect_stream='low'))
        with patch.dict(os.environ, {}, clear=True):
            default = config.render(live, cameras)
            before = config.render(replay, cameras)
            self.assertIn('continuous:\n    days: 0', default)
            os.environ['EDGE_CONTINUOUS_DAYS'] = '14'
            self.assertEqual(config.render(live, cameras), default.replace(
                'continuous:\n    days: 0', 'continuous:\n    days: 14'))
            self.assertEqual(config.render(replay, cameras), before)
            for bad in ('01', '-2', '1.2', '', '7\n  enabled: false', '100000'):
                os.environ['EDGE_CONTINUOUS_DAYS'] = bad
                with self.assertRaises(SystemExit):
                    config.render(live, cameras)

    def test_replay_keeps_environment_placeholders(self):
        camera = self.load(self.legacy())[0]
        rendered = config.render('cameras:\n  # @cameras:replay', [camera])
        self.assertIn('${REPLAY_FRONT_SOURCE}', rendered)
        self.assertIn('${REPLAY_FRONT}', rendered)

    def test_rejects_duplicate_channels(self):
        with self.assertRaises(SystemExit):
            self.load(self.legacy(), dict(id='back', channel=1, host='192.0.2.11'))

    def test_id_cannot_inject_yaml_lines(self):
        for camera_id in ['front\n', 'front: other', 'front\nother']:
            with self.subTest(camera_id=camera_id), self.assertRaises(SystemExit):
                self.load(dict(id=camera_id, channel=1, host='192.0.2.1'))

    def test_rejects_ffmpeg_override(self):
        with self.assertRaises(SystemExit):
            self.load(self.legacy(frigate={'ffmpeg': {}}))

class StreamConfigTests(CameraFixtures, unittest.TestCase):
    def test_hwaccel_is_selectable_per_camera_with_mixed_codecs(self):
        cameras = self.load(self.legacy(),
            dict(id='vaapi_h264', channel=2, host='192.0.2.12', hwaccel='vaapi', video_codec='h264', detect_stream='low'),
            dict(id='vaapi_h265', channel=3, host='192.0.2.13', hwaccel='vaapi', video_codec='h265'),
            dict(id='qsv_h264', channel=4, host='192.0.2.14', hwaccel='qsv', video_codec='h264'))
        expected = ['preset-intel-qsv-h265', 'preset-vaapi', 'preset-vaapi', 'preset-intel-qsv-h264']
        for camera, preset in zip(cameras, expected):
            with self.subTest(camera=camera['id']):
                block = '\n'.join(config._block('frigate', camera, '  '))
                self.assertIn(f'hwaccel_args: {preset}', block)
        template = 'ffmpeg:\n  hwaccel_args: preset-intel-qsv-h265\ncameras:\n  # @cameras:frigate'
        self.assertTrue(config.render(template, cameras).startswith('ffmpeg:\n  hwaccel_args: preset-intel-qsv-h265\n'))

    def test_direct_browser_stream_is_explicit_and_low_only(self):
        cameras = self.load(self.legacy(), dict(id='other', channel=2, host='192.0.2.20'))
        with patch.dict(os.environ, {'CCTV_USERNAME':'fixture','CCTV_PASSWORD':'fixture',
                                     'LIVE_H264_LOW_COPY':'unused, front'}):
            rendered = config.render('streams:\n  # @cameras:go2rtc', cameras)
        self.assertIn('rtsp://127.0.0.1:8554/front_low_src?video=h264#media=video', rendered)
        self.assertNotIn('ffmpeg:front_low_src', rendered)
        self.assertIn('ffmpeg:front_high_src#video=h264#width=1280', rendered)
        self.assertIn('ffmpeg:other_low_src#video=h264', rendered)

    def test_software_decode_does_not_change_sibling_or_record_input(self):
        cameras = self.load(self.legacy(hwaccel='software', detect_stream='low'),
                            dict(id='other', channel=2, host='192.0.2.20'))
        rendered = config.render('ffmpeg:\n  hwaccel_args: preset-intel-qsv-h265\ncameras:\n  # @cameras:frigate', cameras)
        self.assertEqual(rendered.count('hwaccel_args: []'), 1)
        self.assertEqual(rendered.count('hwaccel_args: preset-intel-qsv-h265'), 2)
        self.assertIn('front_low_src\n          roles: [detect]', rendered)
        self.assertIn('front_high_src\n          roles: [record]', rendered)

    def test_low_detection_keeps_high_recording(self):
        camera = self.load(self.legacy(detect_stream='low', video_codec='h264'))[0]
        rendered = config.render('cameras:\n  # @cameras:frigate', [camera])
        self.assertIn('front_low_src\n          roles: [detect]', rendered)
        self.assertIn('front_high_src\n          roles: [record]', rendered)
        self.assertIn('preset-intel-qsv-h264', rendered)
        self.assertNotIn('[detect, record]', rendered)

    def test_generic_single_stream_and_dahua_can_coexist(self):
        cameras = self.load(self.legacy(), dict(id='hikvision', channel=2,
            rtsp_main='rtsp://192.0.2.20:554/Streaming/Channels/101', video_codec='h264'))
        with patch.dict(os.environ, {'CCTV_USERNAME': 'u@name', 'CCTV_PASSWORD': 'p$a:ss'}):
            rendered = config.render('streams:\n  # @cameras:go2rtc', cameras)
        self.assertIn('u%40name:p%24a%3Ass@192.0.2.10', rendered)
        self.assertEqual(rendered.count('rtsp://192.0.2.20:554/Streaming/Channels/101'), 2)
        self.assertIn('hikvision_low_src', rendered)

    def test_rtsp_channel_is_independent_of_nvr_channel(self):
        camera = self.load(self.legacy(rtsp_channel=4))[0]
        with patch.dict(os.environ, {'CCTV_USERNAME': 'u', 'CCTV_PASSWORD': 'p'}):
            rendered = config.render('streams:\n  # @cameras:go2rtc', [camera])
        self.assertIn('channel=4&subtype=0', rendered)
        self.assertEqual(camera['channel'], 1)

    def test_expanded_url_is_quoted_without_shell_substitution(self):
        camera = self.load(dict(id='generic', channel=1, rtsp_main='${FRONT_RTSP}'))[0]
        with patch.dict(os.environ, {'FRONT_RTSP': 'rtsp://u:p$word@192.0.2.1/live?x="a"'}):
            lines = config._block('go2rtc', camera, '')
        self.assertEqual(json.loads(lines[1].strip()[2:]), 'rtsp://u:p$word@192.0.2.1/live?x="a"')

    def test_missing_environment_error_does_not_expose_url(self):
        camera = self.load(dict(id='generic', channel=1, rtsp_main='rtsp://u:secret@${NOT_SET_CAMERA_HOST}/live'))[0]
        with patch.dict(os.environ, {}, clear=True), self.assertRaises(SystemExit) as error:
            config._block('go2rtc', camera, '')
        self.assertNotIn('secret', str(error.exception))
        self.assertIn('NOT_SET_CAMERA_HOST', str(error.exception))

    def test_invalid_urls_and_fields_are_rejected(self):
        for url in ['http://192.0.2.1/live', 'rtsp://', 'rtsp://192.0.2.1:bad/live',
                    'rtsp://192.0.2.1/live\nother: yes', 'rtsp://192.0.2.1/live#video=h264']:
            with self.subTest(url=url), self.assertRaises(SystemExit):
                self.load(dict(id='generic', channel=1, rtsp_main=url))
        for extra in [dict(detect_stream='sub'), dict(video_codec='av1'), dict(hwaccel='cuda'),
                      dict(hwaccel=True), dict(rtsp_channel=True),
                      dict(frigate={'objects:\n  enabled': True})]:
            with self.subTest(extra=extra), self.assertRaises(SystemExit):
                self.load(self.legacy(**extra))

    def test_low_requires_a_real_substream_for_generic_camera(self):
        with self.assertRaises(SystemExit):
            self.load(dict(id='generic', channel=1, rtsp_main='rtsp://192.0.2.1/live', detect_stream='low'))

    def test_generic_render_needs_no_shared_credentials(self):
        camera = self.load(dict(id='generic', channel=1, rtsp_main='rtsp://192.0.2.1/live'))[0]
        with patch.dict(os.environ, {}, clear=True):
            rendered = config.render('streams:\n  # @cameras:go2rtc', [camera])
        self.assertIn('rtsp://192.0.2.1/live', rendered)


class PrepareConfigTests(unittest.TestCase):
    def test_generic_generation_and_failed_update_preserve_working_files(self):
        source = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'scripts').mkdir()
            (root / 'config').mkdir()
            for filename in ['camera_config.py', 'prepare-config.sh']:
                shutil.copy(source / 'scripts' / filename, root / 'scripts' / filename)
            for filename in ['go2rtc.yaml.template', 'frigate.yaml.template']:
                shutil.copy(source / 'config' / filename, root / 'config' / filename)
            cameras = root / 'config/cameras.json'
            cameras.write_text(json.dumps({'cameras': [dict(id='front', name='Front', channel=1,
                rtsp_main='${TEST_RTSP}', video_codec='h264')]}))
            (root / '.env').write_text("TEST_RTSP='rtsp://u:p$word@192.0.2.1/live'\n")
            environment = dict(os.environ)
            for name in ['CAMERAS_CONFIG', 'CCTV_USERNAME', 'CCTV_PASSWORD', 'NVR_HOST']:
                environment.pop(name, None)
            result = subprocess.run(['bash', str(root / 'scripts/prepare-config.sh')],
                env=environment, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            output = root / 'config/generated'
            working = {path.name: path.read_bytes() for path in output.iterdir()}
            self.assertIn(b'p$word', working['go2rtc.yaml'])
            self.assertNotIn(b'rtsp', working['cameras.json'])
            self.assertNotIn(b'p$word', working['cameras.json'])
            self.assertEqual((output / 'go2rtc.yaml').stat().st_mode & 0o777, 0o600)
            self.assertEqual((output / 'frigate.yaml').stat().st_mode & 0o777, 0o600)
            cameras.write_text(json.dumps({'cameras': [dict(id='front', channel=1,
                rtsp_main='${TEST_RTSP}', detect_stream='low')]}))
            failed = subprocess.run(['bash', str(root / 'scripts/prepare-config.sh')],
                env=environment, capture_output=True, text=True)
            self.assertNotEqual(failed.returncode, 0)
            self.assertNotIn('p$word', failed.stdout + failed.stderr)
            self.assertEqual({path.name: path.read_bytes() for path in output.iterdir()}, working)


class SiteScaleTests(CameraFixtures, unittest.TestCase):
    def test_generated_stream_roles_at_nonstandard_and_large_counts(self):
        for count in (1, 6, 15, 32, 128, 129, 425):
            with self.subTest(count=count):
                cameras = self.load(*(dict(id=f"cam_{i}", channel=i,
                    rtsp_main=f"rtsp://camera.invalid/{i}/main",
                    rtsp_sub=f"rtsp://camera.invalid/{i}/sub",
                    detect_stream="low") for i in range(1, count+1)))
                streams = config.render("streams:\n  # @cameras:go2rtc", cameras)
                self.assertEqual(streams.count("_high_src:"), count)
                self.assertEqual(streams.count("_low_src:"), count)
                frigate = config.render("cameras:\n  # @cameras:frigate", cameras)
                self.assertEqual(frigate.count("roles: [detect]"), count)
                self.assertEqual(frigate.count("roles: [record]"), count)
                self.assertIn(f"/cam_{count}_low_src", frigate)

if __name__ == '__main__':
    unittest.main()
