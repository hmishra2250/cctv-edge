#!/usr/bin/env python3
"""Review completed Frigate event exports using explicit local site rules."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def minute(value):
    if not isinstance(value, str) or len(value) != 5 or value[2] != ':':
        raise ValueError('Hours must use HH:MM')
    hour, mins = int(value[:2]), int(value[3:])
    if not 0 <= hour < 24 or not 0 <= mins < 60:
        raise ValueError('Invalid clock time')
    return hour * 60 + mins


def validate_policy(policy):
    if not isinstance(policy, dict):
        raise ValueError('Policy must be an object')
    allowed = {'timezone', 'open_time', 'close_time', 'open_days', 'restricted_zones', 'labels',
               'cameras', 'min_score', 'dwell_seconds', 'merge_gap_seconds', 'repeat_window_seconds', 'repeat_visits'}
    if set(policy) - allowed:
        raise ValueError('Unknown policy fields')
    p = dict(timezone='Asia/Kolkata', open_time='09:00', close_time='20:00', open_days=list(range(7)),
             restricted_zones=[], labels=['person'], cameras=[], min_score=.6, dwell_seconds=120,
             merge_gap_seconds=10, repeat_window_seconds=900, repeat_visits=3)
    p.update(policy)
    try:
        ZoneInfo(p['timezone'])
    except (ZoneInfoNotFoundError, ValueError, TypeError):
        raise ValueError('timezone must name an installed IANA zone') from None
    minute(p['open_time'])
    minute(p['close_time'])
    if (not isinstance(p['open_days'], list) or any(type(d) is not int or d not in range(7) for d in p['open_days'])
            or len(set(p['open_days'])) != len(p['open_days'])):
        raise ValueError('open_days must contain distinct weekdays from 0 to 6')
    for field in ('restricted_zones', 'labels', 'cameras'):
        if (not isinstance(p[field], list) or any(not isinstance(s, str) or not s.strip() for s in p[field])
                or len(set(p[field])) != len(p[field])):
            raise ValueError(field + ' must contain distinct nonempty strings')
    for field in ('min_score', 'dwell_seconds', 'merge_gap_seconds', 'repeat_window_seconds'):
        if not finite(p[field]) or p[field] < 0:
            raise ValueError(field + ' must be finite and nonnegative')
    if p['min_score'] > 1 or p['dwell_seconds'] <= 0 or p['repeat_window_seconds'] <= 0:
        raise ValueError('Invalid score or time threshold')
    if type(p['repeat_visits']) is not int or p['repeat_visits'] < 2:
        raise ValueError('repeat_visits must be an integer of at least two')
    return p


def is_open(epoch, policy):
    local = datetime.fromtimestamp(epoch, ZoneInfo(policy['timezone']))
    now = local.hour * 60 + local.minute
    start, end = minute(policy['open_time']), minute(policy['close_time'])
    days = policy['open_days']
    if start == end:
        return local.weekday() in days
    if start < end:
        return local.weekday() in days and start <= now < end
    return ((local.weekday() in days and now >= start)
            or ((local.weekday() - 1) % 7 in days and now < end))


def touches_closed(start, end, policy):
    """Check [start,end) at minute boundaries in UTC, including both DST folds."""
    if not is_open(start, policy):
        return True
    point = math.floor(start / 60) * 60 + 60
    # The weekly policy repeats. Nine days also span a DST change of an hour.
    stop = min(end, start + 9 * 86400)
    while point < stop:
        if not is_open(point, policy):
            return True
        point += 60
    return False


def normalize(raw, policy):
    if not isinstance(raw, dict):
        raise ValueError('event must be an object')
    for field in ('id', 'camera', 'label'):
        if not isinstance(raw.get(field), str) or not raw[field].strip():
            raise ValueError('missing ' + field)
    start, end = raw.get('start_time'), raw.get('end_time')
    if end is None:
        return None, 'incomplete'
    if not finite(start) or not finite(end) or start < 0 or end <= start:
        raise ValueError('invalid start/end epoch seconds')
    # Verify both endpoints can be represented before schedule evaluation.
    for stamp in (start, end):
        datetime.fromtimestamp(stamp, timezone.utc)
    if raw.get('false_positive') not in (None, False, 0):
        return None, 'false_positive'
    score = raw.get('top_score')
    if score is None:
        score = raw.get('score')
    if score is None and isinstance(raw.get('data'), dict):
        score = raw['data'].get('score')
    if not finite(score) or not 0 <= score <= 1:
        raise ValueError('missing or invalid detector score')
    if score < policy['min_score']:
        return None, 'below_score'
    if raw['label'] not in policy['labels']:
        return None, 'excluded_label'
    if policy['cameras'] and raw['camera'] not in policy['cameras']:
        return None, 'excluded_camera'
    zones = raw.get('entered_zones', raw.get('zones', []))
    if not isinstance(zones, list) or any(not isinstance(z, str) for z in zones):
        raise ValueError('entered_zones must be a string list')
    return dict(id=raw['id'], camera=raw['camera'], label=raw['label'], start_time=start,
                end_time=end, score=score, entered_zones=sorted(set(zones))), None


def review(events, policy):
    policy = validate_policy(policy)
    if not isinstance(events, list):
        raise ValueError('Input must be a JSON array of completed Frigate events')
    accepted, skipped, seen, conflicts = [], [], {}, set()
    for index, raw in enumerate(events):
        try:
            event, reason = normalize(raw, policy)
            if event is None:
                skipped.append(dict(row=index, reason=reason))
                continue
            if event['id'] in conflicts:
                raise ValueError('conflicting duplicate id')
            old = seen.get(event['id'])
            if old is not None:
                if old != event:
                    accepted.remove(old)
                    conflicts.add(event['id'])
                    raise ValueError('conflicting duplicate id; all rows for this id excluded')
                skipped.append(dict(row=index, reason='duplicate'))
                continue
            seen[event['id']] = event
            accepted.append(event)
        except (ValueError, OverflowError, OSError) as error:
            # An invalid row does not prevent review of the remaining export.
            skipped.append(dict(row=index, reason=str(error)))
    groups = []
    by_key = {}
    for event in sorted(accepted, key=lambda e: (e['camera'], e['label'], e['start_time'], e['id'])):
        key = (event['camera'], event['label'])
        group = by_key.get(key)
        if group is None or event['start_time'] > group['end_time'] + policy['merge_gap_seconds']:
            group = dict(camera=event['camera'], label=event['label'], start_time=event['start_time'],
                         end_time=event['end_time'], events=[])
            groups.append(group)
            by_key[key] = group
        group['events'].append(event)
        group['end_time'] = max(group['end_time'], event['end_time'])
    incidents = []
    history = {}
    for group in sorted(groups, key=lambda g: (g['start_time'], g['camera'], g['label'])):
        rows = group.pop('events')
        # Union event intervals. Tracking gaps never add dwell time.
        coverage, end = 0, -math.inf
        for event in rows:
            coverage += max(0, event['end_time'] - max(end, event['start_time']))
            end = max(end, event['end_time'])
        key = (group['camera'], group['label'])
        visits = history.setdefault(key, [])
        visits[:] = [v for v in visits if group['start_time'] - v['start_time'] <= policy['repeat_window_seconds']]
        visits.append(dict(start_time=group['start_time'], event_ids=[r['id'] for r in rows]))
        triggers = []
        if any(set(r['entered_zones']) & set(policy['restricted_zones'])
               and touches_closed(r['start_time'], r['end_time'], policy) for r in rows):
            triggers.append('after_hours_restricted_zone_review')
        if coverage >= policy['dwell_seconds']:
            triggers.append('long_track_review')
        if len(visits) >= policy['repeat_visits']:
            triggers.append('repeated_activity_review')
        if triggers:
            ids = [r['id'] for r in rows]
            identity = json.dumps([group['camera'], group['label'], ids], ensure_ascii=False)
            incidents.append(dict(**group, incident_id=hashlib.sha256(identity.encode()).hexdigest()[:20],
                                  rules=triggers, event_ids=ids, tracked_seconds=coverage,
                                  entered_zones=sorted({z for r in rows for z in r['entered_zones']}),
                                  local_start=datetime.fromtimestamp(group['start_time'], ZoneInfo(policy['timezone'])).isoformat(),
                                  max_detector_score=max(r['score'] for r in rows),
                                  window_activity_groups=len(visits),
                                  related_event_ids=[i for v in visits for i in v['event_ids']]
                                  if 'repeated_activity_review' in triggers else []))
    return dict(policy=policy, input_rows=len(events), accepted_events=len(accepted), activity_groups=len(groups),
                incidents=incidents, skipped=skipped, requires_human_review=True,
                limitations=[
                    'Detector scores are uncalibrated. These rules do not establish wrongdoing or identity.',
                    'Entered zones have no entry times. After-hours overlap anywhere in a track only creates a review candidate.',
                    'Tracked duration can include stationary or occluded time. It is not zone dwell time.',
                    'Merged tracks may describe different objects. Repeated activity counts groups, not unique people.',
                    'Coverage depends on exported tracks, detector recall, camera availability and recorder clock accuracy.',
                ])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('events', type=Path)
    parser.add_argument('--policy', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    try:
        report = review(json.loads(args.events.read_text()), json.loads(args.policy.read_text()))
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + '\n')
    except (ValueError, OSError, TypeError) as error:
        parser.exit(2, str(error) + '\n')
    print(json.dumps(dict(incidents=len(report['incidents']), skipped=len(report['skipped']))))


if __name__ == '__main__':
    main()
