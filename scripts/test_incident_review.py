import json
from datetime import datetime
from pathlib import Path
import tempfile
import subprocess
import sys
import unittest
from zoneinfo import ZoneInfo

from incident_review import review, validate_policy, is_open, touches_closed


def stamp(local, zone='Asia/Kolkata', fold=0):
    return datetime.fromisoformat(local).replace(tzinfo=ZoneInfo(zone), fold=fold).timestamp()


def event(key='a', start=None, seconds=30, **changes):
    start = stamp('2026-12-20T21:00') if start is None else start
    row = dict(id=key, camera='entrance', label='person', start_time=start,
               end_time=start+seconds, top_score=.9, entered_zones=['stockroom'])
    row.update(changes)
    return row


class IncidentTests(unittest.TestCase):
    def test_rest_event_fields(self):
        raw = event(top_score=None, data={'score': .75}, zones=['stockroom'])
        del raw['entered_zones']
        result = review([raw], {'restricted_zones':['stockroom']})
        self.assertEqual(['after_hours_restricted_zone_review'], result['incidents'][0]['rules'])

    def test_zone_after_hours_without_identity_inference(self):
        result = review([event(face='secret', password='must disappear')], {'restricted_zones':['stockroom']})
        self.assertEqual(['after_hours_restricted_zone_review'], result['incidents'][0]['rules'])
        self.assertTrue(result['requires_human_review'])
        self.assertNotIn('secret', json.dumps(result))
        self.assertNotIn('password', json.dumps(result))

    def test_no_restricted_zone_means_no_after_hours_rule(self):
        self.assertEqual([], review([event()], {})['incidents'])

    def test_closing_boundary_is_exclusive(self):
        p = validate_policy({})
        self.assertFalse(touches_closed(stamp('2026-12-20T19:59'), stamp('2026-12-20T20:00'), p))
        self.assertTrue(touches_closed(stamp('2026-12-20T19:59:59'), stamp('2026-12-20T20:00:01'), p))
        self.assertTrue(touches_closed(stamp('2026-12-20T20:00'), stamp('2026-12-20T20:00:01'), p))

    def test_interval_starting_open_detects_later_closed_period(self):
        result = review([event(start=stamp('2026-12-20T19:59'), seconds=120)],
                        {'restricted_zones':['stockroom'], 'dwell_seconds':300})
        self.assertEqual(['after_hours_restricted_zone_review'], result['incidents'][0]['rules'])

    def test_overnight_uses_opening_weekday(self):
        p = validate_policy(dict(open_time='20:00', close_time='06:00', open_days=[5]))
        self.assertTrue(is_open(stamp('2026-12-20T05:59'), p))  # Saturday shift ends Sunday.
        self.assertFalse(is_open(stamp('2026-12-20T06:00'), p))
        self.assertFalse(is_open(stamp('2026-12-20T21:00'), p))

    def test_dst_repeated_hour(self):
        p = validate_policy(dict(timezone='America/New_York', open_time='01:30', close_time='02:30'))
        # 01:45 EDT to 01:15 EST crosses the closing interval after the clock resets.
        start = stamp('2026-11-01T01:45', 'America/New_York', 0)
        end = stamp('2026-11-01T01:15', 'America/New_York', 1)
        self.assertTrue(is_open(start, p))
        self.assertTrue(touches_closed(start, end, p))

    def test_dst_spring_gap_and_full_day(self):
        p = validate_policy(dict(timezone='America/New_York', open_time='01:00', close_time='04:00'))
        self.assertFalse(touches_closed(stamp('2026-03-08T01:30', 'America/New_York'),
                                       stamp('2026-03-08T03:30', 'America/New_York'), p))
        full = validate_policy(dict(open_time='00:00', close_time='00:00'))
        self.assertFalse(touches_closed(stamp('2026-12-01T00:00'), stamp('2026-12-20T00:00'), full))

    def test_dwell_unions_overlaps_and_excludes_gaps(self):
        start = stamp('2026-12-20T12:00')
        rows = [event('a',start,70), event('b',start+30,60), event('c',start+100,20)]
        result = review(rows, {'dwell_seconds':100})
        self.assertEqual(1, result['activity_groups'])
        incident = result['incidents'][0]
        self.assertEqual(110, incident['tracked_seconds'])
        self.assertEqual(['long_track_review'], incident['rules'])
        self.assertEqual(['a','b','c'], incident['event_ids'])

    def test_repeat_groups_without_recounting_duplicate_tracks(self):
        start = stamp('2026-12-20T12:00')
        rows = [event('a',start), event('b',start+100), event('c',start+200)]
        result = review(rows + [rows[0]], {})
        self.assertEqual(3, result['accepted_events'])
        self.assertEqual(1, len(result['incidents']))
        self.assertEqual(['a','b','c'], result['incidents'][0]['related_event_ids'])
        self.assertEqual('duplicate', result['skipped'][0]['reason'])

    def test_repeat_window_expires_and_does_not_cross_cameras(self):
        start = stamp('2026-12-20T12:00')
        rows = [event('a',start), event('b',start+901), event('c',start+950,camera='rear')]
        self.assertEqual([], review(rows, {'repeat_visits':2})['incidents'])

    def test_overlapping_tracks_do_not_count_as_repeated_visits(self):
        start = stamp('2026-12-20T12:00')
        rows = [event(str(i),start+i*2) for i in range(4)]
        result = review(rows, {})
        self.assertEqual(1, result['activity_groups'])
        self.assertEqual([], result['incidents'])

    def test_invalid_and_incomplete_events_are_explicit(self):
        rows = [event('a',end_time=None), event('b',false_positive=True), event('c',top_score=.4),
                event('d',top_score=float('nan')), event('e',end_time=1), {}, 'bad',
                event('f',label='car'), event('g',entered_zones='stockroom')]
        result = review(rows, {})
        self.assertEqual(0, result['accepted_events'])
        self.assertEqual(len(rows), len(result['skipped']))

    def test_score_fallback_and_conflicting_duplicates(self):
        row = event(top_score=None,score=.8)
        result = review([row, dict(row,end_time=row['end_time']+1)], {'dwell_seconds':10})
        self.assertEqual(0, result['accepted_events'])
        self.assertIn('conflicting duplicate id', result['skipped'][0]['reason'])
        clean = review([row], {'dwell_seconds':10})
        self.assertEqual(.8, clean['incidents'][0]['max_detector_score'])

    def test_camera_scope_and_deterministic_input_order(self):
        rows = [event('b',seconds=130), event('a',seconds=140), event('c',camera='rear')]
        policy = {'cameras':['entrance']}
        first = review(rows,policy)
        second = review(rows[::-1],policy)
        self.assertEqual(first['incidents'], second['incidents'])
        self.assertEqual(2, first['accepted_events'])

    def test_policy_validation(self):
        for p in [{'dwell_seconds':0}, {'repeat_visits':True}, {'open_days':[7]}, {'open_days':[1,1]},
                  {'min_score':float('inf')}, {'close_time':'24:00'}, {'labels':'person'}, {'mystery':1}, {'timezone':'Invalid/Missing'}, {'timezone':None}]:
            with self.subTest(p=p), self.assertRaises(ValueError):
                validate_policy(p)

    def test_cli_fixture(self):
        script = Path(__file__).with_name('incident_review.py')
        fixtures = script.parent/'fixtures'
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/'review.json'
            proc = subprocess.run([sys.executable,str(script),str(fixtures/'incident-events.json'),
                                   '--policy',str(fixtures/'incident-policy.json'),'--output',str(out)],
                                  capture_output=True,text=True)
            self.assertEqual(0,proc.returncode,proc.stderr)
            result = json.loads(out.read_text())
            self.assertEqual(3,len(result['incidents']))
            self.assertEqual(5,result['accepted_events'])


if __name__ == '__main__':
    unittest.main()
