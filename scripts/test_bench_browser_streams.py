from unittest import TestCase
from bench_browser_streams import sequence_match, source


class BrowserStreamChecks(TestCase):
    def test_preserves_a_single_join_offset_across_loops(self):
        self.assertEqual(sequence_match(list("cabca"),list("abc")), (5,2))

    def test_never_resyncs_after_missing_or_duplicated_content(self):
        for capture in ["ababc","abbca","bacab","aabbcc"]:
            with self.subTest(capture=capture):
                self.assertLess(sequence_match(list(capture),list("abc"))[0], len(capture))

    def test_explicit_codec_and_video_only_alias(self):
        self.assertEqual(source('cam_low_src','direct'), 'rtsp://127.0.0.1:8554/cam_low_src?video=h264#media=video')
        self.assertEqual(source('cam_low_src','encode'), 'ffmpeg:cam_low_src#video=h264')
        with self.assertRaises(ValueError):
            source('cam_low_src','unknown')
