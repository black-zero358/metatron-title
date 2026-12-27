"""Shared spectral response of the overexposed contours at F044 through F073."""

from functools import lru_cache
import numpy as np
import cv2 as cv
from bossfx.paint import TOP, DATA, WIDTH, blur, ease, sat, kernel
from bossfx.timeline import ramp


def footprint(ink):
    s = ink.shape[1] // WIDTH
    close = cv.dilate(ink, kernel(53, 71, s))
    return ease(blur(close, 6.1 * s))


def _maps(plane, k):
    # Neighbouring strokes act as additional, directional light sources.
    pad = cv.copyMakeBorder(blur(plane, 1.45 * k), 40 * k, 40 * k, 52 * k, 52 * k, cv.BORDER_CONSTANT)
    return pad, [blur(plane, s * k) for s in (3.8, 8, 17, 34, 58)]


def design(plane, light, n, y, x, maps=None):
    k = plane.shape[1] // WIDTH
    pad, haze = maps if maps is not None else _maps(plane, k)
    q = []
    for offy in (-18, -9, -4, 0, 4, 9, 18):
        for offx in (-24, -12, -6, 0, 6, 12, 24):
            q.append(pad[y + (40 + offy) * k, x + (52 + offx) * k])
    q.extend(h[y, x] for h in haze)
    for i in range(4):
        q.append(light[y, x, i])
    u = (x.astype("f") - (960 * k - 0.5)) / (960 * k)
    v = (y.astype("f") + TOP * k - (660 * k - 0.5)) / (182 * k)
    q.extend(
        [u, v, np.abs(u), np.abs(v), u * v, u * u, v * v, np.exp(-(u**2) * 78), np.exp(-(u**2) * 560)]
    )
    theta = np.arctan2((v * 182 + 36), u * 960)
    for k in (2, 6, 15, 30, 49, 76, 120):
        q.extend([np.cos(k * theta), np.sin(k * theta)])
    for k in (5.2, 14.7, 33.8, 76.7):
        q.extend([np.cos(k * u), np.sin(k * u)])
    for k in (5.2, 14.7):
        q.extend([np.cos(k * v), np.sin(k * v)])
    t = np.full_like(u, (n - 44) / 29)
    q.extend([t, t * t, np.exp(-t * 7.0)])
    for k in (3.1, 8.0, 17.0):
        q.extend([np.cos(k * t), np.sin(k * t)])
    return np.stack(q, axis=1)


@lru_cache(maxsize=1)
def weights():
    with np.load(DATA / "impact.npz", allow_pickle=False) as z:
        return [(z[f"w{k}"].astype("f"), z[f"b{k}"].astype("f")) for k in range(4)]


def impact(a, plane, n):
    if not 44 <= n <= 73:
        return
    ratio = ramp(n, (44, 0.98), (51, 0.97), (59, 0.89), (64, 0.76), (69, 0.49), (74, 0.0))
    mix = footprint(plane) * ratio
    sy, sx = np.where(mix > 0.005)
    if not len(sy):
        return
    sy = sy.astype("i")
    sx = sx.astype("i")
    s = plane.shape[1] // WIDTH
    maps = _maps(plane, s)
    out = np.zeros_like(a)
    for i in range(0, len(sy), 62000):
        h = design(plane, a, n, sy[i : i + 62000], sx[i : i + 62000], maps)
        for w, b in weights():
            h = h @ w
            h += b
            np.maximum(h, 0.0, out=h)
        h = sat(h)
        out[sy[i : i + 62000], sx[i : i + 62000], :3] = h
        out[sy[i : i + 62000], sx[i : i + 62000], 3] = np.max(h, axis=1)
    out = blur(out, 0.76 * s)
    a += mix[:, :, None] * (out - a)
