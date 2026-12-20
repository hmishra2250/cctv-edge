"""Mixed-site retention, disk workload and input boundary checks."""
import contextlib
import io
import json
from dataclasses import replace
from pathlib import Path
import tempfile
import unittest

from plan_site import Site, plan
from storage_profiles import COLUMNS, Profile, estimate, load_profiles, main


class StorageProfilesTests(unittest.TestCase):
    def setUp(self):
        self.base = Profile('shop', 'edge', 1, 1, event_days=0)

    def result(self, profile=None, **kwargs):
        return estimate([profile or self.base], overhead_fraction=0, **kwargs)

    def test_one_mbps_decimal_units_and_reserve(self):
        row = self.result()['profiles'][0]
        self.assertAlmostEqual(row['retained_media_tb'], .0756)
        self.assertAlmostEqual(row['capacity_tb'], .0945)
        self.assertAlmostEqual(row['recorder_writes_tb_per_year'], 3.942)

    def test_matches_existing_planner_for_arbitrary_counts(self):
        for count in (1, 3, 15, 127, 128, 129, 1025):
            profile = replace(self.base, cameras=count, event_days=30, event_fraction=.1)
            self.assertAlmostEqual(self.result(profile)['totals']['capacity_tb'],
                plan(Site(cameras=count, bitrate_mbps=1, event_days=30,
                          event_duty_factor=.1, compute_inr=0))['edge_capacity_tb'])

    def test_event_union_and_shorter_horizon(self):
        profile = replace(self.base, event_days=30, event_fraction=.1)
        self.assertAlmostEqual(self.result(profile)['profiles'][0]['retained_media_tb'], .0108 * (7 + 23 * .1))
        self.assertEqual(self.result(replace(profile, event_days=3))['totals']['capacity_tb'],
                         self.result()['totals']['capacity_tb'])

    def test_audio_schedule_and_overhead_multiply_independently(self):
        profile = replace(self.base, audio_kbps=128, hours_per_day=12)
        report = estimate([profile], overhead_fraction=.1)
        row = report['profiles'][0]
        self.assertAlmostEqual(row['retained_media_tb'], .0756 * 1.128 / 2)
        self.assertAlmostEqual(row['capacity_tb'], .0756 * 1.128 / 2 * 1.1 / .8)
        self.assertAlmostEqual(row['recorder_writes_tb_per_year'], 3.942 * 1.128 / 2 * 1.1)

    def test_selected_writes_do_not_follow_longer_retention_days(self):
        profile = replace(self.base, base_fraction=.25, event_days=30, event_fraction=.1,
                          write_mode='selected')
        row = self.result(profile)['profiles'][0]
        self.assertAlmostEqual(row['retained_media_tb'], .0108 * (7 * .25 + 23 * .1))
        self.assertAlmostEqual(row['recorder_writes_tb_per_year'], 3.942 * .25)
        self.assertAlmostEqual(self.result(replace(profile, event_days=90))['profiles'][0]['recorder_writes_tb_per_year'], 3.942 * .25)
        self.assertAlmostEqual(self.result(replace(profile, write_mode='continuous'))['profiles'][0]['recorder_writes_tb_per_year'], 3.942)

    def test_disabled_and_event_only_profiles(self):
        disabled = replace(self.base, base_days=0)
        self.assertEqual(self.result(disabled)['totals']['capacity_tb'], 0)
        self.assertEqual(self.result(disabled)['totals']['recorder_writes_tb_per_year'], 0)
        event = replace(disabled, event_days=30, event_fraction=.1, write_mode='selected')
        row = self.result(event)['profiles'][0]
        self.assertAlmostEqual(row['retained_media_tb'], .0108 * 3)
        self.assertAlmostEqual(row['recorder_writes_tb_per_year'], .3942)

    def test_existing_disks_do_not_transfer_between_pools(self):
        profiles = [self.base, replace(self.base, name='export', pool='nvr')]
        report = estimate(profiles, overhead_fraction=0, existing={'edge':1})
        self.assertAlmostEqual(report['pools']['edge']['additional_capacity_tb'], 0)
        self.assertAlmostEqual(report['pools']['nvr']['additional_capacity_tb'], .0945)
        self.assertAlmostEqual(report['totals']['additional_capacity_tb'], .0945)
        with self.assertRaises(ValueError):
            estimate(profiles, existing={'typo':10})

    def test_pool_additivity_and_permutation(self):
        two = replace(self.base, name='outside', cameras=3, video_mbps=4, audio_kbps=64)
        combined = estimate([self.base, two])
        separate = [estimate([p]) for p in (self.base, two)]
        for key in ('capacity_tb', 'recorder_writes_tb_per_year', 'peak_ingress_mbps'):
            self.assertAlmostEqual(combined['totals'][key], sum(r['totals'][key] for r in separate))
            self.assertAlmostEqual(combined['totals'][key], estimate([two, self.base])['totals'][key])

    def test_peak_includes_audio_and_substream_independent_of_schedule(self):
        profile = replace(self.base, cameras=4, peak_video_mbps=5, audio_kbps=64,
                          substream_mbps=.25, hours_per_day=2)
        report = self.result(profile, ingress_limit_mbps=20)
        self.assertAlmostEqual(report['totals']['peak_ingress_mbps'], 4 * 5.314)
        self.assertFalse(report['within_ingress_limit'])
        self.assertTrue(self.result(profile, ingress_limit_mbps=22)['within_ingress_limit'])
        self.assertIsNone(self.result()['within_ingress_limit'])

    def test_invalid_numbers_labels_and_overlapping_duties(self):
        for changes in ({'name':''}, {'name':'x\n'}, {'pool':''}, {'cameras':True},
                        {'cameras':1.5}, {'video_mbps':0}, {'audio_kbps':float('nan')},
                        {'substream_mbps':-1}, {'hours_per_day':0}, {'hours_per_day':25},
                        {'peak_video_mbps':.5}, {'event_fraction':1.1}, {'base_days':-1},
                        {'write_mode':'maybe'}, {'base_fraction':.1, 'event_days':30, 'event_fraction':.5}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.result(replace(self.base, **changes))
        for kwargs in ({'reserve_fraction':1}, {'reserve_fraction':float('nan')},
                       {'overhead_fraction':-1}, {'ingress_limit_mbps':float('inf')},
                       {'existing':{'edge':-1}}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                estimate([self.base], **kwargs)
        with self.assertRaises(ValueError):
            estimate([])
        with self.assertRaises(ValueError):
            estimate([self.base, self.base])

    def test_csv_and_cli_worked_example(self):
        example = Path(__file__).resolve().parents[1] / 'docs/storage-example.csv'
        profiles = load_profiles(example)
        self.assertEqual(sum(p.cameras for p in profiles), 9)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(main([str(example), '--existing','nvr=2', '--existing','edge=.128',
                                   '--ingress-limit-mbps','100']), 0)
        report = json.loads(output.getvalue())
        self.assertTrue(report['within_ingress_limit'])
        self.assertEqual(set(report['pools']), {'nvr','edge'})
        self.assertAlmostEqual(report['pools']['nvr']['capacity_tb'], 3.73228884)
        self.assertAlmostEqual(report['pools']['edge']['capacity_tb'], .07310898)
        self.assertAlmostEqual(report['totals']['additional_capacity_tb'], 1.73228884)

    def test_csv_rejects_bad_columns_missing_and_extra_values(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'input.csv'
            for text in ('name,pool\nx,y\n', ','.join(COLUMNS)+'\n',
                         ','.join(COLUMNS)+'\nx,y,2,3\n',
                         ','.join(COLUMNS)+'\n'+','.join(['x'] * (len(COLUMNS)+1))):
                path.write_text(text)
                with self.subTest(text=text), self.assertRaises(ValueError):
                    load_profiles(path)


if __name__ == '__main__':
    unittest.main()
