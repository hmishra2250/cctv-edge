"""Integer recorder allocation and price comparisons using fictional SKUs."""
import contextlib
import csv
from decimal import Decimal
from fractions import Fraction
import io
import json
from pathlib import Path
import tempfile
import unittest

from compare_recorders import COLUMNS, Recorder, compare, load_vendor_csv, main, rank
from plan_site import Site, plan


def recorder(channels=16, incoming=100, recording=100, bays=2, disk=4, price=10000, disk_price=5000):
    return Recorder('FICTIONAL TEST', channels, Fraction(incoming), Fraction(recording), bays,
                    Fraction(disk), Decimal(price), Decimal(disk_price))


class AllocationTests(unittest.TestCase):
    def test_six_tb_is_not_enough_for_sixteen_cameras_fourteen_days(self):
        required = plan(Site(cameras=16, retention_days=14, reuse_nvr=True))['nvr_capacity_tb']
        self.assertAlmostEqual(required, 6.048)
        result = compare(recorder(bays=1, disk=6), 16, required / 16, 2)
        self.assertEqual(result['limits_cameras_per_unit']['storage'], 15)
        self.assertIn('storage', result['bottlenecks'])
        self.assertEqual(result['units'], 2)
        self.assertEqual(result['disks'], 2)

    def test_fifteen_cameras_use_two_four_tb_disks_on_one_sixteen_channel_nvr(self):
        result = compare(recorder(), 15, .378, 2)
        self.assertEqual((result['units'], result['disks']), (1, 2))
        self.assertEqual(result['total_inr'], '20000')
        self.assertEqual(result['assignments'][0]['installed_capacity_tb_each'], 8)

    def test_128_channels_400_mbps_peak_changes_usable_channels(self):
        result = compare(recorder(channels=128, incoming=400, recording=400, bays=16, disk=10),
                         128, .378, 4)
        self.assertEqual(result['usable_cameras_per_unit'], 100)
        self.assertEqual(result['units'], 2)
        self.assertEqual(set(result['bottlenecks']), {'incoming bandwidth', 'recording bandwidth'})

    def test_recording_limit_can_be_lower_than_incoming(self):
        result = compare(recorder(incoming=100, recording=8), 15, .378, 2)
        self.assertEqual(result['usable_cameras_per_unit'], 4)
        self.assertEqual(result['bottlenecks'], ['recording bandwidth'])
        self.assertEqual(result['units'], 4)

    def test_each_unit_must_fit_not_just_the_site_total(self):
        result = compare(recorder(channels=8, bays=1, disk=4), 15, 1, 2)
        self.assertEqual(result['units'], 4)
        for group in result['assignments']:
            self.assertLessEqual(group['required_capacity_tb_each'], group['installed_capacity_tb_each'])
            self.assertLessEqual(group['disks_each'], 1)

    def test_allocator_considers_disk_rounding_and_extra_units(self):
        # 8 cameras fit in one unit but require two disks. Splitting cannot beat
        # that, while this 12-camera case needs three disks with 8+4 occupancy.
        result = compare(recorder(channels=8, disk=4), 12, 1, 2)
        self.assertEqual((result['units'], result['disks']), (2, 3))
        self.assertEqual(sum(g['units'] * g['cameras_each'] for g in result['assignments']), 12)

    def test_any_count_and_single_camera_infeasible(self):
        for count in (1, 129, 257, 425):
            result = compare(recorder(), count, .378, 2)
            self.assertEqual(sum(g['units'] * g['cameras_each'] for g in result['assignments']), count)
        for item in (recorder(incoming=1), recorder(recording=1), recorder(disk=Fraction(1, 10))):
            result = compare(item, 15, .378, 2)
            self.assertEqual(result['status'], 'infeasible')


class CSVTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'fictional.csv'

    def write(self, rows):
        with self.path.open('w', newline='') as out:
            writer = csv.writer(out)
            writer.writerow(COLUMNS)
            writer.writerows(rows)

    def test_missing_prices_and_bad_specs_are_excluded(self):
        self.write([
            ['unpriced', 16, 100, 100, 2, 4, '', 5000],
            ['bad', 16, 100, 100, 2, 4, 'nan', 5000],
            ['incomplete', 16, '', 100, 2, 4, 10000, 5000],
            ['valid', 16, 100, 100, 2, 4, 10000, 5000],
        ])
        valid, excluded = load_vendor_csv(self.path)
        self.assertEqual([r.sku for r in valid], ['valid'])
        self.assertEqual(len(excluded), 3)
        self.assertIn('unpriced', excluded[0]['reason'])

    def test_price_order_and_cli_use_central_retention(self):
        self.write([
            ['Fictional costly', 16, 100, 100, 2, 4, 20000, 5000],
            ['Fictional lower', 16, 100, 100, 2, 4, 10000, 5000],
        ])
        site = Site(cameras=15, retention_days=14, reuse_nvr=True, compute_inr=0)
        result = rank(self.path, site)
        self.assertEqual(result['required_capacity_tb'], plan(site)['nvr_capacity_tb'])
        self.assertEqual([r['sku'] for r in result['ranked']], ['Fictional lower', 'Fictional costly'])
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(main([str(self.path), '--cameras', '15', '--peak-mbps', '4', '--json']), 0)
        self.assertEqual(json.loads(output.getvalue())['ranked'][0]['disks'], 2)

    def test_empty_valid_list_does_not_claim_cheapest(self):
        self.write([['unpriced', 16, 100, 100, 2, 4, '', 5000]])
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main([str(self.path), '--cameras', '16', '--json']), 1)
