"""Anisotropic response of a moving edge. Table axes = frame, edge normal,
signed distance from ink. Content and kerning are not part of the table.
"""

from functools import lru_cache

import cv2 as cv
import numpy as np

from .paint import DATA, WIDTH, blur, offset, sat
from .timeline import ramp


def distance_field(plane):
    s = plane.shape[1] // WIDTH
    outside = (plane < 0.5).astype("uint8")
    # Subpixel approximation at the boundary of an antialiased stroke.
    d = cv.distanceTransform(outside, cv.DIST_L2, 5) - cv.distanceTransform(
        1 - outside, cv.DIST_L2, 5
    )
    edge = cv.GaussianBlur(plane, (0, 0), 0.82)
    corrected = (0.5 - edge) * 2.57
    d = np.where(np.abs(d) <= 1.0, corrected, d - np.sign(d) * 0.5).astype("f")
    gx = cv.Sobel(d, cv.CV_32F, 1, 0, ksize=3) * 0.125
    gx = cv.GaussianBlur(gx, (0, 0), 1.5 * s)
    if s > 1:
        d /= s
    return d, np.clip(gx, -1, 1)


@lru_cache(maxsize=1)
def table():
    return np.load(DATA / "profiles.npy", allow_pickle=False).astype("f")


@lru_cache(maxsize=2)
def shoulder(s=1):
    """Optical density across the frame. Three bands from the stem outwards."""
    samples = [
        [
            1.02,
            1.04,
            1.21,
            1.07,
            1.06,
            0.97,
            0.9,
            1.13,
            1.23,
            1.05,
            1.02,
            1.04,
            1.18,
            1.19,
            1.13,
            1.29,
            1.29,
            1.25,
            1.36,
            1.21,
            1.18,
            1.25,
            1.19,
            1.09,
            1.06,
            1.19,
            1.14,
            1.08,
            1.11,
            1.06,
            1.03,
            1.09,
            0.94,
            0.91,
            1.12,
            1.04,
            1.13,
            1.2,
            1.11,
            0.97,
        ],
        [
            0.76,
            0.99,
            1.35,
            1.06,
            0.97,
            0.88,
            0.85,
            1.06,
            0.98,
            0.92,
            0.91,
            0.89,
            1.03,
            1.09,
            1.16,
            1.28,
            1.3,
            1.29,
            1.34,
            1.22,
            1.23,
            1.35,
            1.11,
            1.01,
            1.05,
            1.28,
            1.33,
            1.08,
            0.93,
            0.82,
            0.84,
            0.89,
            0.98,
            0.89,
            0.94,
            0.87,
            1.02,
            1.29,
            1.08,
            0.76,
        ],
        [
            0.72,
            0.92,
            1.32,
            1.15,
            1.01,
            0.94,
            0.84,
            0.89,
            0.92,
            0.87,
            0.89,
            0.89,
            0.91,
            0.87,
            1.0,
            1.31,
            1.14,
            1.09,
            1.13,
            1.16,
            1.27,
            1.19,
            1.01,
            0.93,
            0.92,
            1.12,
            1.1,
            1.0,
            0.88,
            0.73,
            0.82,
            0.88,
            0.91,
            0.8,
            0.96,
            1.03,
            1.05,
            1.01,
            0.93,
            0.78,
        ],
    ]
    q = cv.resize(np.array(samples, "f"), (WIDTH * s, 3), interpolation=cv.INTER_CUBIC)
    return q[:, None, :]


