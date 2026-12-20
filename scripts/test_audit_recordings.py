"""Archive bitrate arithmetic and offline/privacy boundaries."""
import contextlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from audit_recordings import audit, main


class RecordingAuditTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.one = self.root / 'private-shop-person-name.mp4'
        self.two = self.root / 'private-address.ts'
        self.one.write_bytes(b'x' * 125000)
        self.two.write_bytes(b'x' * 750000)

    @staticmethod
    def probe(seconds):
        return subprocess.CompletedProcess([], 0, stdout=json.dumps({'format':{'duration':str(seconds)}}), stderr='')

    def test_duration_weighting_instead_of_mean_segment_bitrate(self):
        with patch('audit_recordings.subprocess.run', side_effect=[self.probe(1),self.probe(3)]):
            result = audit([self.one, self.two], cameras=4, hours_per_day=12)
        self.assertEqual(result['total_bytes'], 875000)
        self.assertEqual(result['total_sample_seconds'], 4)
        self.assertEqual(result['duration_weighted_container_mbps'], 1.75)
        self.assertEqual(result['min_segment_container_mbps'], 1)
        self.assertEqual(result['max_segment_container_mbps'], 2)
        self.assertAlmostEqual(result['per_camera_continuous_24h_gb'], 18.9)
        self.assertAlmostEqual(result['extrapolated_scheduled_site_gb_per_day'], 37.8)
        text = json.dumps(result)
        for private in (str(self.root), self.one.name, self.two.name):
            self.assertNotIn(private, text)

    def test_only_file_protocol_and_container_duration_requested(self):
        with patch('audit_recordings.subprocess.run', return_value=self.probe(1)) as mock:
            audit([self.one])
        command = mock.call_args.args[0]
        self.assertEqual(command[command.index('-protocol_whitelist')+1], 'file')
        self.assertEqual(command[command.index('-show_entries')+1], 'format=duration')
        self.assertIn('-format_whitelist', command)
        self.assertEqual(command[-1], str(self.one.resolve()))
        self.assertTrue(mock.call_args.kwargs['capture_output'])
        self.assertEqual(mock.call_args.kwargs['timeout'], 20)
        self.assertNotIn('shell',mock.call_args.kwargs)

    def test_reject_urls_directories_playlists_empty_missing_and_duplicate_files(self):
        empty = self.root/'empty.mp4'
        empty.touch()
        playlist = self.root/'list.m3u8'
        playlist.write_text('http://example.com/private')
        alias = self.root/'same-file.mp4'
        alias.hardlink_to(self.one)
        cases = [[self.root], [playlist], [empty], [self.root/'absent.mp4'],
                 ['https://user:password@example.com/a.mp4'], ['rtsp:camera'],
                 ['file:///private/person.mp4'], [self.one, self.one], [self.one,alias], []]
        with patch('audit_recordings.subprocess.run') as mock:
            for paths in cases:
                with self.subTest(paths=paths), self.assertRaises(ValueError) as error:
                    audit(paths)
                self.assertNotIn('user:password',str(error.exception))
                self.assertNotIn('private/person',str(error.exception))
            mock.assert_not_called()

    def test_invalid_extrapolation_inputs(self):
        cases = [{'cameras':0},{'cameras':True},{'cameras':1.5},{'hours_per_day':0},
                 {'hours_per_day':25},{'hours_per_day':float('nan')},{'hours_per_day':True}]
        with patch('audit_recordings.subprocess.run') as mock:
            for kwargs in cases:
                with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                    audit([self.one], **kwargs)
            mock.assert_not_called()

    def test_probe_diagnostics_suppressed_on_failure(self):
        errors = [FileNotFoundError('private path'),
                  subprocess.TimeoutExpired('private filename',20,stderr='password secret'),
                  subprocess.CalledProcessError(1,'ffprobe',stderr='private address secret')]
        for error in errors:
            with self.subTest(error=type(error)), patch('audit_recordings.subprocess.run', side_effect=error):
                with self.assertRaises(ValueError) as caught:
                    audit([self.one])
                self.assertNotIn('private',str(caught.exception))
                self.assertNotIn('secret',str(caught.exception))

    def test_invalid_or_missing_duration(self):
        values = ['bad',json.dumps({}),json.dumps({'format':{}})]
        values += [json.dumps({'format':{'duration':duration}}) for duration in ('N/A','nan','inf','0','-1',None)]
        for value in values:
            result = subprocess.CompletedProcess([],0,stdout=value)
            with self.subTest(value=value), patch('audit_recordings.subprocess.run',return_value=result):
                with self.assertRaises(ValueError):
                    audit([self.one])

    def test_reject_file_changed_during_probe(self):
        def change(*args, **kwargs):
            self.one.write_bytes(b'new file contents')
            return self.probe(1)
        with patch('audit_recordings.subprocess.run',side_effect=change):
            with self.assertRaisesRegex(ValueError,'changed during'):
                audit([self.one])

    def test_cli_json_and_sample_indices(self):
        output = io.StringIO()
        with patch('audit_recordings.subprocess.run',return_value=self.probe(2)), contextlib.redirect_stdout(output):
            self.assertEqual(main([str(self.one),'--cameras','3','--hours-per-day','8']),0)
        result = json.loads(output.getvalue())
        self.assertEqual(result['sample_count'],1)
        self.assertEqual(result['samples'][0]['sample'],1)
        self.assertEqual(result['duration_weighted_container_mbps'],.5)
        self.assertEqual(result['assumptions']['cameras'],3)
        self.assertNotIn(self.one.name,output.getvalue())


if __name__ == '__main__':
    unittest.main()
