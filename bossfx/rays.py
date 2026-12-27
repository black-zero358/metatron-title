"""Fine caustics running diagonally out from the moment of inversion."""

from functools import lru_cache

import cv2 as cv
import numpy as np

from .paint import ROWS, TOP, WIDTH, grid, ease, offset, sat
from .timeline import ramp


def stripe(dst, left, right, intercept, slope, spread, opacity, feather):
    if opacity <= 0:
        return
    # Store each streak as its axis, half-width and colour offsets.
    s = dst.shape[1] // WIDTH
    _, Y, _, _ = grid(s)
    pad = round(spread * 4 + 8)
    xa = max(0, int(left * s))
    xb = min(WIDTH * s, int(right * s))
    x = (np.arange(xa, xb, dtype="f")[None, :] + 0.5) / s
    level = intercept + slope * x
    ya = max(0, int(level.min() * s) - (TOP + pad) * s)
    yb = min(ROWS * s, int(level.max() * s) - (TOP - pad) * s + 1)
    if ya >= yb:
        return
    y = Y[ya:yb]
    w = opacity * ease((x - left) / feather) * ease((right - x) / feather)
    w = w * ease((y - TOP) / 47) * ease((TOP + ROWS - y) / 37)
    d = (y - level) / spread

    # Diffracted cyan and gold fringes on opposite sides of the ray.
    def band(phase):
        return sat(
            w * (np.exp(-0.5 * (d - phase) ** 2) + 0.24 * np.exp(-0.125 * (d - phase * 2) ** 2))
        )

    tint = cv.merge([band(-0.45), band(-0.06), band(0.34)])
    area = dst[ya:yb, xa:xb]
    area[:, :, :3] += (1.0 - area[:, :, :3]) * tint
    area[:, :, 3] += (1.0 - area[:, :, 3]) * np.max(tint, axis=2)


@lru_cache(maxsize=2)
def rays(s=1):
    _, Y, U, V = grid(s)
    # Nonuniform radial streaks at the edge of the overexposed lettering.
    # Angular phase remains locked to the vanishing point.
    theta = np.arctan2(V + 14, U)
    energy = np.zeros_like(theta)
    rng = np.random.default_rng(724)
    for i in [12, 23, 38, 67, 99, 154, 255]:
        energy += np.sin(i * theta + rng.uniform(-np.pi, np.pi))
    energy = sat((energy + 1.0) * 0.24) ** 2
    env = np.exp(-(((V + 101) / 115.0) ** 2) - (U / 619.0) ** 4) * ease((-V - 3) / 81.0)
    env *= ease(np.abs(U) / 156) * ease((Y - TOP) / 87)
    spark = cv.GaussianBlur(env * energy, (0, 0), 1.82 * s)
    return cv.merge([spark, offset(spark, -1.4 * s), offset(spark, 2.4 * s)])


def scatter(layer, n):
    if not 31 <= n <= 85:
        return
    k = ramp(
        n,
        (31, 0.03),
        (37, 0.083),
        (40, 0.24),
        (44, 0.54),
        (48, 0.46),
        (55, 0.22),
        (64, 0.04),
        (68, 0),
    )
    if k:
        rgb = rays(layer.shape[1] // WIDTH) * k
        alpha = np.max(rgb, axis=2)
        layer[:, :, :3] += rgb * (1.0 - layer[:, :, :3])
        layer[:, :, 3] += (1.0 - layer[:, :, 3]) * alpha
    if n < 40:
        return
    top = ramp(
        n, (42, 0), (46, 0.3), (48, 0.92), (51, 0.90), (60, 0.68), (71, 0.47), (78, 0.28), (84, 0)
    )
    below = ramp(n, (43, 0), (46, 0.47), (49, 0.88), (52, 1.0), (64, 0.81), (77, 0.74), (85, 0))
    firing = ramp(n, (41, 0), (45, 0.6), (49, 1.0), (55, 0.95), (65, 0.88), (74, 0.49), (82, 0))
    length = ramp(n, (45, 580), (48, 574), (53, 416), (60, 320), (82, 285))
    stripe(layer, -256, length, 193.3, 0.519, 2.12, top, 163)
    stripe(layer, 1920 - length * 1.36, 2210, 941.0, -0.263, 5.25, top * 0.96, 283)
    stripe(layer, 1920 - length * 1.15, 2160, 452.0, 0.249, 3.08, below, 219)
    stripe(layer, -334, length * 1.12, 881.0, -0.265, 10.8, top * 0.50, 243)
    stripe(
        layer, -120, 366, 965.0, -0.292, 2.8, ramp(n, (40, 0), (43, 0.73), (48, 0.36), (53, 0)), 137
    )
    stripe(layer, -270, 403, 660.0, 0.0, 3.6, firing * 0.86, 373)
    stripe(layer, 1920 - 327, 2110, 662.0, -0.0017, 2.82, firing * 0.52, 299)
