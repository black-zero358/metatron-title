"""Native UHD layout, sharpness and backward-compatible options."""

import os
import unittest
from unittest.mock import patch
from contextlib import redirect_stderr
from io import StringIO

os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")

import cv2 as cv
import numpy as np

from bossfx.engine import Title
from bossfx.layers import apply_shade, flatten, neutral, separate, shade
from bossfx.paint import WIDTH, HEIGHT, BOTTOM, TOP, composite, grid, raster_scale
from render import options


class TestUHD(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cv.setNumThreads(3)
        cls.fx = Title(resolution="4k", caption=True)

    def test_cli(self):
        for size in ("4K", "UHD", "2160p", "3840×2160", "3840x2160"):
            self.assertEqual(raster_scale(size), 2)
        with patch("sys.argv", ["render.py", "--4k", "--sharpness", "1.5"]):
            a = options()
            self.assertEqual(
                (a.scale, a.sharpness, a.output.as_posix()), (2, 1.5, "output/4K/Custom.mov")
            )
        with patch("sys.argv", ["render.py", "-r", "4k", "--frame", "41"]):
            self.assertEqual(options().output.as_posix(), "output/4K/Frame-06641.png")
        with patch("sys.argv", ["render.py"]):
            self.assertEqual(options().output.as_posix(), "output/Custom.mov")
        for flags in (
            ["--sharpness", "2.1"],
            ["--sharpness", "nan"],
            ["--sharpness", "-1"],
            ["-r", "8k"],
            ["--4k", "-r", "1080p"],
        ):
            with patch("sys.argv", ["render.py", *flags]), redirect_stderr(StringIO()):
                with self.assertRaises(SystemExit) as error:
                    options()
                self.assertEqual(error.exception.code, 2)

    def test_grid(self):
        self.assertEqual((self.fx.width, self.fx.height), (3840, 2160))
        self.assertEqual(self.fx.sharpness, 1.0)
        self.assertEqual(self.fx.plane.shape, (1440, 11520))
        for hd, uhd in zip(grid(1), grid(2)):
            np.testing.assert_array_equal(hd.ravel(), uhd.reshape(-1, 2).mean(1))
        self.assertEqual(self.fx.sub.shape, (102, 1832))
        self.assertEqual(self.fx.low.shape, (128, 1568))

    def test_native_layer_routing(self):
        shape = (HEIGHT * 2, WIDTH * 2, 4)
        for n in (-12, 292):
            self.assertFalse(self.fx.frame(n).any())
            self.assertFalse(shade(n, 2).any())
        top, bottom = TOP * 2, BOTTOM * 2
        for n in (-2, 41, 135, 251):
            frame = self.fx.frame(n)
            self.assertEqual(frame.shape, shape)
            self.assertFalse(frame[:top].any())
            title = separate(frame, "title")
            self.assertFalse(title[bottom:].any())
            self.assertEqual(bool(title[:, :, 3].any()), n >= 4)
            cap = self.fx.caption_frame(n)
            self.assertEqual(bool(cap[:, :, 3].any()), n < 251)
            self.assertTrue(np.array_equal(cap, separate(frame, "caption")))
            self.assertTrue(np.array_equal(frame, cv.bitwise_or(title, cap)))
            if n == 135:
                bg = neutral(2)
                layers = composite(apply_shade(bg, n), frame)
                merged = composite(bg, flatten(frame, n))
                self.assertLessEqual(cv.absdiff(layers, merged).max(), 2)

    def test_sharper_core(self):
        # Same 4K grid and glows. Only change the stroke setting.
        edges = []
        for strength in [0, 1, 2]:
            fx = Title(
                "of",
                subtitle="",
                resolution="4k",
                sharpness=strength,
                lights=False,
                burst=False,
                line=False,
            )
            alpha = fx.frame(135)[1150:1400, 1500:2340, 3].astype("f")
            self.assertGreater(alpha.max(), 240)
            edges.append(np.median(np.max(np.abs(np.diff(alpha, axis=1)), axis=1)))
            del fx
        self.assertGreater(edges[1], edges[0], edges)
        self.assertGreater(edges[2], edges[1], edges)

    def test_sharpness_validation(self):
        for value in (-1, 3, float("nan")):
            with self.assertRaises(ValueError):
                Title(sharpness=value)
        with self.assertRaises(ValueError):
            Title(resolution="8K")


if __name__ == "__main__":
    unittest.main()
