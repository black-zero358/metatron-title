"""A small fitted material for the 22 refracted frames, evaluated on glyphs.
It sees the local stencil of the new ink, phases within the repeating crystal
grid and lens coordinates. There is no input texture from the original film.
"""

from functools import lru_cache

import cv2 as cv
import numpy as np

from .paint import DATA, WIDTH, blur, ease, sat, kernel
from .timeline import ramp


def support(ink, n):
    margin = 75 if n < 17 else 55 if n < 27 else 34
    return cv.dilate(ink, kernel(39, 2 * margin + 1, ink.shape[1] // WIDTH)) > 0.05


def dimensions(n):
    px = ramp(n, (13, 282), (14, 215), (15, 192), (16, 174), (17, 162), (18, 160))
    return px, px * 1.126


def _stencil(ink, s):
    return cv.copyMakeBorder(blur(ink, 1.5 * s), 32 * s, 32 * s, 96 * s, 96 * s, cv.BORDER_CONSTANT)


def features(ink, n, y, x, padded=None):
    """Local ink samples and phases of the two crossing lattice directions."""
    s = ink.shape[1] // WIDTH
    dx, dy = dimensions(n)
    xx = (x.astype("f") + 0.5) * np.float32(2 * np.pi / (dx * s))
    yy = (y.astype("f") + 0.5) * np.float32(2 * np.pi / (dy * s))
    q = [np.sin(xx), np.cos(xx), np.sin(yy), np.cos(yy)]
    for phase in (xx + yy, xx - yy):
        for k in (1, 2, 4, 8):
            q.extend((np.sin(phase * k), np.cos(phase * k)))
    # Signed distances to ink in a row, sampled along the refraction axis.
    k = 1.16 if n < 18 else 1.0 if n < 27 else 0.8
    if padded is None:
        padded = _stencil(ink, s)
    yp = y + 32 * s
    xp = x + 96 * s
    for i in range(-54, 55, 4):
        q.append(padded[yp, xp + round(i * k) * s])
    for j in (-12, -5, 5, 12):
        for i in (-30, -15, 0, 15, 30):
            q.append(padded[yp + j * s, xp + round(i * k) * s])
    # A slightly larger horizontal footprint resolves the tails of the split.
    for i in (-76, -68, -61, 61, 68, 76):
        q.append(padded[yp, xp + i * s])
    for i in (0, 8, -8, 24, -24, 48):
        q.append(padded[yp, xp + i * s])
    # Edge slopes around each spectral lobe and the repeated diamond corners.
    for j in (-4, 4):
        for i in (-20, -12, -6, 6, 12, 20):
            q.append((padded[yp + j * s, xp + i * s] - padded[yp, xp + i * s]) * 0.75)
    for phase in (xx + yy, xx - yy):
        q.append(np.arcsin(np.cos(phase)))
        q.append(np.arcsin(np.sin(phase)))
    # The lens splits differently at the optical axis and on its periphery.
    # Phase alone aliases the left, centre and right exposures together.
    u = (x.astype("f") - (960 * s - 0.5)) / (960.0 * s)
    v = (y.astype("f") - (340 * s - 0.5)) / (350.0 * s)
    q.extend((u, v, u * u, v * v, u * v, np.abs(u), np.abs(v), np.exp(-6.0 * u * u)))
    for j in (-25, 25):
        for i in (-52, -36, -18, 0, 18, 36, 52):
            q.append(padded[yp + j * s, xp + i * s])
    for j in (-18, 18):
        for i in (-42, -26, -10, 10, 26, 42):
            q.append(padded[yp + j * s, xp + i * s])
    for i in (-8, -4, -2, 2, 4, 8):
        q.append(padded[yp + i * s, xp])
    for phase in (xx * 0.5, yy * 0.5, (xx + yy) * 0.5, (xx - yy) * 0.5):
        q.extend((np.sin(phase), np.cos(phase)))
    return np.stack(q, axis=1)


@lru_cache(maxsize=22)
def weights(n):
    with np.load(DATA / "prism.npz", allow_pickle=False) as bank:
        return [(bank[f"w{n}_{j}"].astype("f"), bank[f"b{n}_{j}"].astype("f")) for j in range(4)]


def forward(feat, params):
    feat = np.ascontiguousarray(feat[:, : params[0][0].shape[0]])
    for i, (w, b) in enumerate(params):
        feat = feat @ w
        feat += b
        if i < 3:
            np.maximum(0.0, feat, out=feat)
    return sat(feat)


def illuminate(img, ink, n, sharpness=0.0):
    s = ink.shape[1] // WIDTH
    padded = _stencil(ink, s)
    params = weights(n)
    sy, sx = np.where(support(ink, n))
    sy = sy.astype(np.int32)
    sx = sx.astype(np.int32)
    for a in range(0, len(sy), 80000):
        y, x = sy[a : a + 80000], sx[a : a + 80000]
        b = forward(features(ink, n, y, x, padded), params)
        b[:, :3] = np.minimum(b[:, :3], b[:, 3:4])
        img[y, x] = b
    img *= ease((img[:, :, 3:4] - 0.045) / 0.22)
    # Very slight low-pass footage response on hard spectral transitions.
    img[:] = blur(img, 0.62 * s / (1 + 0.45 * sharpness))


@lru_cache(maxsize=1)
def _ridges():
    import json

    return json.loads((DATA / "facets.json").read_text(encoding="utf-8"))


def ridges(surface, n, ink):
    """Rasterize the measured specular linework as tapered polygons."""
    from .paint import TOP

    s = ink.shape[1] // WIDTH
    detail = np.zeros(surface.shape, "uint8")
    for x0, y0, x1, y1, b, g, r, opacity in _ridges().get(str(n), []):
        x, y = x1 - x0, y1 - y0
        length = max(1.0, (x * x + y * y) ** 0.5)
        taper = 0.47 + min(0.75, length * 0.009)
        nx, ny = -y / length * taper, x / length * taper
        pts = np.array(
            [
                (x0 - 0.10 * x, y0 - 0.10 * y),
                (x0 + 0.50 * x + nx, y0 + 0.50 * y + ny),
                (x1 + 0.15 * x, y1 + 0.15 * y),
                (x0 + 0.50 * x - nx, y0 + 0.50 * y - ny),
            ]
        )
        pts[:, 1] -= TOP
        if s > 1:
            pts = (pts + 0.5) * s - 0.5
        cv.fillConvexPoly(
            detail,
            np.round(pts * 16).astype("int32"),
            (b, g, r, opacity),
            lineType=cv.LINE_AA,
            shift=4,
        )
    a = detail[:, :, 3:4].astype("f") / 255
    a *= cv.dilate(ink, kernel(139, 119, s))[:, :, None]
    surface *= 1 - a
    surface[:, :, :3] += detail[:, :, :3] * (a / 255)
    surface[:, :, 3:] += a
