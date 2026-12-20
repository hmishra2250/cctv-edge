#!/usr/bin/env python3
"""Qualify a bounded replay on a real appliance using local evidence files."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import statistics

from check_frigate_capture import evaluate, load_capture, number
from compare_events import compare
from verify_recording import verify


def read_json(path):
    return json.loads(path.read_text())


def thermal(rows, start, end, gpu, cpu_limit, gpu_limit):
    if not isinstance(rows, list) or not rows:
        raise ValueError('Missing temperature samples')
    stamps, cpu, gpu_values = [], [], []
    for row in rows:
        stamp = dt.datetime.fromisoformat(row['captured_at'].replace('Z', '+00:00'))
        if stamp.tzinfo is None or stamp.utcoffset() is None:
            raise ValueError('Temperature timestamp requires a timezone')
        stamps.append(stamp.timestamp())
        for key, values in [('cpu_c', cpu)] + ([('gpu_c', gpu_values)] if gpu else []):
            value = row.get(key)
            if not number(value) or value <= 0:
                raise ValueError('Missing or invalid temperature')
            values.append(value)
    intervals = [b-a for a, b in zip(stamps, stamps[1:])]
    complete = (len(rows) >= 2 and all(0 < gap <= 60 for gap in intervals)
                and stamps[0] <= start and stamps[-1] >= end)
    return dict(status='fail' if max(cpu) > cpu_limit or (gpu and max(gpu_values) > gpu_limit)
                else 'pass' if complete else 'insufficient_evidence',
                maximum_cpu_c=max(cpu), maximum_gpu_c=max(gpu_values) if gpu_values else None,
                cpu_limit_c=cpu_limit, gpu_limit_c=gpu_limit if gpu else None,
                covers_candidate_capture=complete, samples=len(rows))


def qualify(manifest_path, *, max_frames=1800):
    manifest_path = Path(manifest_path).resolve()
    spec = read_json(manifest_path)
    if spec.get('schema_version') != 1 or not isinstance(spec.get('machine'), str) or not spec['machine'].strip():
        raise ValueError('Require schema_version 1 and machine description')
    expected = spec['cameras']
    if (not isinstance(expected, dict) or not expected or any(
            not isinstance(k, str) or not k.strip() or not number(v) or v <= 0 for k,v in expected.items())):
        raise ValueError('Require each camera and its positive target FPS')
    if spec.get('accelerator') not in ('CPU', 'GPU', 'NPU'):
        raise ValueError('Declare the candidate accelerator CPU, GPU or NPU')
    # The policies are explicit so a report records the thresholds used for this machine.
    cpu_limit, gpu_limit = spec.get('max_cpu_c', 85), spec.get('max_gpu_c', 80)
    if any(not number(v) or not 0 < v <= 110 for v in (cpu_limit, gpu_limit)):
        raise ValueError('Invalid temperature policy')
    files, checks = {}, {}

    def file(name):
        if not isinstance(name, str) or not name:
            raise ValueError('Missing evidence path')
        path = (manifest_path.parent/name).resolve(strict=True)
        if not path.is_file():
            raise ValueError('Evidence must be a regular file')
        digest = hashlib.sha256()
        with path.open('rb') as stream:
            for part in iter(lambda: stream.read(1024*1024), b''):
                digest.update(part)
        files[name] = digest.hexdigest()
        return path

    def run(name, operation):
        try:
            checks[name] = operation()
        except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError):
            checks[name] = dict(status='insufficient_evidence', reason='Required local evidence is missing or invalid')

    def hardware():
        data = read_json(file(spec['hardware']))
        row = data['hardware']
        complete = (data.get('platform') == 'Linux' and isinstance(row.get('cpu_model'), str)
                    and bool(row['cpu_model'].strip()) and number(row.get('memory_kib')) and row['memory_kib'] > 0)
        return dict(status='pass' if complete else 'insufficient_evidence', platform=data.get('platform'),
                    cpu_model=row.get('cpu_model'), memory_kib=row.get('memory_kib'),
                    accelerator=spec['accelerator'], scope='Inventory supplied for this trial. Confirm runtime selection in startup logs.')
    run('hardware', hardware)
    samples = {}
    for mode in ('baseline', 'candidate'):
        def capture(mode=mode):
            file(spec[mode]['config'])
            rows = load_capture(file(spec[mode]['stats']))
            samples[mode] = rows
            return evaluate(rows, expected, min_ratio=1, require_detector=True)
        run(mode+'_processing', capture)

    def events():
        labels = read_json(file(spec['labels']))
        if not isinstance(labels, list) or {r['camera'] for r in labels} != set(expected):
            raise ValueError('Need labelled incidents for every expected camera')
        baseline = read_json(file(spec['baseline']['events']))
        candidate = read_json(file(spec['candidate']['events']))
        if any(r['camera'] not in expected for r in baseline+candidate):
            raise ValueError('Unexpected camera in events')
        result = compare(labels, baseline, candidate)
        # A preserved baseline miss remains a miss in this bounded acceptance replay.
        result['status'] = 'fail' if result['regression'] or result['candidate']['missed_ids'] else 'pass'
        return result
    run('events', events)

    def temperatures():
        rows = samples.get('candidate', [])
        if len(rows) < 2:
            raise ValueError('Candidate capture unavailable')
        values = [json.loads(line) for line in file(spec['temperatures']).read_text().splitlines() if line.strip()]
        return thermal(values, rows[0][0], rows[-1][0], spec['accelerator'] == 'GPU', cpu_limit, gpu_limit)
    run('temperatures', temperatures)

    recordings = spec.get('recordings', {})
    if not isinstance(recordings, dict) or set(recordings) != set(expected):
        checks['recording_coverage'] = dict(status='insufficient_evidence', reason='Require one aligned source and recorded clip per expected camera')
        recordings = {}
    for camera, paths in recordings.items():
        def recording(paths=paths):
            result = verify(file(paths['source']), file(paths['recording']), limit=max_frames)
            result['status'] = 'pass' if result['passed'] else 'fail' if result['complete'] else 'insufficient_evidence'
            return result
        run('recording_'+camera, recording)

    statuses = [row['status'] for row in checks.values()]
    status = 'fail' if 'fail' in statuses else 'insufficient_evidence' if 'insufficient_evidence' in statuses else 'pass'
    performance = {}
    for mode, rows in samples.items():
        speeds = [d['inference_speed'] for _, stats in rows
                  if isinstance(stats.get('detectors'), dict) for d in stats['detectors'].values()
                  if isinstance(d, dict) and number(d.get('inference_speed')) and d['inference_speed'] > 0]
        performance[mode] = dict(median_detector_ms=statistics.median(speeds) if speeds else None)
    if len(performance) == 2 and all(p['median_detector_ms'] for p in performance.values()):
        performance['detector_speedup'] = performance['baseline']['median_detector_ms']/performance['candidate']['median_detector_ms']
    return dict(schema_version=1, status=status, machine=spec['machine'], camera_count=len(expected),
                scope='Acceptance of supplied bounded replay evidence. No installed capacity rating or guarantee of unseen-event detection.',
                customer_release_ready=False,
                remaining=['Review incident matches and false alarms against source footage.',
                           'Run the intended stream count with simultaneous motion, recording, live viewing and export.',
                           'Measure archive continuity, disk rollover, audio, power recovery and stream reconnects over a sustained site trial.',
                           'Measure wall power, memory, storage growth and alert delivery on the physical appliance.'],
                checks=checks, performance=performance, evidence_sha256=files)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('--max-frames', type=int, default=1800, help='Complete clip limit, 1–3600 frames')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args(argv)
    try:
        if not 1 <= args.max_frames <= 3600:
            raise ValueError('Invalid frame limit')
        report = qualify(args.manifest, max_frames=args.max_frames)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        report = dict(status='insufficient_evidence', reason='Invalid manifest or acceptance policy')
    payload = json.dumps(report, indent=2, allow_nan=False)+'\n'
    if args.output:
        args.output.write_text(payload)
    print(payload, end='')
    return {'pass': 0, 'fail': 1, 'insufficient_evidence': 2}[report['status']]


if __name__ == '__main__':
    raise SystemExit(main())
