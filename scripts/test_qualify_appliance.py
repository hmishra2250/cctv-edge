import json
from pathlib import Path
import subprocess
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

import qualify_appliance as qualify

ROOT = Path(__file__).resolve().parent


class QualificationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.path = self.root/'trial.json'
        self.spec = dict(schema_version=1, machine='Physical N150 test unit', accelerator='CPU',
                         cameras={'front': 3, 'gate': 3}, hardware='hardware.json',
                         labels='labels.json', temperatures='temperatures.jsonl',
                         baseline=dict(config='baseline.yml', stats='baseline.jsonl', events='baseline-events.json'),
                         candidate=dict(config='candidate.yml', stats='candidate.jsonl', events='candidate-events.json'),
                         recordings={name: dict(source=name+'-source.mp4', recording=name+'-recording.mp4')
                                     for name in ('front', 'gate')})
        self.dump('hardware.json', dict(platform='Linux', hardware=dict(cpu_model='Intel N150', memory_kib=16000000)))
        labels = [dict(camera=camera, id=str(i), label='person', start_time=10, end_time=20)
                  for i, camera in enumerate(('front', 'gate'))]
        for name in ('labels.json', 'baseline-events.json', 'candidate-events.json'):
            self.dump(name, labels)
        self.capture = (ROOT/'fixtures/frigate-capture/pass.jsonl').read_text()
        for mode in ('baseline', 'candidate'):
            (self.root/(mode+'.jsonl')).write_text(self.capture)
            (self.root/(mode+'.yml')).write_text(mode)
        raw = [json.loads(line) for line in self.capture.splitlines()]
        (self.root/'temperatures.jsonl').write_text('\n'.join(json.dumps(dict(captured_at=r['captured_at'], cpu_c=65)) for r in raw))
        for row in self.spec['recordings'].values():
            for name in row.values():
                (self.root/name).write_bytes(b'video placeholder')
        self.real_verify = qualify.verify
        self.video = patch.object(qualify, 'verify', return_value=dict(passed=True, complete=True, source_frames=90))
        self.verify = self.video.start()
        self.addCleanup(self.video.stop)

    def dump(self, name, data):
        (self.root/name).write_text(json.dumps(data))

    def report(self):
        self.dump('trial.json', self.spec)
        return qualify.qualify(self.path)

    def test_complete_bounded_trial_passes_with_file_hashes(self):
        result = self.report()
        self.assertEqual(result['status'], 'pass')
        self.assertFalse(result['customer_release_ready'])
        self.assertEqual(len(result['evidence_sha256']['front-source.mp4']), 64)
        self.assertEqual(self.verify.call_count, 2)
        self.assertEqual(result['performance']['detector_speedup'], 1)

    def test_newly_missed_incident_fails(self):
        self.dump('candidate-events.json', [json.loads((self.root/'labels.json').read_text())[0]])
        result = self.report()
        self.assertEqual(result['status'], 'fail')
        self.assertEqual(result['checks']['events']['newly_missed_ids'], ['1'])

    def test_unchanged_baseline_miss_still_fails(self):
        for name in ('baseline-events.json', 'candidate-events.json'):
            self.dump(name, [])
        self.assertEqual(self.report()['status'], 'fail')

    def test_additional_false_alarm_fails(self):
        rows = json.loads((self.root/'labels.json').read_text())
        rows.append(dict(camera='gate', id='false', label='person', start_time=30, end_time=40))
        self.dump('candidate-events.json', rows)
        self.assertEqual(self.report()['checks']['events']['status'], 'fail')

    def test_every_camera_needs_incident_labels(self):
        self.dump('labels.json', [json.loads((self.root/'labels.json').read_text())[0]])
        self.assertEqual(self.report()['status'], 'insufficient_evidence')

    def test_every_camera_needs_recording_evidence(self):
        del self.spec['recordings']['gate']
        self.assertEqual(self.report()['status'], 'insufficient_evidence')

    def test_partial_recording_cannot_pass(self):
        self.verify.return_value = dict(passed=False, complete=False)
        self.assertEqual(self.report()['status'], 'insufficient_evidence')

    def test_changed_recording_fails(self):
        self.verify.return_value = dict(passed=False, complete=True)
        self.assertEqual(self.report()['status'], 'fail')

    def test_hot_candidate_fails(self):
        path = self.root/'temperatures.jsonl'
        path.write_text(path.read_text().replace('65', '95'))
        self.assertEqual(self.report()['status'], 'fail')

    def test_gpu_requires_gpu_temperature(self):
        self.spec['accelerator'] = 'GPU'
        self.assertEqual(self.report()['status'], 'insufficient_evidence')

    def test_short_temperature_window_is_incomplete(self):
        path = self.root/'temperatures.jsonl'
        path.write_text('\n'.join(path.read_text().splitlines()[1:]))
        self.assertEqual(self.report()['status'], 'insufficient_evidence')

    def test_missing_inventory_cannot_pass(self):
        (self.root/'hardware.json').unlink()
        self.assertEqual(self.report()['status'], 'insufficient_evidence')

    def test_missing_candidate_capture_cannot_pass(self):
        (self.root/'candidate.jsonl').unlink()
        self.assertEqual(self.report()['status'], 'insufficient_evidence')

    def test_sampling_skip_fails_even_with_matching_recordings(self):
        (self.root/'candidate.jsonl').write_text(self.capture.replace('"skipped_fps": 0', '"skipped_fps": 1'))
        self.assertEqual(self.report()['checks']['candidate_processing']['status'], 'fail')

    def test_missing_config_is_incomplete(self):
        (self.root/'candidate.yml').unlink()
        self.assertEqual(self.report()['status'], 'insufficient_evidence')

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'FFmpeg required')
    def test_real_video_verifier_accepts_full_clip_and_rejects_missing_frame(self):
        source = self.root/'front-source.mp4'
        subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i',
                        'testsrc2=size=32x32:rate=2:duration=1', '-c:v', 'mpeg4', '-y', str(source)],
                       check=True, capture_output=True)
        for camera in self.spec['recordings']:
            shutil.copyfile(source, self.root/(camera+'-recording.mp4'))
            if camera != 'front':
                shutil.copyfile(source, self.root/(camera+'-source.mp4'))
        with patch.object(qualify, 'verify', self.real_verify):
            self.assertEqual(self.report()['status'], 'pass')
            subprocess.run(['ffmpeg', '-v', 'error', '-i', str(source), '-frames:v', '1',
                            '-c:v', 'copy', '-y', str(self.root/'gate-recording.mp4')],
                           check=True, capture_output=True)
            self.assertEqual(self.report()['checks']['recording_gate']['status'], 'fail')

    def test_bad_manifest_cli_returns_json_and_nonzero(self):
        self.path.write_text('{}')
        result = subprocess.run([sys.executable, str(ROOT/'qualify_appliance.py'), str(self.path)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stdout)['status'], 'insufficient_evidence')


