"""Independent exhaustive checks for mixed recorder and disk allocations."""
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
import random
import unittest

import compare_recorders as pricing


def recorder(sku, channels=4, incoming=100, recording=100, bays=2,
             disk=2, price='10', disk_price='3'):
    return pricing.Recorder(sku, channels, Fraction(incoming), Fraction(recording), bays,
                            Fraction(disk), Decimal(price), Decimal(disk_price))


def exhaustive_objective(recorders, cameras, per_camera_tb, peak_mbps):
    """Enumerate unordered multisets of feasible units, including extra disks.

    This intentionally uses no production allocation helpers or dynamic programming.
    It is bounded to the small site sizes exercised below.
    """
    storage, peak = Fraction(str(per_camera_tb)), Fraction(str(peak_mbps))
    packages = []
    for item in recorders:
        for occupancy in range(1, cameras + 1):
            for disks in range(1, item.bays + 1):
                if (occupancy <= item.channels
                        and occupancy * peak <= item.incoming_mbps
                        and occupancy * peak <= item.recording_mbps
                        and occupancy * storage <= disks * item.disk_tb):
                    packages.append((occupancy, disks, item.recorder_inr + disks * item.disk_inr))
    best = None

    def enumerate_units(first, remaining, money, units, disks):
        nonlocal best
        if remaining == 0:
            score = (money, units, disks)
            if best is None or score < best:
                best = score
            return
        for index in range(first, len(packages)):
            occupancy, disk_count, cost = packages[index]
            if occupancy <= remaining:
                enumerate_units(index, remaining - occupancy, money + cost,
                                units + 1, disks + disk_count)

    enumerate_units(0, cameras, Decimal(0), 0, 0)
    return best


