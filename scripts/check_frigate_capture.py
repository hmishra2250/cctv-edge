#!/usr/bin/env python3
"""Evaluate timestamped Frigate stats JSONL locally, without opening connections."""
import argparse
import datetime as dt
import json
import math
from pathlib import Path


FIELDS = ('camera_fps', 'process_fps', 'skipped_fps', 'detection_fps')


def number(value):
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and 0 <= value < 1e12 and math.isfinite(value))


def load_capture(path):
    samples = []
    with Path(path).open(encoding='utf-8') as source:
        for index, line in enumerate(source, 1):
            if not line.strip():
                continue
            try:
                sample = json.loads(line)
                stamp = dt.datetime.fromisoformat(sample['captured_at'].replace('Z', '+00:00'))
                if stamp.tzinfo is None or stamp.utcoffset() is None:
                    raise ValueError()
                stats = sample['stats']
                if not isinstance(stats, dict) or not isinstance(stats.get('cameras'), dict):
                    raise ValueError()
            except (ValueError, TypeError, KeyError, AttributeError):
                raise ValueError(f'Invalid capture envelope at line {index}') from None
            samples.append((stamp.timestamp(), stats))
    return samples


def evaluate(samples, expected, *, min_samples=12, min_seconds=300, max_gap=60,
             min_ratio=0.9, max_skipped_fps=0, require_detector=False):
    """Fail observed threshold breaches, or require sufficient valid evidence to pass."""
    if (not expected or any(not number(v) or v == 0 for v in expected.values())
            or isinstance(min_samples, bool) or not isinstance(min_samples, int) or min_samples < 2
            or not number(min_seconds) or min_seconds == 0
            or not number(max_gap) or max_gap == 0
            or not number(min_ratio) or not 0 < min_ratio <= 1
            or not number(max_skipped_fps)):
        raise ValueError('Invalid acceptance policy')
    failures, gaps = [], []
    stamps = [s[0] for s in samples]
    intervals = [b - a for a, b in zip(stamps, stamps[1:])]
    ordered = all(gap > 0 for gap in intervals)
    duration = stamps[-1] - stamps[0] if len(stamps) > 1 and ordered else 0
    if len(samples) < min_samples:
        gaps.append('too_few_samples')
    if not ordered:
        gaps.append('timestamps_not_strictly_increasing')
    if duration < min_seconds:
        gaps.append('capture_too_short')
    if intervals and max(intervals) > max_gap:
        gaps.append('sample_gap_too_large')
    cameras = {}
    for name, target in expected.items():
        rows = []
        missing, invalid, below_camera, below_process, skipped = [], [], [], [], []
        active = []
        for index, (_, stats) in enumerate(samples, 1):
            if name not in stats['cameras']:
                missing.append(index)
                continue
            row = stats['cameras'][name]
            if not isinstance(row, dict):
                invalid.append(index)
                continue
            if any(not number(row.get(field)) for field in FIELDS):
                invalid.append(index)
            # Retain valid evidence even when another metric is missing.
            if number(row.get('camera_fps')) and row['camera_fps'] < target * min_ratio:
                below_camera.append(index)
            if number(row.get('process_fps')) and row['process_fps'] < target * min_ratio:
                below_process.append(index)
            if number(row.get('skipped_fps')) and row['skipped_fps'] > max_skipped_fps:
                skipped.append(index)
            if number(row.get('detection_fps')) and row['detection_fps'] > 0:
                detectors = stats.get('detectors', {})
                if isinstance(detectors, dict) and any(
                    isinstance(d, dict) and number(d.get('inference_speed')) and d['inference_speed'] > 0
                    for d in detectors.values()
                ):
                    active.append(index)
            rows.append(row)
        breaches = {'missing_feed': missing, 'camera_fps_below_target': below_camera,
                    'process_fps_below_target': below_process, 'skipped_fps_above_limit': skipped}
        for issue, indices in breaches.items():
            if indices:
                failures.append({'camera': name, 'issue': issue, 'samples': indices})
        if invalid:
            gaps.append({'camera': name, 'issue': 'missing_or_invalid_metrics', 'samples': invalid})
        if require_detector and not active:
            gaps.append({'camera': name, 'issue': 'no_detector_activity_observed'})
        cameras[name] = {
            'target_fps': target,
            'min_camera_fps': min((r['camera_fps'] for r in rows if number(r.get('camera_fps'))), default=None),
            'min_process_fps': min((r['process_fps'] for r in rows if number(r.get('process_fps'))), default=None),
            'max_skipped_fps': max((r['skipped_fps'] for r in rows if number(r.get('skipped_fps'))), default=None),
            'detector_activity': 'observed' if active else 'unobserved',
            'detector_activity_samples': active,
        }
    return {'status': 'fail' if failures else 'insufficient_evidence' if gaps else 'pass',
            'samples': len(samples), 'duration_seconds': duration,
            'policy': {'min_samples': min_samples, 'min_seconds': min_seconds, 'max_gap': max_gap,
                       'min_ratio': min_ratio, 'max_skipped_fps': max_skipped_fps,
                       'require_detector': require_detector},
            'cameras': cameras, 'failures': failures, 'evidence_gaps': gaps}


def camera_target(text):
    try:
        name, fps = text.rsplit('=', 1)
        target = float(fps)
        if not name.strip() or not number(target) or target == 0:
            raise ValueError()
        return name, target
    except ValueError:
        raise argparse.ArgumentTypeError('Use camera_name=positive_target_fps') from None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', help='JSONL with captured_at and stats per line')
    parser.add_argument('--camera', action='append', type=camera_target, required=True,
                        help='Expected camera_name=target_fps, repeated for every feed')
    parser.add_argument('--min-samples', type=int, default=12)
    parser.add_argument('--min-seconds', type=float, default=300)
    parser.add_argument('--max-gap', type=float, default=60)
    parser.add_argument('--min-ratio', type=float, default=0.9)
    parser.add_argument('--max-skipped-fps', type=float, default=0)
    parser.add_argument('--require-detector', action='store_true',
                        help='Require observed detection requests and detector timings for each camera')
    args = parser.parse_args()
    try:
        if len(dict(args.camera)) != len(args.camera):
            raise ValueError('Expected camera names must be unique')
        report = evaluate(load_capture(args.capture), dict(args.camera), min_samples=args.min_samples,
                          min_seconds=args.min_seconds, max_gap=args.max_gap, min_ratio=args.min_ratio,
                          max_skipped_fps=args.max_skipped_fps, require_detector=args.require_detector)
    except (OSError, UnicodeError, ValueError, OverflowError):
        # Never echo a raw stats payload or filesystem error containing capture details.
        report = {'status': 'insufficient_evidence', 'error': 'Invalid capture or acceptance policy'}
    print(json.dumps(report, indent=2, allow_nan=False))
    return {'pass': 0, 'fail': 1, 'insufficient_evidence': 2}[report['status']]


if __name__ == '__main__':
    raise SystemExit(main())