class PairedTrialTests(unittest.TestCase):
    def setUp(self):
        import copy
        import datetime as dt
        from compare_appliance_trials import compare_runs
        self.compare = compare_runs
        self.fixture = QualificationTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.paths = []
        f = self.fixture
        for i in range(3):
            spec = copy.deepcopy(f.spec)
            for j, mode in enumerate(('baseline','candidate')):
                rows = [json.loads(line) for line in f.capture.splitlines()]
                for r in rows:
                    stamp = dt.datetime.fromisoformat(r['captured_at'])
                    r['captured_at'] = (stamp+dt.timedelta(hours=i*2+j)).isoformat()
                    r['stats']['detectors']['ov']['inference_speed'] = 8 if j else 10
                filename = f'{mode}-{i}.jsonl'
                spec[mode]['stats'] = filename
                (f.root/filename).write_text('\n'.join(map(json.dumps, rows)))
            spec['temperatures'] = f'thermal-{i}.jsonl'
            (f.root/spec['temperatures']).write_text('\n'.join(
                json.dumps(dict(captured_at=r['captured_at'], cpu_c=65)) for r in rows))
            f.dump(f'pair-{i}.json', spec)
            self.paths.append(f.root/f'pair-{i}.json')

    def test_revalidate_every_pair_and_reject_quality_loss(self):
        report = self.compare(self.paths)
        self.assertEqual(report['status'], 'pass')
        self.assertAlmostEqual(report['median_reduction_pct'], 20)
        self.assertFalse(report['customer_release_ready'])
        self.fixture.dump('candidate-events.json', [])
        self.assertEqual(self.compare(self.paths)['status'], 'fail')

    def test_bad_tail_rejects_faster_median(self):
        path = self.fixture.root/'candidate-1.jsonl'
        path.write_text(path.read_text().replace('"inference_speed": 8', '"inference_speed": 11', 1))
        self.assertFalse(self.compare(self.paths)['no_p95_regression'])
        self.assertEqual(self.compare(self.paths)['status'], 'fail')

    def test_duplicate_pair_and_short_series_rejected(self):
        with self.assertRaisesRegex(ValueError, 'overlapping'):
            self.compare(self.paths[:2]+self.paths[:1])
        with self.assertRaises(ValueError):
            self.compare(self.paths[:2])

    def test_unmatched_inputs_rejected(self):
        spec = qualify.read_json(self.paths[1])
        spec['machine'] = 'A different unit'
        self.fixture.dump(self.paths[1].name, spec)
        with self.assertRaisesRegex(ValueError, 'Machine'):
            self.compare(self.paths)


if __name__ == '__main__':
    unittest.main()
