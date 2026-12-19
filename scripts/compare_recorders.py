#!/usr/bin/env python3
"""Rank vendor recorder and disk packages for continuous CCTV retention."""
import argparse
from collections import Counter
import csv
from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation
from fractions import Fraction
import json
from pathlib import Path

from plan_site import Site, plan

COLUMNS = ('sku', 'channels', 'incoming_mbps', 'recording_mbps', 'bays',
           'disk_tb', 'recorder_inr', 'disk_inr')


@dataclass(frozen=True)
class Recorder:
    sku: str
    channels: int
    incoming_mbps: Fraction
    recording_mbps: Fraction
    bays: int
    disk_tb: Fraction
    recorder_inr: Decimal
    disk_inr: Decimal


def number(text, integer=False, price=False):
    value = Decimal(text)
    if not value.is_finite() or value < 0 or (not price and value == 0):
        raise ValueError('values must be finite and positive, prices may be zero')
    if integer:
        if value != value.to_integral_value():
            raise ValueError('channels and bays must be whole numbers')
        return int(value)
    return value if price else Fraction(value)


def load_vendor_csv(path):
    accepted, excluded = [], []
    with Path(path).open(newline='', encoding='utf-8-sig') as source:
        reader = csv.DictReader(source)
        if set(reader.fieldnames or ()) != set(COLUMNS) or len(reader.fieldnames) != len(COLUMNS):
            raise ValueError('CSV columns must be ' + ', '.join(COLUMNS))
        for line, row in enumerate(reader, 2):
            sku = (row.get('sku') or '').strip()
            try:
                if None in row or any(row.get(field) is None for field in COLUMNS):
                    raise ValueError('row has the wrong number of fields')
                if not sku or len(sku) > 120 or any(ord(char) < 32 for char in sku):
                    raise ValueError('SKU must contain 1 to 120 printable characters')
                if not row['recorder_inr'].strip() or not row['disk_inr'].strip():
                    raise ValueError('unpriced option excluded')
                accepted.append(Recorder(sku, **{
                    key: number(row[key], integer=key in {'channels', 'bays'},
                                price=key in {'recorder_inr', 'disk_inr'})
                    for key in COLUMNS if key != 'sku'}))
            except (ValueError, InvalidOperation, TypeError) as error:
                excluded.append({'row': line, 'sku': sku, 'reason': str(error)})
    return accepted, excluded


