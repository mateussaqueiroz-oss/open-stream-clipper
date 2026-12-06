import unittest

from open_stream_clipper.detection import Clip, detect_clips


class DetectClipsTests(unittest.TestCase):
    def test_ignores_silence_and_constant_audio(self):
        for level in (0.0, 0.08):
            with self.subTest(level=level):
                levels = [(second + 0.5, level) for second in range(12)]
                self.assertEqual(detect_clips(levels, 12, 4, 3), [])

    def test_prefers_strongest_peak_within_overlapping_candidates(self):
        levels = [(second + 0.5, 0.01) for second in range(15)]
        levels[3] = (3.5, 0.2)
        levels[5] = (5.5, 0.3)
        levels[11] = (11.5, 0.4)

        self.assertEqual(detect_clips(levels, 15, 4, 3), [
            Clip(5.5 - 4 / 3, 4),
            Clip(11.5 - 4 / 3, 4),
        ])

    def test_keeps_cut_inside_end_of_recording(self):
        self.assertEqual(
            detect_clips([(0.5, 0.01), (9.5, 0.4)], 10, 4, 1),
            [Clip(6, 4)],
        )

    def test_uses_entire_recording_when_it_is_shorter_than_requested(self):
        self.assertEqual(
            detect_clips([(0.5, 0.01), (1.5, 0.4)], 2, 4, 1),
            [Clip(0, 2)],
        )

    def test_ignores_peaks_past_the_video_end(self):
        self.assertEqual(
            detect_clips([(0.5, 0.01), (3.5, 0.4)], 2, 1, 1),
            [],
        )
