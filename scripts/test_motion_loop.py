import unittest
import importlib.util

if importlib.util.find_spec("PIL") is None:
    raise unittest.SkipTest("Optional motion benchmark uses an existing Pillow installation")

from motion_loop import CANDIDATES, FRAMES, HOLD, decisions, execute, fixtures, quality


class MotionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.clips = fixtures(173)
        cls.reference = execute(cls.clips, CANDIDATES[0])

    def test_reference_finds_every_event(self):
        self.assertTrue(quality(self.clips, self.reference)['passed'])
        for clip in self.clips:
            for _, start, end in clip.events:
                self.assertTrue(0 < start <= end < FRAMES)

    def test_cached_preprocessing_preserves_every_decision(self):
        self.assertEqual(self.reference, execute(self.clips, CANDIDATES[1]))

    def test_always_negative_fails(self):
        outputs = [([False]*FRAMES, [False]*FRAMES) for _ in self.clips]
        self.assertEqual(7, len(quality(self.clips, outputs)['missed_events']))

    def test_aggressive_resize_exposes_missed_small_event(self):
        metrics = quality(self.clips, execute(self.clips, CANDIDATES[4]))
        self.assertFalse(metrics['passed'])
        self.assertIn('tiny-faint/tiny-faint', metrics['missed_events'])

    def test_nuisance_regression_fails_guard(self):
        outputs = [(triggers[:], selected[:]) for triggers, selected in self.reference]
        baseline = quality(self.clips, self.reference)
        index = next(i for i, clip in enumerate(self.clips) if clip.name=='quiet')
        outputs[index] = ([True]*FRAMES, [True]*FRAMES)
        regression = quality(self.clips, outputs, baseline)
        self.assertFalse(regression['passed'])
        self.assertEqual([], regression['missed_events'])

    def test_seed_reproducibility(self):
        self.assertEqual(self.reference, execute(fixtures(173), CANDIDATES[0]))

    def test_hold_has_three_frames_and_clears(self):
        clip = next(c for c in self.clips if c.name=='stationary-after-entry')
        triggers, selected = decisions(clip, CANDIDATES[1])
        start = clip.events[0][1]
        self.assertEqual([True]*HOLD, selected[start:start+HOLD])
        self.assertFalse(selected[start+HOLD])
        self.assertFalse(any(triggers[start+1:start+HOLD+1]))


if __name__ == '__main__':
    unittest.main()
