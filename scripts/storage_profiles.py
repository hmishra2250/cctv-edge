#!/usr/bin/env python3
"""Estimate mixed-camera retention, separate disk pools and recorder writes."""
from __future__ import annotations

import argparse
import csv
from dataclasses import asdict, dataclass, fields
import json
import math
from pathlib import Path

from plan_site import Site, plan


@dataclass(frozen=True)
class Profile:
    name: str
    pool: str
    cameras: int
    video_mbps: float
    audio_kbps: float = 0
    peak_video_mbps: float | None = None
    substream_mbps: float = 0
    hours_per_day: float = 24
    base_days: float = 7
    base_fraction: float = 1
    event_days: float = 30
    event_fraction: float = .05
    write_mode: str = 'continuous'


COLUMNS = tuple(field.name for field in fields(Profile))


def number(name, value, maximum=None):
    if (isinstance(value, bool) or not isinstance(value, (int, float))
            or not math.isfinite(value) or value < 0
            or (maximum is not None and value > maximum)):
        raise ValueError(f'{name} must be finite, nonnegative and within its allowed range')


def label(name, value):
    if not isinstance(value, str) or not value.strip() or len(value) > 120 or any(ord(c) < 32 for c in value):
        raise ValueError(f'{name} must contain 1 to 120 printable characters')


def load_profiles(path):
    result = []
    with Path(path).open(newline='', encoding='utf-8-sig') as handle:
        reader = csv.DictReader(handle)
        if len(reader.fieldnames or []) != len(COLUMNS) or set(reader.fieldnames or []) != set(COLUMNS):
            raise ValueError('CSV columns must be ' + ', '.join(COLUMNS))
        for line, row in enumerate(reader, 2):
            try:
                if None in row or any(value is None for value in row.values()):
                    raise ValueError('row has the wrong number of fields')
                values = {}
                for key, value in row.items():
                    value = value.strip()
                    if key in ('name', 'pool', 'write_mode'):
                        values[key] = value
                    elif key == 'cameras':
                        values[key] = int(value)
                    elif key == 'peak_video_mbps' and not value:
                        values[key] = None
                    else:
                        values[key] = float(value)
                result.append(Profile(**values))
            except (ValueError, TypeError) as error:
                raise ValueError(f'CSV row {line}: {error}') from error
    if not result:
        raise ValueError('At least one profile is required')
    return result


