from unittest import TestCase
from compare_events import compare


def event(key, start=10, end=20, camera="door", label="person"):
    return dict(id=key, start_time=start, end_time=end, camera=camera, label=label)


class EventComparison(TestCase):
    def test_swapped_miss_is_regression_even_with_identical_totals(self):
        a, b = event("a"), event("b", 30, 50)
        result = compare([a, b], [a], [b])
        self.assertTrue(result["regression"])
        self.assertEqual(["a"], result["newly_missed_ids"])
        self.assertEqual(["b"], result["recovered_ids"])

    def test_duplicates_count_as_extra(self):
        a = event("a")
        result = compare([a], [a], [a, event("b")])
        self.assertTrue(result["regression"])
        self.assertEqual(.5, result["candidate"]["precision"])

    def test_camera_and_class_are_required(self):
        a = event("a")
        for other in (event("b", camera="other"), event("c", label="dog")):
            self.assertEqual(0, compare([a], [a], [other])["candidate"]["matched"])

    def test_boundary_and_no_predictions(self):
        a = event("a")
        self.assertFalse(compare([a], [a], [event("b", 15)])["regression"])
        self.assertTrue(compare([a], [a], [event("b", 15.01)])["regression"])
        self.assertIsNone(compare([a], [], [])["candidate"]["precision"])

    def test_bad_inputs_are_rejected(self):
        a = event("a")
        for invalid in ([a, a], [event("c", end=None)], [event("b", end=float("nan"))], [event("d", end=9)]):
            with self.assertRaises(ValueError):
                compare([a], [], invalid)
        with self.assertRaises(ValueError):
            compare([], [], [])
        with self.assertRaises(ValueError):
            compare([a], [], [], 0)
