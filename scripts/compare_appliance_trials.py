#!/usr/bin/env python3
"""Compare repeated physical appliance replays, rechecking each original evidence bundle."""
import argparse
import json
import math
from pathlib import Path
import statistics

from qualify_appliance import load_capture, number, qualify, read_json


def timings(rows):
    # One active detector per sample. Multiple pooled or idle detectors can hide a slow path.
    speeds = []
    for _, stats in rows:
        if not any(number(c.get('detection_fps')) and c['detection_fps'] > 0 for c in stats['cameras'].values()):
            continue
        detectors = stats.get('detectors')
        if not isinstance(detectors, dict) or len(detectors) != 1:
            raise ValueError('Need a single detector for the paired speed comparison')
        value = next(iter(detectors.values())).get('inference_speed')
        if not number(value) or value <= 0:
            raise ValueError('Missing active detector timing')
        speeds.append(value)
    if len(speeds) < 12:
        raise ValueError('Need at least 12 active detector polls per capture')
    return dict(active_polls=len(speeds), median_ms=statistics.median(speeds),
                p95_ms=sorted(speeds)[math.ceil(.95*len(speeds))-1])


def compare_runs(paths, *, min_gain=5, max_frames=1800):
    if not number(min_gain) or not 0 < min_gain < 100 or not 1 <= max_frames <= 3600:
        raise ValueError('Invalid reduction target or frame budget')
    runs, windows = [], []
    contract = None
    if len(paths) < 3:
        raise ValueError('At least three independent baseline/candidate pairs are required')
    for index, path in enumerate(paths, 1):
        path = Path(path).resolve()
        trial = qualify(path, max_frames=max_frames)
        if trial['status'] != 'pass':
            return dict(status=trial['status'], reason=f'Pair {index} did not pass replay checks',
                        checks=trial['checks'], customer_release_ready=False)
        spec, hashes = read_json(path), trial['evidence_sha256']
        inputs = dict(machine=spec['machine'], accelerator=spec['accelerator'], cameras=spec['cameras'],
                      hardware=hashes[spec['hardware']], labels=hashes[spec['labels']],
                      configs=[hashes[spec[mode]['config']] for mode in ('baseline','candidate')],
                      sources={k:hashes[v['source']] for k,v in spec['recordings'].items()},
                      cpu_limit=spec.get('max_cpu_c',85), gpu_limit=spec.get('max_gpu_c',80))
        if inputs['configs'][0] == inputs['configs'][1]:
            raise ValueError('Baseline and candidate configurations must differ')
        if contract is not None and contract != inputs:
            raise ValueError('Machine, accelerator, clips, labels, configurations or policy changed')
        contract = inputs
        run = {}
        for mode in ('baseline', 'candidate'):
            rows = load_capture(path.parent/spec[mode]['stats'])
            if any(set(stats['cameras']) != set(spec['cameras']) for _, stats in rows):
                raise ValueError('Unexpected camera set')
            windows.append((rows[0][0], rows[-1][0]))
            run[mode] = dict(**timings(rows), stats_sha256=hashes[spec[mode]['stats']])
        run['median_reduction_pct'] = 100*(1-run['candidate']['median_ms']/run['baseline']['median_ms'])
        runs.append(run)
    windows.sort()
    if any(end >= start for (_,end),(start,_) in zip(windows, windows[1:])):
        raise ValueError('Reused or overlapping capture intervals')
    reduction = statistics.median(r['median_reduction_pct'] for r in runs)
    tails = all(r['candidate']['p95_ms'] <= r['baseline']['p95_ms'] for r in runs)
    faster = all(r['median_reduction_pct'] > 0 for r in runs)
    accepted = reduction >= min_gain and tails and faster
    return dict(status='pass' if accepted else 'fail', customer_release_ready=False,
                scope='Repeated replay and sampled detector timings only', contract=contract, pairs=runs,
                median_reduction_pct=reduction, required_reduction_pct=min_gain,
                all_medians_improved=faster, no_p95_regression=tails)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifests', nargs='+', type=Path)
    parser.add_argument('--min-gain', type=float, default=5, help='Required median time reduction in percent')
    parser.add_argument('--max-frames', type=int, default=1800)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    try:
        report = compare_runs(args.manifests, min_gain=args.min_gain, max_frames=args.max_frames)
    except (OSError, TypeError, KeyError, ValueError, AttributeError, OverflowError) as exc:
        report = dict(status='insufficient_evidence', reason=str(exc), customer_release_ready=False)
    value = json.dumps(report, indent=2, allow_nan=False)+'\n'
    if args.output:
        args.output.write_text(value)
    print(value, end='')
    return {'pass':0,'fail':1,'insufficient_evidence':2}[report['status']]


if __name__ == '__main__':
    raise SystemExit(main())
