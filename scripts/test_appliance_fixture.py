import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from check_appliance_fixture import CAMERAS, check, looping_match, summarize_samples


def video(indices, origin=0):
    return dict(dimensions='1920x1080', partial=False,
                frames=[dict(pts_s=origin+i/15, duration_s=1/15, bytes=100, sha256=f'{v:064x}')
                        for i,v in enumerate(indices)])


def sample(process=3, skip=0, inference=17):
    row = dict(camera_fps=3, process_fps=process, skipped_fps=skip, detection_fps=2)
    return dict(camera=row.copy(), other_cameras={c:row.copy() for c in CAMERAS[1:]},
                detectors=dict(ov=dict(inference_speed=inference)))


class ApplianceFixtureTests(unittest.TestCase):
    def test_clip_join_can_wrap_source_repeatedly(self):
        result = looping_match(video(range(90)),video([(89+i)%90 for i in range(210)], origin=123))
        self.assertTrue(result['passed'])
        self.assertEqual(result['join_offset_frame'],89)
        self.assertEqual(result['matching_frames'],210)

    def test_changed_dropped_reordered_and_retimed_frames_fail(self):
        source=video(range(90))
        for indices in ([1,2,4,5],[1,3,2,4],[1,2,999,4]):
            self.assertFalse(looping_match(source,video(indices))['passed'])
        clip=video([1,2,3,4]);clip['frames'][2]['pts_s']+=.03
        self.assertFalse(looping_match(source,clip)['passed'])
        self.assertFalse(looping_match(source,video([999,1]))['passed'])

    def test_incomplete_and_differently_sized_clip_cannot_pass(self):
        source=video(range(90));clip=video([1,2,3]);clip['partial']=True
        self.assertFalse(looping_match(source,clip)['passed'])
        clip['partial']=False;clip['dimensions']='640x360'
        self.assertFalse(looping_match(source,clip)['passed'])

    def test_repeated_pixels_report_offset_ambiguity(self):
        result=looping_match(video([1]*90),video([1]*3))
        self.assertTrue(result['passed'])
        self.assertEqual(result['passing_offsets'],90)

    def test_stats_include_startup_and_all_cameras(self):
        raw=dict(sample_count=2,capture_complete=True,samples=[sample(0,1,10),sample(3,0,20)])
        summary=summarize_samples(raw)
        self.assertTrue(summary['complete'])
        self.assertEqual(summary['median_detector_inference_ms'],15)
        self.assertEqual(summary['minimum_process_fps'],0)
        self.assertEqual(summary['maximum_skipped_fps'],1)
        raw['samples'][0]['other_cameras'].pop(CAMERAS[-1])
        self.assertFalse(summarize_samples(raw)['complete'])

    def test_missing_or_invalid_inference_samples_fail(self):
        for inference in (None,0,float('nan')):
            self.assertFalse(summarize_samples(dict(sample_count=1,capture_complete=True,
                                  samples=[sample(inference=inference)]))['complete'])

    def test_whole_report_sanitizes_ids_and_reuses_duplicate_decodes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);media=root/'smoke/media';media.mkdir(parents=True)
            raw=dict(synthetic_only=True,camera_count=5,camera_inputs={c:{} for c in CAMERAS},
                     decode='software',detector_device='CPU',sample_count=1,capture_complete=True,
                     samples=[sample()],utc='2026-12-20T07:00:00+00:00',complete=True,
                     decoder_errors=dict(crashes=0,surface_sync_errors=0,read_errors=0),
                     private_event_id='PRIVATE',container_state=dict(Pid=99999))
            (root/'smoke/results.json').write_text(json.dumps(raw))
            (root/'synthetic-frigate-phase-result.json').write_text(json.dumps(dict(returncode=0,reason=None,elapsed_seconds=45)))
            (root/'phase-monitor.jsonl').write_text('\n'.join(json.dumps(dict(phase='synthetic-frigate',utc=stamp,cpu_C=temp))
                           for stamp,temp in [('2026-12-19T07:00:00+00:00',99),('2026-12-20T07:00:01+00:00',65)]))
            for i,camera in enumerate(CAMERAS):
                (media/('manual-event-smoke.mp4' if i==0 else camera+'-event-smoke.mp4')).write_bytes(b'identical clip')
            with patch('check_appliance_fixture.decode',side_effect=[video(range(90)),video([1,2,3],100)]) as mocked:
                report=check(root)
            self.assertTrue(report['passed'])
            self.assertEqual(mocked.call_count,2)
            self.assertEqual(report['unique_clip_decodes'],1)
            self.assertEqual(report['telemetry']['maximum_cpu_c'],65)
            self.assertIsNone(report['telemetry']['gpu_temperature_c'])
            self.assertEqual([r['reused_decode'] for r in report['clips']],[False,True,True,True,True])
            self.assertNotIn('PRIVATE',json.dumps(report))
            self.assertNotIn('container_state',json.dumps(report))
            self.assertNotIn('synthetic_hevc',json.dumps(report))


if __name__ == '__main__':
    unittest.main()
