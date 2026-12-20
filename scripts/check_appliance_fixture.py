#!/usr/bin/env python3
"""Summarize five-camera synthetic trials and verify pixels within exported clips."""
import argparse
from datetime import datetime, timedelta
import hashlib
import json
import math
from pathlib import Path
import statistics

from verify_recording import compare, decode

CAMERAS = ('synthetic', 'synthetic_hevc', 'synthetic_3', 'synthetic_4', 'synthetic_5')
FIELDS = ('camera_fps', 'process_fps', 'skipped_fps', 'detection_fps')


def finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0


def file_hash(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for part in iter(lambda: stream.read(1024*1024), b''):
            h.update(part)
    return h.hexdigest()


def looping_match(source, clip, fps=15, tolerance=.002):
    """Find join offsets by first-frame bytes/hash, then check the entire clip."""
    if not source['frames'] or not clip['frames'] or not math.isfinite(fps) or fps <= 0:
        raise ValueError('Need nonempty source, clip and positive frame rate')
    first = clip['frames'][0]
    offsets = [i for i, f in enumerate(source['frames'])
               if (f['sha256'], f['bytes']) == (first['sha256'], first['bytes'])]
    candidates = []
    for offset in offsets:
        frames = []
        for i in range(len(clip['frames'])):
            frame = source['frames'][(offset+i) % len(source['frames'])]
            frames.append(dict(frame, pts_s=i/fps, duration_s=1/fps))
        expected = dict(source, frames=frames)
        result = compare(expected, clip, tolerance)
        candidates.append((offset, result))
    passing = [(offset, result) for offset, result in candidates if result['passed']]
    if not candidates:
        return dict(passed=False, reason='First decoded clip frame was absent from the loop source',
                    join_offset_frame=None, candidate_offsets=0, passing_offsets=0,
                    frames=len(clip['frames']), partial=clip.get('partial', False))
    offset, result = (passing[0] if passing else max(candidates, key=lambda item:item[1]['matching_frames']))
    return dict(passed=result['passed'], join_offset_frame=offset, candidate_offsets=len(offsets),
                passing_offsets=len(passing), frames=len(clip['frames']), matching_frames=result['matching_frames'],
                maximum_relative_timestamp_error_s=result['maximum_relative_timestamp_error_s'],
                maximum_frame_duration_error_s=result['maximum_frame_duration_error_s'],
                dimensions_equal=result['dimensions_equal'], partial=clip.get('partial', False))


def summarize_samples(raw):
    samples = raw.get('samples', [])
    if not isinstance(samples, list) or not samples:
        raise ValueError('Missing samples')
    cameras = []
    complete = True
    inference = []
    for index, camera in enumerate(CAMERAS, 1):
        rows = []
        for sample in samples:
            row = sample.get('camera') if index == 1 else sample.get('other_cameras', {}).get(camera)
            if not isinstance(row, dict) or not all(finite(row.get(f)) for f in FIELDS):
                complete = False
                continue
            rows.append(row)
        stats = {field: dict(min=min((r[field] for r in rows), default=None),
                             max=max((r[field] for r in rows), default=None),
                             median=statistics.median([r[field] for r in rows]) if rows else None)
                 for field in FIELDS}
        cameras.append(dict(camera=f'camera_{index}', complete_samples=len(rows), fields=stats))
    for sample in samples:
        detectors = sample.get('detectors')
        if not isinstance(detectors, dict) or not detectors:
            complete = False
            continue
        for row in detectors.values():
            value = row.get('inference_speed') if isinstance(row, dict) else None
            if not finite(value) or value == 0:
                complete = False
            else:
                inference.append(value)
    complete = complete and raw.get('sample_count') == len(samples) and raw.get('capture_complete') is True
    return dict(complete=complete, samples=len(samples), cameras=cameras,
                median_detector_inference_ms=statistics.median(inference) if inference else None,
                inference_samples=len(inference),
                minimum_process_fps=min((r['fields']['process_fps']['min'] for r in cameras
                                         if r['fields']['process_fps']['min'] is not None),default=None),
                maximum_skipped_fps=max((r['fields']['skipped_fps']['max'] for r in cameras
                                         if r['fields']['skipped_fps']['max'] is not None),default=None))


def telemetry(root, raw):
    phase_path = root/'synthetic-frigate-phase-result.json'
    phase = json.loads(phase_path.read_text()) if phase_path.is_file() else {}
    start = datetime.fromisoformat(raw['utc'])
    if start.tzinfo is None:
        raise ValueError('Trial UTC timestamp needs a timezone')
    cpu = []
    monitor = root/'phase-monitor.jsonl'
    if monitor.is_file():
        for line in monitor.read_text().splitlines():
            row = json.loads(line)
            if row.get('phase') != 'synthetic-frigate':
                continue
            stamp = datetime.fromisoformat(row['utc'])
            if stamp < start-timedelta(seconds=1):
                continue
            if finite(row.get('cpu_C')):
                cpu.append(row['cpu_C'])
    elapsed = phase.get('elapsed_seconds')
    return dict(elapsed_seconds=elapsed if finite(elapsed) else None,
                phase_passed=phase.get('returncode') == 0 and phase.get('reason') is None,
                cpu_samples=len(cpu), maximum_cpu_c=max(cpu) if cpu else None,
                gpu_temperature_c=None,
                temperature_scope='CPU samples from this synthetic run. This harness does not log GPU temperature.')


def check(root, limit=1800, tolerance=.002):
    root = Path(root)
    raw = json.loads((root/'smoke/results.json').read_text())
    if raw.get('synthetic_only') is not True or raw.get('camera_count') != 5:
        raise ValueError('Only the synthetic five-camera fixture is supported')
    if set(raw.get('camera_inputs', {})) != set(CAMERAS):
        raise ValueError('Unexpected fixture camera set')
    if raw.get('decode') not in ('software', 'vaapi') or raw.get('detector_device') not in ('CPU', 'GPU'):
        raise ValueError('Unknown fixture processing mode')
    source = decode(root/'synthetic-high.mp4', limit)
    if len(source['frames']) != 90 or source.get('partial'):
        raise ValueError('Expected complete six-second 15FPS synthetic source')
    if any(abs((f['pts_s']-source['frames'][0]['pts_s'])-i/15) > tolerance
           or abs(f['duration_s']-1/15) > tolerance for i,f in enumerate(source['frames'])):
        raise ValueError('Synthetic source frame timing differs from 15FPS')
    summary = summarize_samples(raw)
    # Keep startup visible. Report the subsequent window separately for diagnosis.
    if len(raw['samples']) > 3:
        later = raw['samples'][3:]
        steady = summarize_samples(dict(raw, samples=later, sample_count=len(later)))
        summary['after_first_three_polls'] = {k: steady[k] for k in (
            'samples', 'minimum_process_fps', 'maximum_skipped_fps', 'complete')}
    timing = telemetry(root, raw)
    clips, cache = [], {}
    for index, camera in enumerate(CAMERAS, 1):
        filename = 'manual-event-smoke.mp4' if index == 1 else camera+'-event-smoke.mp4'
        path = root/'smoke/media'/filename
        try:
            checksum = file_hash(path)
            duplicate = checksum in cache
            if not duplicate:
                cache[checksum] = decode(path, limit)
            clip = cache[checksum]
            result = looping_match(source, clip, tolerance=tolerance)
            clips.append(dict(camera=f'camera_{index}', sha256=checksum, reused_decode=duplicate, **result))
        except (OSError, ValueError):
            clips.append(dict(camera=f'camera_{index}', passed=False,
                              reason='Clip missing, invalid or could not be decoded completely'))
    errors = raw.get('decoder_errors', {})
    decoder_healthy = all(finite(errors.get(k)) and errors[k] == 0
                          for k in ('crashes', 'surface_sync_errors', 'read_errors'))
    checks = dict(driver_complete=raw.get('complete') is True, samples_complete=summary['complete'],
                  all_clips_match=all(c['passed'] for c in clips), decoder_healthy=decoder_healthy,
                  phase_passed=timing['phase_passed'], temperature_evidence=timing['cpu_samples']>0)
    return dict(passed=all(checks.values()), synthetic_only=True, checks=checks,
                scope='Pixels, frame order and relative timing within five exported event clips from their join points. Does not establish continuous archive completeness, frames before joining, audio preservation, recognition quality or detection of all events.',
                decoder=raw['decode'], detector_device=raw['detector_device'], cpu_quota_cores=raw.get('cpu_quota_cores'),
                camera_count=5, processing=summary, telemetry=timing, source_frames=90,
                unique_clip_decodes=len(cache), clips=clips,
                skipped_scope='skipped_fps values are sampled rates. They cannot be summed into a dropped-frame count.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--max-frames', type=int, default=1800)
    parser.add_argument('--timing-tolerance', type=float, default=.002)
    args = parser.parse_args()
    try:
        result = check(args.root, args.max_frames, args.timing_tolerance)
    except (OSError, ValueError, KeyError) as error:
        parser.error(f'Invalid or incomplete synthetic evidence ({type(error).__name__})')
    payload = json.dumps(result, indent=2, allow_nan=False)+'\n'
    if args.output:
        args.output.write_text(payload)
    print(payload, end='')
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
