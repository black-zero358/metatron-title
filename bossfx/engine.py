"""Stateless frame renderer. Does not read video or depend on playback order."""

from functools import cached_property

import cv2 as cv
import numpy as np

from .decay import decay
from .impact import impact
from .letters import SUBTITLE, TITLE, small_ink, title_mask, typeset
from .material import Accelerator
from .optics import flash, normal, resolve_ink, ruler, shattered
from .paint import (
    BOTTOM,
    DATA,
    HEIGHT,
    ROWS,
    TOP,
    WIDTH,
    project,
    raster_scale,
    stamp,
    straight,
)
from .prism import illuminate, ridges
from .rays import scatter
from .stars import glints
from .timeline import sample


class Title:
    def __init__(
        self,
        title=TITLE,
        subtitle=SUBTITLE,
        font=None,
        caption=False,
        lights=True,
        calibrated=True,
        burst=True,
        line=True,
        resolution="1080p",
        sharpness=None,
        device="cpu",
    ):
        s = self.scale = raster_scale(resolution)
        self.width, self.height = WIDTH * s, HEIGHT * s
        self.sharpness = float(s - 1 if sharpness is None else sharpness)
        if not 0 <= self.sharpness <= 2:
            raise ValueError("sharpness 必须在 0 到 2 之间")
        self.accel = Accelerator(device)
        self.title = title
        self.subtitle = subtitle
        self.caption = caption
        self.lights = lights
        self.burst = burst
        self.line = line
        self.calibrated = calibrated
        self.reference = title == TITLE and font is None
        self._zoom = None
        self._projected = None
        self.plane = title_mask(title, font, sample=3 * s).astype("f") / 255.0
        self.flash_width = 1.0
        if not self.reference:
            columns = np.flatnonzero(self.plane.max(axis=0) > 0.15)
            if len(columns):
                self.flash_width = min(1.0, max(0.18, float(np.ptp(columns)) / (1842 * 3 * s)))
        self.sub = None
        self.low = None
        if subtitle:
            self.sub = (
                small_ink(DATA / "subtitle.png", s, self.sharpness)
                if subtitle == SUBTITLE
                else typeset(subtitle, None, 39 * s, 1480 * s).astype("f") / 255.0
            )
        if caption:
            if title == TITLE and subtitle == SUBTITLE:
                self.low = small_ink(DATA / "caption.png", s, self.sharpness)
            else:
                self.low = np.zeros((68 * s, 1500 * s), "f")
                for copy, hh, yy in [(title, 35, 39), (subtitle, 16, 11)]:
                    if copy:
                        m = typeset(copy, None, hh * s, 1460 * s)
                        h, w = m.shape
                        x, y = 750 * s - w // 2, yy * s - h // 2
                        self.low[y : y + h, x : x + w] = m / 255.0

    def _image(self, zoom):
        if zoom != self._zoom:
            self._projected = project(self.plane, zoom, scale=self.scale)
            self._zoom = zoom
        return self._projected

    @cached_property
    def _held(self):
        layer = np.zeros((ROWS * self.scale, self.width, 4), "f")
        normal(layer, self._image(1.0), sample(150), self.calibrated)
        if self.reference and self.calibrated:
            decay(layer, self._image(1.0), 150, self.accel)
        resolve_ink(layer, self._image(1.0), sample(150), self.sharpness)
        return layer

    def frame(self, n):
        """Return a straight 8-bit BGRA frame sampled on the selected output grid."""
        t = sample(n)
        s = self.scale
        out = np.zeros((self.height, self.width, 4), "uint8")
        if (n < 4 and not self.caption) or n >= 292:
            return out
        if 122 <= n < 242:
            a = self._held.copy()
        else:
            a = np.zeros((ROWS * s, self.width, 4), "f")
            if t.zoom:
                base = self._image(t.zoom)
                if self.burst and 39 <= n <= 43:
                    flash(a, t, self.calibrated, self.flash_width)
                    scatter(a, n)
                if n < 31 and self.calibrated:
                    illuminate(a, base, n, self.sharpness, self.accel)
                    if not self.reference:
                        # Keep unfamiliar strokes legible in the refracted material.
                        split = np.zeros_like(a)
                        shattered(split, base, t)
                        cv.addWeighted(split, 0.64, a, 0.36, 0.0, dst=a)
                elif n < 31:
                    shattered(a, base, t)
                else:
                    normal(a, base, t, self.calibrated, self.sharpness)
                    if self.calibrated and 31 <= n <= 34:
                        # Lingering dark facets during the rapid contraction.
                        fragments = np.zeros_like(a)
                        illuminate(fragments, base, n, self.sharpness, self.accel)
                        w = (0.94, 0.86, 0.76, 0.69)[n - 31]
                        if not self.reference:
                            w *= 0.48
                        cv.addWeighted(fragments, w, a, 1.0 - w, 0.0, dst=a)
                if self.burst and not 39 <= n <= 43:
                    flash(a, t, self.calibrated, self.flash_width)
                    scatter(a, n)
                if self.calibrated and self.reference and (self.burst or n >= 85):
                    if 44 <= n <= 64:
                        impact(a, base, n, self.accel)
                    elif 65 <= n < 74:
                        bright = a.copy()
                        impact(bright, base, n, self.accel)
                        decay(a, base, n, self.accel)
                        k = (n - 64) / 10.0
                        cv.addWeighted(a, k, bright, 1 - k, 0.0, dst=a)
                    elif 74 <= n < 282:
                        decay(a, base, n, self.accel)
                resolve_ink(a, base, t, self.sharpness)
        if 13 <= n <= 31 and self.title.strip():
            ridges(a, n, self._image(t.zoom))
        if self.lights:
            glints(a, n, self.calibrated)
        if self.line:
            ruler(a, t)
        if self.sub is not None and t.sub:
            stamp(a, self.sub, (960 * s, (828.5 - TOP) * s), t.sub)
        out[TOP * s : BOTTOM * s] = straight(a)
        self._caption(out, t)
        return out

    def _caption(self, out, t):
        if self.low is not None and t.caption:
            h, w = self.low.shape
            x, y = 960 * self.scale - w // 2, 1008 * self.scale - h // 2
            roi = out[y : y + h, x : x + w]
            roi[..., 3] = np.uint8(self.low * (255 * t.caption) + 0.5)
            roi[..., :3] = np.where(roi[..., 3:] != 0, 255, 0).astype("uint8")

    def caption_frame(self, n):
        out = np.zeros((self.height, self.width, 4), "uint8")
        self._caption(out, sample(n))
        return out
