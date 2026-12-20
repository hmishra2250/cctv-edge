#!/usr/bin/env python3
"""Offline preview of dark, bright or unchanged periods in a completed clip."""
import argparse
import json
import math
from pathlib import Path
import subprocess

from audit_recordings import FORMATS, audit

WIDTH, HEIGHT, HZ = 96, 54, 2
FRAME = WIDTH * HEIGHT


def review(data, seconds):
    """Compare small grayscale frames. Return possible problems for playback."""
    if not data or len(data) % FRAME:
        raise ValueError("No complete sequence of decoded frames")
    if not math.isfinite(seconds) or seconds < 1:
        raise ValueError("Require at least one second")
    count = len(data) // FRAME
    runs, active = [], {}
    previous = None
    for index in range(count+1):
        current = {}
        if index < count:
            frame = data[index*FRAME:(index+1)*FRAME]
            # These thresholds are screening heuristics, not learned classifiers.
            mean = sum(frame)/FRAME
            if mean <= 12:
                current["very_dark"] = index
            if mean >= 243:
                current["very_bright"] = index
            if previous is not None and sum(abs(x-y) for x,y in zip(frame, previous)) <= FRAME:
                current["little_change"] = index - 1
            previous = frame
        for kind in active.keys() - current.keys():
            start = active.pop(kind)
            if index - start >= seconds * HZ:
                runs.append(dict(reason=kind, start_s=start/HZ, end_s=index/HZ))
        for kind, first in current.items():
            active.setdefault(kind, first)
    return dict(samples=count, hz=HZ, minimum_seconds=seconds, intervals=sorted(runs, key=lambda r: (r["start_s"], r["reason"])),
                requires_review=True, caveat="Quiet scenes, normal darkness and intentional lighting can trigger these checks. No proof of tampering.")


def inspect(path, seconds, limit):
    if not 1 <= limit <= 600:
        raise ValueError("Sample length must be 1 to 600 seconds")
    info = audit([path])
    try:
        proc = subprocess.run([
            'ffmpeg', '-nostdin', '-v', 'error', '-xerror', '-protocol_whitelist', 'file',
            '-format_whitelist', FORMATS, '-threads', '1', '-filter_threads', '1',
            '-i', str(Path(path).expanduser().resolve(strict=True)), '-map', '0:v:0', '-an',
            '-vf', f'fps={HZ},scale={WIDTH}:{HEIGHT}:flags=area,format=gray',
            '-frames:v', str(limit * HZ), '-threads', '1', '-f', 'rawvideo', '-'],
            check=True, capture_output=True, timeout=90)
    except (OSError, subprocess.SubprocessError):
        raise ValueError("Offline video decode failed or timed out") from None
    report = review(proc.stdout, seconds)
    report['source_duration_s'] = info['total_sample_seconds']
    report['scan_limit_s'] = limit
    report['partial'] = report['samples']/HZ + 1/HZ < report['source_duration_s']
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('file')
    parser.add_argument('--seconds', type=float, default=5)
    parser.add_argument('--limit', type=int, default=120)
    args = parser.parse_args()
    try:
        print(json.dumps(inspect(args.file, args.seconds, args.limit), indent=2))
    except ValueError as error:
        parser.error(str(error))