def expose(shaded, d, n):
    if n < 58:
        return shaded
    inner, edge, outer = shoulder(d.shape[1] // WIDTH)
    t = ramp(n, (58, 0), (71, 0.58), (83, 0.91), (104, 1.0), (245, 1.0), (263, 0.86), (282, 0.58))
    power = inner + (edge - inner) * sat((d - 0.7) * 0.45) + (outer - edge) * sat((d - 3.0) * 0.265)
    power = 1.0 + (power - 1.0) * t
    opacity = shaded[:, :, 3]
    change = 1.0 - (1.0 - sat(opacity)) ** power - opacity
    extra = change / np.maximum(1.0 - opacity, 0.0002)
    shaded += (1.0 - shaded) * cv.merge([extra] * 4)
    return np.clip(shaded, 0, 1, out=shaded)


def coating(plane, n):
    if not np.max(plane) > 0.5:
        return np.zeros((*plane.shape, 4), "f")
    s = plane.shape[1] // WIDTH
    d, gx = distance_field(plane)
    # Interpolate edges continuously by their normals, avoiding seams on curves.
    tex = table()[min(n, 242) - 31]
    sy = (gx + 1.0) * 0.5
    sx = np.clip(d + 8.0, 0.0, tex.shape[1] - 1.0)
    shaded = cv.remap(tex, sx, sy, cv.INTER_LINEAR, borderMode=cv.BORDER_REPLICATE)
    if 31 <= n <= 38:
        shaded *= 0.54 + 0.46 * shaded[:, :, 3:4]
    if 44 <= n <= 72:
        # Near the flash the blue channel of the background itself clips.
        # Use one transmission estimate instead of dividing by near-zero
        # headroom independently for each of the three primaries.
        t = min(1.0, (73.0 - n) / 10.0)
        b, g, r, a = cv.split(shaded)
        k = sat(0.15 * b + 0.49 * g + 0.31 * r + 0.10 * a)
        edge = k * (1 - k)
        spec = cv.merge([k, k - edge * 0.23, k - edge * (0.18 + 0.18 * gx), k])
        shaded = cv.addWeighted(spec, t, shaded, 1.0 - t, 0)
        shaded = cv.GaussianBlur(shaded, (0, 0), (0.48 + t * 1.25) * s)
    # Reduce bisector artefacts in the negative space between two close stems.
    # A small, deterministic amount of uneven refraction breaks very long
    # vertical edges. Its scale is less than a pixel during the hold.
    h, w = plane.shape
    y = np.arange(h, dtype="f")[:, None]
    x = np.arange(w, dtype="f")[None, :]
    if s > 1:
        x = (x + 0.5) / s - 0.5
        y = (y + 0.5) / s - 0.5
    amplitude = 0.32 if n <= 38 else (0.65 if n < 65 else (0.34 if n < 95 else 0.165))
    if 44 <= n < 75:
        # Red and cyan diverge horizontally, pink and blue along the verticals.
        t = min(1.0, (75.0 - n) / 14.0)
        split = s * t * (5.95 if n < 52 else 4.3)
        core = shaded[:, :, 3]
        glare = 1.0 - np.power(1.0 - sat(core), 1.38)
        red = cv.warpAffine(glare, np.float32([[1, 0, -split], [0, 1, split * 0.43]]), (w, h))
        blue = cv.warpAffine(glare, np.float32([[1, 0, split], [0, 1, split * 0.55]]), (w, h))
        r = glare * 0.19 + red * 0.81
        b = glare * 0.17 + blue * 0.83
        g = glare
        alpha = np.maximum(np.maximum(r, b), g)
        b = np.maximum(b, 0.79 * r)
        g = sat(g - 0.29 * (alpha - g))
        spectrum = cv.merge([b, g, r, alpha])
        shaded = cv.addWeighted(spectrum, t * 0.83, shaded, 1.0 - t * 0.83, 0)
    # Secondary red and cyan exposures are most apparent on the centre T.
    # Each follows a displaced copy of the new ink, even for replacement text.
    power = ramp(
        n,
        (31, 0.40),
        (35, 0.21),
        (38, 0.087),
        (44, 0.91),
        (53, 0.87),
        (62, 0.74),
        (70, 0.54),
        (79, 0.47),
        (95, 0.31),
        (130, 0.18),
        (209, 0.144),
        (242, 0.061),
    )
    shift = ramp(
        n, (31, 6), (38, 3), (44, 13.2), (54, 12.5), (66, 9.8), (86, 7.0), (130, 5.9), (242, 4.1)
    )
    lateral = 0.36 + 0.64 * np.exp(-(((x - 960) / 264.0) ** 2))
    z = blur(plane, (3.8 if n >= 44 else 2.7) * s)
    shift *= s
    warm = offset(z, -shift, shift * 0.12) * power * lateral
    cold = offset(z, shift, shift * 0.27) * power * lateral
    a = np.maximum(warm, cold)
    tint = cv.merge(
        [np.maximum(0.77 * warm, cold), 0.29 * warm + 0.67 * cold, np.maximum(warm, 0.27 * cold), a]
    )
    tint *= cv.merge([1.0 - shaded[:, :, 3]] * 4)
    shaded += tint
    rx = np.sin(x * 0.149 + y * 0.41 + n * 0.34) + 0.48 * np.cos(y * 1.55 + x * 0.31 + n * 0.85)
    ry = np.sin(x * 0.45 - y * 0.16 - n * 0.23) + 0.44 * np.sin(x * 1.5 - y * 0.45)
    noise = np.random.default_rng(5678 + n).standard_normal(
        (h // (5 * s), w // (7 * s), 2), dtype="f"
    )
    drift = cv.resize(noise, (w, h), interpolation=cv.INTER_CUBIC)
    rx += drift[:, :, 0] * 1.41
    ry += drift[:, :, 1] * 1.23
    if s > 1:
        x = (x + 0.5) * s - 0.5
        y = (y + 0.5) * s - 0.5
        amplitude *= s
    shaded = cv.remap(shaded, x + amplitude * 0.71 * rx, y + amplitude * 0.74 * ry, cv.INTER_LINEAR)
    if n > 75:
        # Preserve the thin, straight blackletter stems under the soft light.
        crisp = cv.merge([plane] * 4)
        shaded += crisp * (1 - shaded) * 0.53
    return expose(sat(cv.GaussianBlur(shaded, (0, 0), 0.55 * s)), d, n)