class MixedRecorderTests(unittest.TestCase):
    def assert_plan(self, recorders, cameras, per_camera_tb, peak_mbps, expected=None):
        result = pricing.compare_mixed(recorders, cameras, per_camera_tb, peak_mbps)
        target = exhaustive_objective(recorders, cameras, per_camera_tb, peak_mbps)
        if target is None:
            self.assertIsNone(result)
            return result
        self.assertIsInstance(result['total_inr'], str)
        self.assertEqual((Decimal(result['total_inr']), result['units'], result['disks']), target)
        if expected is not None:
            self.assertEqual(target, expected)
        self.assertIs(type(result['units']), int)
        self.assertIs(type(result['disks']), int)
        by_sku = {item.sku: item for item in recorders}
        camera_count = unit_count = disk_count = 0
        money = Decimal(0)
        self.assertTrue(result['assignments'])
        for group in result['assignments']:
            item = by_sku[group['sku']]
            units, occupancy, disks = (group[key] for key in ('units', 'cameras_each', 'disks_each'))
            for integer in (units, occupancy, disks):
                self.assertIs(type(integer), int)
                self.assertGreater(integer, 0)
            self.assertLessEqual(occupancy, item.channels)
            self.assertLessEqual(disks, item.bays)
            self.assertLessEqual(Fraction(str(peak_mbps)) * occupancy, item.incoming_mbps)
            self.assertLessEqual(Fraction(str(peak_mbps)) * occupancy, item.recording_mbps)
            self.assertLessEqual(Fraction(str(per_camera_tb)) * occupancy, disks * item.disk_tb)
            self.assertAlmostEqual(group['required_capacity_tb_each'], float(Fraction(str(per_camera_tb)) * occupancy))
            self.assertAlmostEqual(group['installed_capacity_tb_each'], float(disks * item.disk_tb))
            self.assertAlmostEqual(group['peak_mbps_each'], float(Fraction(str(peak_mbps)) * occupancy))
            self.assertIsInstance(group['subtotal_inr'], str)
            subtotal = units * (item.recorder_inr + disks * item.disk_inr)
            self.assertEqual(Decimal(group['subtotal_inr']), subtotal)
            money += subtotal
            camera_count += units * occupancy
            unit_count += units
            disk_count += units * disks
        self.assertEqual((camera_count, unit_count, disk_count), (cameras, result['units'], result['disks']))
        self.assertEqual(money, Decimal(result['total_inr']))
        return result

    def test_nine_camera_india_fixture_uses_five_plus_four(self):
        # Explicit decimal retention arithmetic, independent of plan_site.
        per_camera = Fraction(2 * 1_000_000 * 86_400 * 14, 8 * 1_000_000_000_000) / Fraction(4, 5)
        self.assertEqual(per_camera, Fraction(189, 500))
        path = Path(__file__).resolve().parents[1] / 'docs/india-retail-sample.csv'
        vendors, excluded = pricing.load_vendor_csv(path)
        self.assertFalse(excluded)
        result = self.assert_plan(vendors, 9, float(per_camera), 4,
                                  (Decimal('34626'), 2, 2))
        assignments = {(row['sku'].split(' - ', 1)[1], row['cameras_each'], row['disks_each']): row['units']
                       for row in result['assignments']}
        self.assertEqual(assignments, {('CP-UNR-104F1 with WD23PURZ', 4, 1): 1,
                                      ('CP-UNR-108F1 with WD23PURZ', 5, 1): 1})

    def test_channels_cannot_be_pooled_without_per_unit_assignment(self):
        self.assert_plan([recorder('two-channel', channels=2, bays=1, disk=10)],
                         5, 1, 4, (Decimal('39'), 3, 3))

    def test_incoming_and_recording_limits_are_separate(self):
        vendors = [recorder('incoming-limited', channels=8, incoming=7, bays=1, disk=10),
                   recorder('recording-limited', channels=8, recording=7, bays=1, disk=10)]
        self.assert_plan(vendors, 4, 1, 4, (Decimal('52'), 4, 4))

    def test_storage_is_per_recorder_and_whole_disk(self):
        vendors = [recorder('small-bay', channels=8, bays=1, disk=2, price='1', disk_price='4'),
                   recorder('large-bay', channels=8, bays=1, disk=4, price='5', disk_price='5')]
        self.assert_plan(vendors, 5, 1, 1, (Decimal('15'), 2, 2))

    def test_single_camera_exceeding_every_recorder_is_infeasible(self):
        vendors = [recorder('small-disk', disk=Fraction(1, 10), bays=1),
                   recorder('low-incoming', incoming=1), recorder('low-recording', recording=1)]
        self.assert_plan(vendors, 3, .5, 2)
        self.assert_plan([], 3, .5, 2)

    def test_infeasible_model_does_not_poison_usable_model(self):
        self.assert_plan([recorder('too-small', disk=Fraction(1, 10), bays=1),
                          recorder('usable', channels=3, bays=1, disk=2)],
                         3, .5, 2, (Decimal('13'), 1, 1))

    def test_decimal_money_and_disk_rounding(self):
        self.assert_plan([recorder('fractional', channels=3, bays=2, disk=1,
                                  price='0.10', disk_price='0.20')],
                         3, .5, 2, (Decimal('0.50'), 1, 2))

    def test_cost_tie_prefers_fewer_units_then_fewer_disks(self):
        self.assert_plan([recorder('one-unit', channels=4, bays=1, disk=4, price='8', disk_price='2'),
                          recorder('half-unit', channels=2, bays=1, disk=2, price='3', disk_price='2')],
                         4, 1, 2, (Decimal('10'), 1, 1))
        self.assert_plan([recorder('two-disks', channels=4, bays=2, disk=2, price='6', disk_price='2'),
                          recorder('one-disk', channels=4, bays=1, disk=4, price='8', disk_price='2')],
                         4, 1, 2, (Decimal('10'), 1, 1))

    def test_small_seeded_cases_match_exhaustive_unit_multisets(self):
        randomizer = random.Random(4070)
        for case in range(20):
            vendors = [recorder(f'case-{case}-{index}', channels=randomizer.randint(1, 4),
                                incoming=randomizer.randint(1, 10), recording=randomizer.randint(1, 10),
                                bays=randomizer.randint(1, 2), disk=randomizer.choice((1, 2, 3)),
                                price=str(randomizer.randint(0, 9)), disk_price=str(randomizer.randint(0, 5)))
                       for index in range(2)]
            count = randomizer.randint(1, 6)
            storage, peak = randomizer.choice((.5, 1, 1.5)), randomizer.choice((1, 2, 4))
            with self.subTest(case=case, cameras=count):
                self.assert_plan(vendors, count, storage, peak)


if __name__ == '__main__':
    unittest.main()