def estimate(profiles, *, reserve_fraction=.2, overhead_fraction=.05, existing=None, ingress_limit_mbps=None):
    """Use the existing planner's union of base/event retention within each row.

    Each row is a distinct physical copy. Repeated cameras in separate pools are
    intentional duplicates, as when an NVR records and edge exports events.
    """
    profiles = list(profiles)
    if not profiles:
        raise ValueError('At least one profile is required')
    number('reserve_fraction', reserve_fraction, 1)
    if reserve_fraction == 1:
        raise ValueError('reserve_fraction must be below 1')
    number('overhead_fraction', overhead_fraction)
    existing = {} if existing is None else dict(existing)
    for pool, tb in existing.items():
        label('pool', pool)
        number('existing capacity', tb)
    if ingress_limit_mbps is not None:
        number('ingress_limit_mbps', ingress_limit_mbps)
    rows, pools, names = [], {}, set()
    for profile in profiles:
        label('name', profile.name)
        label('pool', profile.pool)
        if profile.name in names:
            raise ValueError('Profile names must be unique')
        names.add(profile.name)
        for key in ('video_mbps', 'audio_kbps', 'substream_mbps'):
            number(key, getattr(profile, key))
        number('hours_per_day', profile.hours_per_day, 24)
        if profile.hours_per_day == 0:
            raise ValueError('hours_per_day must be positive')
        peak = profile.video_mbps if profile.peak_video_mbps is None else profile.peak_video_mbps
        number('peak_video_mbps', peak)
        if peak < profile.video_mbps:
            raise ValueError('peak_video_mbps must cover average video bitrate')
        if profile.write_mode not in ('continuous', 'selected'):
            raise ValueError('write_mode must be continuous or selected')
        if profile.video_mbps == 0:
            raise ValueError('video_mbps must be positive')
        average = profile.video_mbps + profile.audio_kbps / 1000
        # Shared retention implementation also validates counts, fractions and horizons.
        retained = plan(Site(cameras=profile.cameras, bitrate_mbps=average,
                             retention_days=profile.base_days, mode='motion',
                             duty_factor=profile.base_fraction, event_days=profile.event_days,
                             event_duty_factor=profile.event_fraction, free_fraction=0,
                             compute_inr=0))['edge_video_raw_tb'] * profile.hours_per_day / 24
        daily = profile.cameras * average * .0108 * profile.hours_per_day / 24
        active_base = profile.base_fraction if profile.base_days > 0 else 0
        active_events = profile.event_fraction if profile.event_days > 0 else 0
        selected_fraction = max(active_base, active_events)
        # A zero-retention profile is disabled even in continuous write mode.
        write_fraction = (1 if selected_fraction > 0 else 0) if profile.write_mode == 'continuous' else selected_fraction
        writes = daily * write_fraction * 365 * (1 + overhead_fraction)
        raw = retained * (1 + overhead_fraction)
        capacity = raw / (1 - reserve_fraction)
        peak_ingress = profile.cameras * (peak + profile.audio_kbps / 1000 + profile.substream_mbps)
        row = dict(inputs=asdict(profile), retained_media_tb=retained,
                   raw_with_overhead_tb=raw, capacity_tb=capacity,
                   recorder_writes_tb_per_year=writes, peak_ingress_mbps=peak_ingress)
        rows.append(row)
        pool = pools.setdefault(profile.pool, dict(raw_with_overhead_tb=0., capacity_tb=0., recorder_writes_tb_per_year=0.))
        for key in tuple(pool):
            pool[key] += row[key]
    unknown = set(existing) - set(pools)
    if unknown:
        raise ValueError('Existing capacity supplied for unknown pool: ' + ', '.join(sorted(unknown)))
    for name, pool in pools.items():
        pool['existing_capacity_tb'] = existing.get(name)
        pool['additional_capacity_tb'] = max(pool['capacity_tb'] - existing.get(name, 0), 0)
    ingress = sum(row['peak_ingress_mbps'] for row in rows)
    warnings = [
        'Planning estimates require measured day/night and busy-scene bitrate and event fractions.',
        'Each row is a separate recording copy. Repeated sources can duplicate storage and ingress.',
        'Writes describe the recorder destination, excluding camera SD writes, detector cache and other processes.',
        'Selected writes assume only retained intervals reach disk. Continuous segment spooling needs continuous mode.',
        'Schedules cover both base footage and events. They do not reduce simultaneous peak ingress.',
        'Overhead is an allowance. Add explicit capacity for exports, databases, snapshots and redundancy.',
        'Disk capacities use decimal TB after any RAID/parity allocation, before the free-space reserve.',
        'Choose compatible whole drives and check per-drive workload and bay, power and controller limits.',
    ]
    if any(profile.peak_video_mbps is None for profile in profiles):
        warnings.append('Some peak video rates default to their averages. Verify burst limits before selecting equipment.')
    if any(pool['existing_capacity_tb'] is None for pool in pools.values()):
        warnings.append('Unknown existing disk allocations are treated as zero for additional capacity.')
    return dict(profiles=rows, pools=pools, totals=dict(
        recording_channel_copies=sum(p.cameras for p in profiles),
        capacity_tb=sum(p['capacity_tb'] for p in pools.values()),
        additional_capacity_tb=sum(p['additional_capacity_tb'] for p in pools.values()),
        recorder_writes_tb_per_year=sum(p['recorder_writes_tb_per_year'] for p in pools.values()),
        peak_ingress_mbps=ingress),
        ingress_limit_mbps=ingress_limit_mbps,
        within_ingress_limit=None if ingress_limit_mbps is None else ingress <= ingress_limit_mbps,
        reserve_fraction=reserve_fraction, overhead_fraction=overhead_fraction, warnings=warnings)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv', type=Path)
    parser.add_argument('--reserve-fraction', type=float, default=.2)
    parser.add_argument('--overhead-fraction', type=float, default=.05)
    parser.add_argument('--existing', action='append', default=[], metavar='POOL=TB')
    parser.add_argument('--ingress-limit-mbps', type=float)
    args = parser.parse_args(argv)
    try:
        existing = {}
        for item in args.existing:
            pool, value = item.rsplit('=', 1)
            if pool in existing:
                raise ValueError('Existing pool specified twice')
            existing[pool] = float(value)
        result = estimate(load_profiles(args.csv), reserve_fraction=args.reserve_fraction,
                          overhead_fraction=args.overhead_fraction, existing=existing,
                          ingress_limit_mbps=args.ingress_limit_mbps)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
