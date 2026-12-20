#!/usr/bin/env python3
"""Compare complete offline video samples by decoded SHA256 frames and timing."""
import argparse
from difflib import SequenceMatcher
from fractions import Fraction
import json
import math
from pathlib import Path
import re
import statistics
import subprocess

from audit_recordings import FORMATS, audit


def parse_hashes(text):
    """Parse FFmpeg framehash v2 for one video stream, retaining presentation time."""
    timebase, dimensions, frames = None, None, []
    for line in text.splitlines():
        if line.startswith('#tb 0: '):
            timebase = Fraction(line.split(': ', 1)[1])
        elif line.startswith('#dimensions 0: '):
            dimensions = line.split(': ', 1)[1].strip()
        elif line and not line.startswith('#'):
            fields = [v.strip() for v in line.split(',')]
            if len(fields) != 6 or fields[0] != '0' or timebase is None:
                raise ValueError('Unexpected decoded frame report')
            _, _, pts, duration, size, digest = fields
            if not re.fullmatch(r'[0-9a-f]{64}', digest):
                raise ValueError('Missing SHA256 frame digest')
            row = dict(pts_s=float(int(pts)*timebase), duration_s=float(int(duration)*timebase),
                       bytes=int(size), sha256=digest)
            if row['bytes'] < 1 or row['duration_s'] < 0:
                raise ValueError('Invalid decoded frame size or duration')
            frames.append(row)
    if not frames or not dimensions or timebase is None or timebase <= 0:
        raise ValueError('No complete decoded video frame report')
    return dict(dimensions=dimensions, frames=frames, timebase_s=float(timebase))


def timing(frames):
    intervals = [b['pts_s']-a['pts_s'] for a, b in zip(frames, frames[1:])]
    positive = [v for v in intervals if v > 0]
    typical = statistics.median(positive) if positive else None
    return dict(nonincreasing=[i+1 for i, v in enumerate(intervals) if v <= 0],
                median_interval_s=typical,
                long_intervals=[dict(before_frame=i, seconds=v) for i, v in enumerate(intervals)
                                if typical is not None and v > typical*1.5])


def compare(source, recording, tolerance=.002):
    if not math.isfinite(tolerance) or not 0 <= tolerance <= 1:
        raise ValueError('Timing tolerance must be between zero and one second')
    a, b = source['frames'], recording['frames']
    # Byte count disambiguates layouts even if the caller supplies other hashes.
    old = [(f['bytes'], f['sha256']) for f in a]
    new = [(f['bytes'], f['sha256']) for f in b]
    matcher = SequenceMatcher(None, old, new, autojunk=False)
    changes = [dict(kind=tag, source_start=i, source_end=j, recording_start=k, recording_end=l)
               for tag, i, j, k, l in matcher.get_opcodes() if tag != 'equal']
    matched = sum(block.size for block in matcher.get_matching_blocks())
    # Constant container start shifts are allowed. Retiming within the clip is checked.
    offset = b[0]['pts_s']-a[0]['pts_s']
    deviations = [abs((b[j+n]['pts_s']-a[i+n]['pts_s'])-offset)
                  for i, j, count in matcher.get_matching_blocks() for n in range(count)]
    duration_error = max((abs(a[i+n]['duration_s']-b[j+n]['duration_s'])
                          for i, j, count in matcher.get_matching_blocks() for n in range(count)),
                         default=float('inf'))
    first_timing, second_timing = timing(a), timing(b)
    complete = not source.get('partial', False) and not recording.get('partial', False)
    passed = (complete and source['dimensions'] == recording['dimensions'] and old == new
              and max(deviations, default=float('inf')) <= tolerance and duration_error <= tolerance
              and not first_timing['nonincreasing'] and not second_timing['nonincreasing'])
    return dict(passed=passed, complete=complete, source_frames=len(a), recording_frames=len(b),
                matching_frames=matched, source_unmatched=len(a)-matched, recording_unmatched=len(b)-matched,
                dimensions_equal=source['dimensions'] == recording['dimensions'], changes=changes,
                container_start_shift_s=offset, maximum_relative_timestamp_error_s=max(deviations, default=None),
                maximum_frame_duration_error_s=duration_error if math.isfinite(duration_error) else None, tolerance_s=tolerance,
                source_timing=first_timing, recording_timing=second_timing,
                scope='First video stream only, decoded frame pixels, sequence and relative presentation timing. Audio, color metadata, camera capture and events require separate checks.')


def decode(path, limit):
    if type(limit) is not int or not 1 <= limit <= 3600:
        raise ValueError('Frame limit must be between 1 and 3600')
    # audit validates completed, finite, regular offline media before decode.
    audit([path])
    file = Path(path).expanduser().resolve(strict=True)
    before = file.stat()
    try:
        metadata = subprocess.run([
            'ffprobe', '-v', 'error', '-protocol_whitelist', 'file', '-format_whitelist', FORMATS,
            '-select_streams', 'v:0', '-show_entries', 'stream=time_base', '-of', 'json', str(file)],
            capture_output=True, text=True, check=True, timeout=20)
        timebase = json.loads(metadata.stdout)['streams'][0]['time_base']
        if Fraction(timebase) <= 0:
            raise ValueError('Invalid video time base')
        result = subprocess.run([
            'ffmpeg', '-nostdin', '-v', 'error', '-xerror', '-protocol_whitelist', 'file',
            '-format_whitelist', FORMATS, '-threads', '1', '-filter_threads', '1', '-copyts',
            '-i', str(file), '-map', '0:v:0', '-an', '-sn', '-dn',
            '-fps_mode', 'passthrough', '-enc_time_base', timebase, '-frames:v', str(limit+1),
            '-threads', '1', '-f', 'framehash', '-hash', 'sha256', '-'],
            capture_output=True, text=True, check=True, timeout=120)
    except (OSError, subprocess.SubprocessError, KeyError, IndexError, ZeroDivisionError):
        raise ValueError('Offline frame hashing failed or exceeded 120 seconds') from None
    after = file.stat()
    if (before.st_size, before.st_mtime_ns, before.st_ino) != (after.st_size, after.st_mtime_ns, after.st_ino):
        raise ValueError('Sample changed during verification')
    report = parse_hashes(result.stdout)
    report['partial'] = len(report['frames']) > limit
    report['frames'] = report['frames'][:limit]
    return report


def verify(source, recording, limit=1800, tolerance=.002):
    # Validate both before starting the expensive operations.
    if not math.isfinite(tolerance) or not 0 <= tolerance <= 1:
        raise ValueError('Timing tolerance must be between zero and one second')
    audit([source, recording])
    return compare(decode(source, limit), decode(recording, limit), tolerance)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source')
    parser.add_argument('recording')
    parser.add_argument('--max-frames', type=int, default=1800)
    parser.add_argument('--timing-tolerance', type=float, default=.002)
    args = parser.parse_args(argv)
    try:
        report = verify(args.source, args.recording, args.max_frames, args.timing_tolerance)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    print(json.dumps(report, indent=2, allow_nan=False))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
