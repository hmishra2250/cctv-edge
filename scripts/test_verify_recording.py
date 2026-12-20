from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from verify_recording import compare, parse_hashes, verify


def fixture(names='abcd', offset=0):
    return dict(dimensions='64x48', frames=[dict(sha256=c*64, bytes=100,
                pts_s=i/10+offset, duration_s=.1) for i, c in enumerate(names)])


class VerificationTest(unittest.TestCase):
    def test_constant_timestamp_offset_preserves_video(self):
        self.assertTrue(compare(fixture(), fixture(offset=7))['passed'])

    def test_deleted_duplicated_changed_and_reordered_frames_fail(self):
        for names in ['abd', 'abbcd', 'abed', 'acbd', 'bcd']:
            with self.subTest(names=names):
                report = compare(fixture(), fixture(names))
                self.assertFalse(report['passed'])
                self.assertTrue(report['changes'])

    def test_relative_timestamp_gap_and_nonincreasing_pts_fail(self):
        source = fixture()
        for pts in [.5, .1]:
            candidate = fixture()
            candidate['frames'][2]['pts_s'] = pts
            self.assertFalse(compare(source, candidate)['passed'])

    def test_partial_and_dimensions_never_pass(self):
        for key, value in [('partial', True), ('dimensions', '32x24')]:
            candidate = fixture()
            candidate[key] = value
            self.assertFalse(compare(fixture(), candidate)['passed'])

    def test_same_frozen_frames_can_be_preserved(self):
        self.assertTrue(compare(fixture('aaaa'), fixture('aaaa', offset=3))['passed'])
        self.assertFalse(compare(fixture('aaaa'), fixture('aaa'))['passed'])

    def test_each_frame_duration_is_verified(self):
        candidate = fixture()
        candidate['frames'][1]['duration_s'] = .2
        self.assertFalse(compare(fixture(), candidate)['passed'])

    def test_framehash_parser(self):
        text = '#tb 0: 1/1000\n#dimensions 0: 64x48\n0, 5, 5, 100, 4608, '+('a'*64)+'\n'
        result = parse_hashes(text)
        self.assertEqual(result['frames'][0]['pts_s'], .005)
        self.assertEqual(result['frames'][0]['duration_s'], .1)
        for value in ['', text.replace('a'*64, 'broken'), text.replace('1/1000', '0/1')]:
            with self.assertRaises(ValueError):
                parse_hashes(value)

    def test_tolerance_rejects_invalid_values(self):
        for value in [float('nan'), -1, 2]:
            with self.assertRaises(ValueError):
                compare(fixture(), fixture(), value)


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'FFmpeg and ffprobe required')
class MediaVerificationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.root = Path(cls.folder.name)
        cls.source = cls.root/'source.mkv'
        cls.run_ffmpeg('-f', 'lavfi', '-i', 'testsrc2=size=64x48:rate=10', '-t', '2',
                       '-c:v', 'ffv1', str(cls.source))

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    @staticmethod
    def run_ffmpeg(*args):
        subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-threads', '1',
                        '-filter_threads', '1', *args], check=True, capture_output=True, timeout=20)

    def test_lossless_rewrap_and_changed_start_pass(self):
        output = self.root/'copy.avi'
        self.run_ffmpeg('-i', str(self.source), '-c:v', 'copy', str(output))
        self.assertTrue(verify(self.source, output)['passed'])
        output = self.root/'shift.mkv'
        self.run_ffmpeg('-i', str(self.source), '-c:v', 'copy', '-output_ts_offset', '3', str(output))
        report = verify(self.source, output)
        self.assertTrue(report['passed'])
        self.assertAlmostEqual(report['container_start_shift_s'], 3)

    def test_frame_drop_reports_missing_and_gap(self):
        output = self.root/'drop.mkv'
        self.run_ffmpeg('-i', str(self.source), '-vf', "select='not(eq(n,8))'", '-fps_mode',
                        'passthrough', '-c:v', 'ffv1', str(output))
        report = verify(self.source, output)
        self.assertFalse(report['passed'])
        self.assertEqual(report['source_unmatched'], 1)
        self.assertEqual(report['recording_unmatched'], 0)
        self.assertTrue(report['recording_timing']['long_intervals'])

    def test_reencode_and_limit_fail(self):
        output = self.root/'changed.mkv'
        self.run_ffmpeg('-i', str(self.source), '-vf', 'negate', '-c:v', 'ffv1', str(output))
        self.assertFalse(verify(self.source, output)['passed'])
        report = verify(self.source, output, limit=5)
        self.assertFalse(report['complete'])
        self.assertFalse(report['passed'])
