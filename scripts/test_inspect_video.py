import unittest
from inspect_video import FRAME, review


def flat(value, frames):
    return bytes([value])*FRAME*frames


class InspectVideo(unittest.TestCase):
    def test_blackout_and_recovery(self):
        rows = review(flat(90, 3)+flat(0, 10)+flat(72, 3), 5)['intervals']
        self.assertEqual({r['reason'] for r in rows}, {'little_change', 'very_dark'})
        self.assertTrue(all(r['start_s']==1.5 and r['end_s']==6.5 for r in rows))

    def test_short_flash_ignored(self):
        self.assertEqual([], review(flat(255, 9), 5)['intervals'])

    def test_whiteout_at_end(self):
        self.assertEqual(2, len(review(flat(249, 10), 5)['intervals']))

    def test_change_interrupts_stillness(self):
        self.assertEqual([], review(flat(90, 9)+flat(177, 9), 5)['intervals'])

    def test_invalid_input(self):
        for data, seconds in [(b'', 5), (b'bad', 1), (flat(90, 10), float('nan'))]:
            with self.assertRaises(ValueError):
                review(data, seconds)
