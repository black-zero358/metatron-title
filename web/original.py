"""Worker entry point for the same CPU renderer and layer routing as render.py."""

from functools import lru_cache
import json

import cv2 as cv
import numpy as np
from fontTools.ttLib import TTFont

from bossfx import letters
from bossfx.engine import Title
from bossfx.layers import flatten, neutral, shade
from bossfx.material import Accelerator
from bossfx.paint import DATA, HEIGHT, WIDTH, composite, raster_scale
from bossfx.timeline import END, START


@lru_cache(maxsize=1)
def charset():
    with TTFont(DATA / "serif.ttf") as face:
        return frozenset(face.getBestCmap())


def web_font(text, font=None):
    for ch in text:
        if ord(ch) not in charset():
            raise ValueError(f"内置字库缺少「{ch}」，请换字或选用网页快速模式。")
    return str(DATA / "serif.ttf")


# The worker has no OS fonts. Keep the original title outlines and caption
# mattes intact, replacing only the font lookup used for custom text.
letters.choose_font = web_font


class Matrix:
    """Dispatch h @ w to a float32 SIMD kernel in place of Pyodide's scalar BLAS."""

    __array_priority__ = 1000

    def __init__(self, w, multiply):
        self.w = np.ascontiguousarray(w)
        self.multiply = multiply

    def __rmatmul__(self, h):
        if h.dtype != np.float32 or self.w.dtype != np.float32:
            return h @ self.w
        m, k = h.shape
        k2, n = self.w.shape
        if k != k2:
            raise ValueError("矩阵维度不匹配。")
        out = np.empty((m, n), dtype=np.float32)
        self.multiply(np.ascontiguousarray(h), self.w, out, m, k, n)
        return out


class WebAccelerator(Accelerator):
    # Keep bossfx.material._predict, features, fitted weights, bias and
    # activation unchanged. Only the matrix multiplication backend varies.
    def __init__(self, multiply):
        super().__init__("cpu")
        self.multiply = multiply

    def run(self, fn, shape, y, x, params, features, inputs, batch):
        # Each pixel is independent. Keep transient feature and output matrices
        # small enough to share the worker's WASM heap with full-resolution grids.
        if self.multiply is not None:
            params = [(Matrix(w, self.multiply), b) for w, b in params]
        return super().run(fn, shape, y, x, params, features, inputs, min(batch, 16384))


class Renderer:
    def __init__(self, settings, multiply=None):
        spec = json.loads(settings)
        self.layer = spec["layer"]
        if self.layer not in ("title", "caption", "both", "all", "shade"):
            raise ValueError("不支持的图层。")
        self.scale = raster_scale(spec["resolution"])
        self.width, self.height = WIDTH * self.scale, HEIGHT * self.scale
        if self.layer == "shade":
            return

        title = spec["title"]
        subtitle = "" if spec.get("noSubtitle") else spec["subtitle"]
        if not title.strip() or any(
            len(s) > 64 or any(ord(c) < 32 for c in s) for s in (title, subtitle)
        ):
            raise ValueError("请填写主标题，主副标题各限 64 个单行字符。")
        self.effect = Title(
            title, subtitle, caption=self.layer != "title",
            lights=spec.get("lights", True), line=spec.get("line", True),
            burst=spec.get("burst", True), calibrated=True, device="cpu",
            resolution=spec["resolution"], sharpness=spec.get("sharpness"),
        )
        self.effect.accel = WebAccelerator(multiply)

    def rgba(self, n, opaque=False):
        if not START <= n < END:
            raise ValueError(f"有效帧号为 {START} 到 {END - 1}")
        if self.layer == "shade":
            shot = shade(n, self.scale)
        elif self.layer == "caption":
            shot = self.effect.caption_frame(n)
        else:
            # Release the 75 MiB cached 4K hold when the effect moves again.
            if self.scale == 2 and not 122 <= n < 242:
                self.effect.__dict__.pop("_held", None)
            shot = self.effect.frame(n)
            if self.layer == "all":
                shot = flatten(shot, n)
        if opaque:
            return cv.cvtColor(composite(neutral(self.scale), shot), cv.COLOR_BGR2RGBA)
        return cv.cvtColor(shot, cv.COLOR_BGRA2RGBA)
