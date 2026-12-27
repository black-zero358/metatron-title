"""Stroke response during the hold and exit. Shared across characters and frames."""

from functools import lru_cache

import cv2 as cv
import numpy as np

from bossfx.optics import closing
from bossfx.paint import DATA, TOP, WIDTH, blur, ease, kernel, sat
from bossfx.timeline import ramp, sample

from .material import predict


def footprint(plane, a, n):
    s = plane.shape[1] // WIDTH
    core = cv.dilate(plane, kernel(23, 33, s))
    m = ease(blur(core, 4.2 * s))
    if n >= 242:
        supported = cv.dilate(a[..., 3], kernel(25, 27, s))
        m *= ease(supported / 0.14)
    return m


def _maps(plane, n, k):
    pad = cv.copyMakeBorder(
        blur(plane, 0.88 * k), 28 * k, 28 * k, 32 * k, 32 * k, cv.BORDER_CONSTANT
    )
    haze = [blur(plane, s * k) for s in (3, 7, 15, 34)]
    facets = None
    if n >= 242:
        grid = closing(sample(n), k)
        dx = cv.Sobel(grid, cv.CV_32F, 1, 0, scale=k)
        dy = cv.Sobel(grid, cv.CV_32F, 0, 1, scale=k)
        facets = grid, dx, dy, blur(grid, 5.0 * k), blur(grid, 11.0 * k)
    return pad, haze, facets


def design(plane, a, n, y, x, maps=None, *, xp=np):
    k = plane.shape[1] // WIDTH
    pad, haze, facets = maps if maps is not None else _maps(plane, n, k)
    q = []
    for j in (-17, -8, -3, 0, 3, 8, 17):
        for i in (-17, -10, -6, -3, 0, 3, 6, 10, 17):
            q.append(pad[y + (28 + j) * k, x + (32 + i) * k])
    q.extend(h[y, x] for h in haze)
    for j in range(4):
        q.append(a[y, x, j])
    u = (x.astype("f") - (960 * k - 0.5)) / (960 * k)
    v = (y.astype("f") + TOP * k - (660 * k - 0.5)) / (140 * k)
    q.extend((u, v, xp.abs(u), xp.abs(v), u * v, u * u, v * v, xp.exp(-u * u * 63)))
    for k in (6.5, 13.6, 25.7, 51.2):
        q.extend([xp.cos(u * k), xp.sin(u * k)])
    for k in (4.0, 9.0):
        q.extend([xp.cos(v * k), xp.sin(v * k)])
    level = xp.full_like(u, max(0.0, (122 - n) / 57))
    q.extend((level, level * level, xp.full_like(u, max(0.0, (n - 241) / 39))))
    if n >= 242:
        f = sample(n)
        q.extend(g[y, x] for g in facets)
        q.append(xp.full_like(u, f.radius * 0.013))
    else:
        q.extend(
            [
                xp.ones_like(u),
                xp.zeros_like(u),
                xp.zeros_like(u),
                xp.ones_like(u),
                xp.ones_like(u),
                xp.ones_like(u),
            ]
        )
    return xp.stack(q).T


@lru_cache(maxsize=1)
def weights():
    with np.load(DATA / "decay.npz", allow_pickle=False) as z:
        return [(z[f"w{k}"].astype("f"), z[f"b{k}"].astype("f")) for k in range(4)]


def decay(a, plane, n, accel=None):
    ratio = ramp(
        n,
        (64, 0.0),
        (68, 0.30),
        (73, 0.87),
        (82, 0.89),
        (122, 0.88),
        (242, 0.88),
        (262, 0.91),
        (275, 0.81),
        (281, 0.33),
        (282, 0),
    )
    if not ratio:
        return
    s = plane.shape[1] // WIDTH
    mix = blur(footprint(plane, a, n), 2.34 * s) * ratio
    sy, sx = np.where(mix > 0.01)
    if not len(sy):
        return
    sy = sy.astype("i")
    sx = sx.astype("i")
    maps = _maps(plane, n, s)

    def build(xp, y, x, light, maps):
        return design(plane, light, n, y, x, maps, xp=xp)

    dst = predict(accel, a.shape, sy, sx, weights(), build, (a, maps), 72000)
    dst = blur(dst, 0.63 * s)
    # Confine the glow to existing strokes, particularly in the dark
    # channels between two islands during the diamond transition.
    coverage = a[..., 3]
    luminous = blur(coverage, 3.3 * s)
    limit = sat(0.01 + coverage * 0.77 + 1.5 * np.sqrt(luminous) + 0.5 * blur(coverage, 8.6 * s))
    dst *= sat(limit / np.maximum(0.001, dst[..., 3]))[..., None]
    a += mix[:, :, None] * (dst - a)
