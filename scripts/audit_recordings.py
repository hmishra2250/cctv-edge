#!/usr/bin/env python3
"""Audit explicitly selected offline media files without reporting their paths."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import stat
import subprocess


EXTENSIONS = {'.mp4', '.m4v', '.mov', '.mkv', '.webm', '.avi', '.ts', '.mts', '.m2ts', '.mpeg', '.mpg'}
FORMATS = 'mov,matroska,webm,avi,mpegts,mpeg'


def probe_file(path, index):
    """Probe only container duration, retaining no tags or ffprobe diagnostics."""
    try:
        result = subprocess.run([
            'ffprobe', '-v', 'error', '-protocol_whitelist', 'file',
            '-format_whitelist', FORMATS, '-show_entries', 'format=duration',
            '-of', 'json', str(path),
        ], capture_output=True, text=True, check=True, timeout=20)
    except FileNotFoundError:
        raise ValueError('ffprobe is required on PATH') from None
    except (subprocess.SubprocessError, OSError):
        raise ValueError(f'Sample {index} could not be probed within the offline media limits') from None
    try:
        duration = float(json.loads(result.stdout)['format']['duration'])
        if not math.isfinite(duration) or duration <= 0:
            raise ValueError
    except (ValueError, KeyError, TypeError):
        raise ValueError(f'Sample {index} has no finite positive container duration') from None
    return duration


def audit(paths, *, cameras=1, hours_per_day=24):
    """Calculate a duration-weighted rate for samples from one camera profile."""
    if type(cameras) is not int or cameras < 1:
        raise ValueError('cameras must be a positive whole number')
    if (isinstance(hours_per_day, bool) or not isinstance(hours_per_day, (int, float))
            or not math.isfinite(hours_per_day) or not 0 < hours_per_day <= 24):
        raise ValueError('hours_per_day must be finite, greater than zero and at most 24')
    paths = list(paths)
    if not paths:
        raise ValueError('Select at least one explicit local media file')
    selected, seen = [], set()
    # Validate all inputs before probing. No directory walking or playlist inputs.
    for index, item in enumerate(paths, 1):
        text = str(item)
        if '://' in text or text.startswith(('file:', 'http:', 'https:', 'rtsp:', 'rtmp:', 'ftp:', 'concat:', 'pipe:', 'udp:', 'tcp:')):
            raise ValueError(f'Sample {index} must be a local filesystem path')
        try:
            path = Path(text).expanduser().resolve(strict=True)
            info = path.stat()
        except (OSError, RuntimeError):
            raise ValueError(f'Sample {index} is not an accessible local media file') from None
        if not stat.S_ISREG(info.st_mode) or path.suffix.lower() not in EXTENSIONS or info.st_size <= 0:
            raise ValueError(f'Sample {index} must be a nonempty supported regular media file')
        identity = (info.st_dev, info.st_ino)
        if identity in seen:
            raise ValueError(f'Sample {index} duplicates an already selected file')
        seen.add(identity)
        selected.append((path, info))
    rows = []
    for index, (path, before) in enumerate(selected, 1):
        duration = probe_file(path, index)
        try:
            after = path.stat()
        except OSError:
            raise ValueError(f'Sample {index} became inaccessible during the probe') from None
        if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns):
            raise ValueError(f'Sample {index} changed during the probe; select a completed recording')
        rows.append(dict(sample=index, bytes=before.st_size, duration_seconds=duration,
                         container_mbps=before.st_size * 8 / duration / 1e6))
    total_bytes = sum(row['bytes'] for row in rows)
    total_seconds = sum(row['duration_seconds'] for row in rows)
    rate = total_bytes * 8 / total_seconds / 1e6
    if not math.isfinite(rate) or rate <= 0:
        raise ValueError('Sample rate is outside the supported numerical range')
    daily_gb = rate * 10.8
    return dict(
        checked_at_utc=datetime.now(timezone.utc).isoformat(),
        samples=rows, sample_count=len(rows), total_bytes=total_bytes,
        total_sample_seconds=total_seconds, duration_weighted_container_mbps=rate,
        min_segment_container_mbps=min(row['container_mbps'] for row in rows),
        max_segment_container_mbps=max(row['container_mbps'] for row in rows),
        per_camera_continuous_24h_gb=daily_gb,
        assumptions=dict(cameras=cameras, hours_per_day=hours_per_day),
        extrapolated_scheduled_site_gb_per_day=daily_gb * cameras * hours_per_day / 24,
        warnings=[
            'File bytes include video, audio, metadata and container overhead. This is not video-only bitrate.',
            'Samples describe one camera profile. Camera count is a supplied extrapolation, not inferred from files.',
            'The range describes whole-segment average rates. It cannot establish instantaneous peaks or network capacity.',
            'Short, synthetic or selected recordings cannot establish representative day/night or busy-scene storage.',
            'The daily projection assumes these rates persist during all supplied recording hours.',
            'Sample durations are summed and may overlap. They do not establish wall-clock coverage, gaps or event duty.',
            'Free-space reserve, redundancy, filesystem allocation, exports and retention policies require separate planning.',
        ])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('files', nargs='+', help='Explicit offline media paths, without directories or playlists')
    parser.add_argument('--cameras', type=int, default=1)
    parser.add_argument('--hours-per-day', type=float, default=24)
    args = parser.parse_args(argv)
    try:
        result = audit(args.files, cameras=args.cameras, hours_per_day=args.hours_per_day)
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