def ceil_fraction(value):
    return -(-value.numerator // value.denominator)


def compare(recorder, cameras, per_camera_tb, peak_mbps):
    """Exact integer package allocation using identical recorder/disk models.

    Dynamic programming considers every occupancy up to the per-unit limit.
    Its objective is (total money, recorder count, disk count), in that order.
    """
    per_camera = Fraction(format(per_camera_tb, '.15g'))
    peak = Fraction(str(peak_mbps))
    limits = {
        'channels': recorder.channels,
        'incoming bandwidth': int(recorder.incoming_mbps // peak),
        'recording bandwidth': int(recorder.recording_mbps // peak),
        'storage': int(recorder.bays * recorder.disk_tb // per_camera),
    }
    usable = min(limits.values())
    common = {'sku': recorder.sku, 'specification': {
                  'channels': recorder.channels, 'incoming_mbps': float(recorder.incoming_mbps),
                  'recording_mbps': float(recorder.recording_mbps), 'bays': recorder.bays,
                  'disk_tb': float(recorder.disk_tb)}, 'limits_cameras_per_unit': limits,
              'bottlenecks': [key for key, value in limits.items() if value == usable],
              'usable_cameras_per_unit': usable}
    if usable < 1:
        return dict(common, status='infeasible', reason='one camera exceeds at least one usable recorder limit')
    options = [(count, ceil_fraction(count * per_camera / recorder.disk_tb))
               for count in range(1, min(usable, cameras) + 1)]
    best = [(Decimal(0), 0, 0)] + [None] * cameras
    previous = [None] * (cameras + 1)
    for count in range(1, cameras + 1):
        for occupancy, disks in options:
            if occupancy > count:
                break
            prior = best[count - occupancy]
            candidate = (prior[0] + recorder.recorder_inr + disks * recorder.disk_inr,
                         prior[1] + 1, prior[2] + disks)
            if best[count] is None or candidate < best[count]:
                best[count], previous[count] = candidate, (occupancy, disks)
    groups = Counter()
    remaining = cameras
    while remaining:
        occupancy, disks = previous[remaining]
        groups[(occupancy, disks)] += 1
        remaining -= occupancy
    cost, units, disks = best[cameras]
    assignments = [{'units': quantity, 'cameras_each': occupancy, 'disks_each': disk_count,
                    'peak_mbps_each': float(occupancy * peak),
                    'required_capacity_tb_each': float(occupancy * per_camera),
                    'installed_capacity_tb_each': float(disk_count * recorder.disk_tb)}
                   for (occupancy, disk_count), quantity in sorted(groups.items(), reverse=True)]
    return dict(common, status='priced', units=units, disks=disks, assignments=assignments,
                recorder_inr=str(recorder.recorder_inr), disk_inr=str(recorder.disk_inr),
                recorder_total_inr=str(units * recorder.recorder_inr),
                disk_total_inr=str(disks * recorder.disk_inr), total_inr=str(cost),
                installed_capacity_tb=float(disks * recorder.disk_tb),
                spare_usable_camera_slots=units * usable - cameras)


def rank(path, site):
    # Continuous recorder storage is centralised in plan_site.
    shared = plan(site)
    if site.retention_days <= 0 or not site.reuse_nvr or site.event_days != 0:
        raise ValueError('comparison requires positive continuous NVR retention without edge events')
    per_camera = shared['nvr_capacity_tb'] / site.cameras
    peak = site.peak_mbps if site.peak_mbps is not None else site.bitrate_mbps
    vendors, excluded = load_vendor_csv(path)
    options = [compare(recorder, site.cameras, per_camera, peak) for recorder in vendors]
    priced = sorted((item for item in options if item['status'] == 'priced'),
                    key=lambda item: (Decimal(item['total_inr']), item['units'], item['disks'], item['sku']))
    return {'site': asdict(site), 'required_capacity_tb': shared['nvr_capacity_tb'],
            'average_recording_mbps': shared['recording_mbps'],
            'peak_recording_mbps': shared['peak_recording_mbps'],
            'assumptions': [
                'Prices are supplied vendor inputs. No market price or hardware compatibility is inferred.',
                'Each package uses one recorder model and one compatible disk size. Cameras have equal average and peak bitrates.',
                'Storage is per-recorder continuous video, decimal TB, without RAID, mirroring or shared storage.',
                'Free-space allowance is included in required capacity. Audio, exports, database and filesystem overhead require extra capacity.',
                'Peak Mbps must include protocol overhead. Incoming and recording Mbps must already exclude unavailable bandwidth.',
                'Only whole recorders and disks are priced. Cameras, compute nodes, PoE, networking, UPS, installation, tax and support are excluded unless already in supplied unit prices.',
                'The cheapest assignment is conditional on these inputs. Confirm codec, resolution, write speed, concurrent playback, disk support and actual supplier terms.',
            ] + ([] if site.peak_mbps is not None else ['Peak defaults to average. Measure busy scenes before purchasing.']),
            'ranked': priced,
            'infeasible': [item for item in options if item['status'] != 'priced'],
            'excluded': excluded}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv', type=Path)
    parser.add_argument('--cameras', type=int, required=True)
    parser.add_argument('--bitrate-mbps', type=float, default=2)
    parser.add_argument('--peak-mbps', type=float)
    parser.add_argument('--retention-days', type=float, default=14)
    parser.add_argument('--free-fraction', type=float, default=.2)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    try:
        report = rank(args.csv, Site(cameras=args.cameras, bitrate_mbps=args.bitrate_mbps,
                                    peak_mbps=args.peak_mbps, retention_days=args.retention_days,
                                    free_fraction=args.free_fraction, reuse_nvr=True, compute_inr=0))
    except (ValueError, OSError, InvalidOperation) as error:
        parser.error(str(error))
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(f"Required video capacity {report['required_capacity_tb']:.3f} decimal TB")
        for index, option in enumerate(report['ranked'], 1):
            print(f"{index}. {option['sku']} — INR {option['total_inr']}, {option['units']} recorders, {option['disks']} disks, limiting inputs {', '.join(option['bottlenecks'])}")
            for group in option['assignments']:
                print(f"   {group['units']} units × {group['cameras_each']} cameras / {group['disks_each']} disks, {group['required_capacity_tb_each']:.3f} TB required per unit, {group['installed_capacity_tb_each']:.3f} TB installed")
        for category in ('infeasible', 'excluded'):
            for item in report[category]:
                print(f"{category} — {item['sku']}, {item['reason']}")
        for assumption in report['assumptions']:
            print(assumption)
    return 0 if report['ranked'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
