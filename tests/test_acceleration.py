"""Regression checks for optional compute, alpha conversion and encoder selection."""

import os
import subprocess
import unittest
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")

import cv2 as cv
import numpy as np

from bossfx.engine import Title
from bossfx.export import ffmpeg_options, select_encoder
from bossfx.material import Accelerator
from bossfx.paint import composite, straight
from render import options


class TestAcceleration(unittest.TestCase):
    def test_fallback(self):
        with patch.object(Accelerator, "_init", side_effect=ImportError("missing")) as init:
            auto = Accelerator("auto")
            with self.assertWarns(RuntimeWarning):
                self.assertIs(auto.run(lambda xp: xp), np)
            self.assertIs(auto.run(lambda xp: xp), np)
            self.assertIs(Accelerator("cpu").run(lambda xp: xp), np)
            init.assert_called_once()
            with self.assertRaises(RuntimeError):
                Accelerator("cuda").run(lambda xp: xp)

    def test_encoder(self):
        probe = subprocess.CompletedProcess([], 0, stderr=b"")
        with patch("bossfx.export.subprocess.run", return_value=probe) as run:
            self.assertEqual(select_encoder("x264", 3840, 2160), "x264")
            run.assert_not_called()
            self.assertEqual(select_encoder("auto", 3840, 2160), "nvenc")
            probe.returncode = 1
            with self.assertWarns(RuntimeWarning):
                self.assertEqual(select_encoder("auto", 3840, 2160), "x264")
            with self.assertRaises(RuntimeError):
                select_encoder("nvenc", 3840, 2160)
        for encoder, codec in [("nvenc", "h264_nvenc"), ("x264", "libx264")]:
            ch, args = ffmpeg_options(Path("x.mp4"), encoder)
            self.assertEqual(ch, 3)
            self.assertIn(codec, args)
            ch, args = ffmpeg_options(Path("x.mov"), encoder)
            self.assertEqual(ch, 4)
            self.assertIn("qtrle", args)
            self.assertIn("argb", args)

    def test_routing(self):
        with patch("sys.argv", ["render.py", "--preview", "p.mp4", "--device", "cpu"]):
            args = options()
            self.assertEqual(
                (args.output.suffix, args.preview, args.encoder), (".mov", Path("p.mp4"), "x264")
            )
        for flags in (["-o", "a.mp4"], ["--frame", "45"], ["--device", "gpu"]):
            with (
                patch("sys.argv", ["render.py", "--preview", "p.mp4", *flags]),
                redirect_stderr(StringIO()),
                self.assertRaises(SystemExit),
            ):
                options()

    def test_straight_and_composite(self):
        rng = np.random.default_rng(17)
        pixels = rng.random((131, 257, 4), dtype="f")
        pixels[0, :, 3] = 0
        pixels[1, :, 3] = 0.5 / 255
        pixels[..., :3] *= pixels[..., 3:]
        a = pixels[..., 3:]
        color = pixels[..., :3] / np.maximum(a, 1 / 65535.0)
        expected = np.uint8(np.clip(np.concatenate([color, a], axis=2) * 255 + 0.5, 0, 255))
        expected[expected[..., 3] == 0] = 0
        np.testing.assert_array_equal(straight(pixels), expected)
        base = rng.integers(0, 256, (131, 257, 3), dtype=np.uint8)
        a = expected[..., 3:].astype("f") * (1 / 255)
        reference = np.uint8(np.clip(base * (1 - a) + expected[..., :3] * a + 0.5, 0, 255))
        np.testing.assert_array_equal(composite(base, expected), reference)

    @unittest.skipUnless(os.environ.get("BOSSFX_TEST_CUDA") == "1", "set BOSSFX_TEST_CUDA=1")
    def test_cuda_matches_cpu(self):
        cpu, gpu = Title(device="cpu"), Title(device="cuda")
        for n in (15, 69, 246):
            with self.subTest(frame=n):
                a, b = cpu.frame(n), gpu.frame(n)
                self.assertLessEqual(cv.absdiff(a[..., 3], b[..., 3]).max(), 1)
                for value in (0, 255):
                    base = np.full(a.shape[:2] + (3,), value, "uint8")
                    diff = cv.absdiff(composite(base, a), composite(base, b))
                    self.assertLessEqual(diff.max(), 2)
                    self.assertLess(diff.mean(), 0.001)
                self.assertFalse(b[b[..., 3] == 0].any())
        self.assertIsNotNone(gpu.accel.cp)
