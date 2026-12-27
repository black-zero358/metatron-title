"""Run with uv run python -m unittest discover -s tests. No source video needed."""

import os
import unittest

os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")
import numpy as np
import cv2 as cv
from bossfx.engine import Title
from bossfx.layers import apply_shade, flatten, neutral, separate, shade
from bossfx.paint import composite, TOP, BOTTOM
from bossfx.timeline import START, END, ORIGIN, sample


class TestEffect(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cv.setNumThreads(3)
        cls.fx = Title(caption=True)

    def test_exposures(self):
        self.assertEqual(END - START, 312)
        self.assertEqual(ORIGIN + START, 6588)
        self.assertEqual(
            [sample(n).zoom for n in (12, 13, 39, 40, 41, 44, 45, 122, 285)],
            [0, 2.50, 0.90, 0.90, 1.10, 1.10, 1.02, 1.0, 0.0],
        )
        self.assertEqual(sample(242).radius, 112)
        self.assertLess(sample(284).radius, 0.0)
        self.assertGreater(sample(45).line, 0.0)
        self.assertFalse(sample(292).line)

    def test_boundaries(self):
        fx = Title()
        for n in (START, 0, 3, 292, END - 1):
            self.assertFalse(fx.frame(n).any())
        for n in (4, 44, 137, 260, 291):
            frame = fx.frame(n)
            self.assertEqual(frame.dtype, np.uint8)
            self.assertEqual(frame.shape, (1080, 1920, 4))
            self.assertFalse(frame[:TOP].any() or frame[BOTTOM:].any())
            self.assertTrue(frame[:, :, 3].any())
            self.assertFalse(frame[frame[:, :, 3] == 0].any())

    def test_caption(self):
        for n in (-3, 251):
            self.assertFalse(self.fx.caption_frame(n).any())
        for n in (-2, 0, 250):
            bgra = self.fx.caption_frame(n)
            self.assertTrue(bgra[BOTTOM:, :, 3].any())
            self.assertFalse(bgra[:BOTTOM].any())
            np.testing.assert_array_equal(bgra, separate(self.fx.frame(n), "caption"))

    def test_reproducible_seeking(self):
        for n in (6, 40, 135, 259, 65):
            a = self.fx.frame(n)
            self.fx.frame(120)
            np.testing.assert_array_equal(a, self.fx.frame(n))

    def test_new_ink(self):
        # In the trained burst there should be no strokes at the distant
        # edges when the original long line is replaced by only two letters.
        fx = Title("of", subtitle="", lights=False, burst=False, line=False)
        for n in (24, 31, 34, 41, 135, 253):
            a = fx.frame(n)[:, :, 3]
            self.assertFalse(a[:, :530].any() or a[:, 1390:].any())
            self.assertTrue(a[:, 530:1390].any())

    def test_flattened_alpha(self):
        for n in (4, 42, 138, 260):
            fg = self.fx.frame(n)
            stack = composite(apply_shade(neutral(), n), fg)
            flat = composite(neutral(), flatten(fg, n))
            self.assertLessEqual(cv.absdiff(stack, flat).max(), 2)
        self.assertFalse(shade(292).any())


if __name__ == "__main__":
    unittest.main()
