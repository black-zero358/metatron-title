"""Four-point diffraction glints. Coordinates and envelopes are in the 60 Hz shot."""

import json
from functools import lru_cache

import numpy as np

from .paint import DATA, ROWS, TOP, WIDTH, blur, ease, put, sat

# x, y, horizontal and vertical radii, contact/peak/hold/release, material
# "k" = ink, "i" = refracting, "w" = hot glint, "h" = small white cross
INTRO = [
    (139, 696, 49, 140, 3, 5, 7, 10, "k"),
    (237, 795, 58, 166, 3, 5, 6, 9, "k"),
    (308, 663, 53, 118, 3, 5, 6, 9, "i"),
    (309, 587, 48, 72, 4, 6, 6, 8, "w"),
    (401, 585, 120, 148, 3, 5, 7, 11, "i"),
    (429, 619, 75, 133, 4, 6, 7, 12, "i"),
    (431, 584, 164, 147, 3, 5, 7, 14, "k"),
    (518, 659, 86, 102, 3, 5, 6, 10, "i"),
    (602, 652, 67, 142, 5, 8, 10, 14, "i"),
    (695, 681, 155, 146, 4, 6, 8, 14, "k"),
    (709, 535, 88, 116, 4, 6, 9, 15, "i"),
    (720, 729, 69, 114, 5, 8, 8, 11, "w"),
    (792, 805, 51, 84, 6, 8, 9, 11, "i"),
    (1331, 572, 108, 158, 3, 5, 7, 12, "k"),
    (1304, 576, 57, 63, 3, 4, 4, 5, "w"),
    (1320, 651, 169, 140, 4, 6, 7, 10, "k"),
    (1396, 788, 159, 135, 4, 6, 8, 12, "k"),
    (1457, 614, 125, 148, 3, 5, 6, 9, "i"),
    (1450, 636, 125, 153, 3, 5, 6, 10, "k"),
    (1482, 520, 64, 100, 3, 5, 6, 10, "i"),
    (1578, 594, 159, 149, 3, 5, 6, 11, "k"),
    (1838, 797, 44, 123, 4, 7, 9, 14, "k"),
    (1878, 739, 103, 110, 3, 5, 7, 10, "i"),
    (0, 775, 83, 62, 5, 8, 9, 13, "i"),
    (103, 631, 127, 83, 7, 9, 10, 14, "i"),
    (66, 700, 106, 84, 8, 9, 10, 13, "i"),
    (476, 630, 103, 67, 7, 10, 11, 13, "i"),
    (517, 631, 116, 81, 7, 10, 11, 14, "w"),
    (494, 587, 85, 108, 8, 9, 11, 15, "i"),
    (604, 595, 88, 118, 8, 10, 12, 17, "w"),
    (771, 631, 112, 135, 8, 10, 11, 14, "i"),
    (906, 539, 119, 84, 9, 11, 12, 16, "i"),
    (911, 755, 83, 134, 7, 10, 12, 15, "i"),
    (1012, 687, 82, 109, 7, 9, 11, 15, "i"),
    (1045, 767, 107, 115, 7, 9, 11, 14, "i"),
    (1061, 796, 121, 113, 7, 9, 10, 14, "i"),
    (1101, 730, 107, 104, 7, 10, 12, 14, "i"),
    (1151, 723, 96, 111, 7, 10, 13, 18, "i"),
    (1284, 424, 48, 47, 8, 9, 10, 11, "w"),
    (1321, 653, 126, 101, 10, 13, 14, 18, "k"),
    (1400, 545, 72, 148, 10, 13, 13, 18, "k"),
    (1471, 601, 95, 82, 8, 10, 11, 15, "i"),
    (1579, 590, 170, 166, 8, 11, 12, 15, "k"),
    (1678, 633, 108, 117, 10, 12, 14, 17, "w"),
    (1731, 579, 96, 146, 9, 11, 12, 16, "k"),
    (1735, 562, 75, 85, 10, 12, 13, 16, "i"),
    (314, 521, 119, 76, 23, 26, 28, 32, "i"),
    (747, 587, 91, 90, 23, 26, 27, 32, "w"),
    (711, 782, 80, 110, 19, 24, 27, 31, "w"),
    (871, 802, 86, 104, 31, 34, 36, 41, "k"),
    (253, 769, 89, 107, 30, 35, 39, 45, "i"),
    (360, 767, 95, 115, 32, 35, 36, 41, "i"),
    (624, 713, 91, 95, 30, 34, 36, 39, "i"),
    (862, 574, 97, 119, 30, 34, 37, 41, "k"),
    (1182, 609, 120, 108, 29, 33, 36, 40, "k"),
    (1128, 759, 61, 78, 32, 36, 37, 40, "i"),
    (1275, 762, 130, 124, 31, 34, 37, 42, "i"),
    (1385, 689, 52, 101, 32, 35, 36, 40, "k"),
    (1755, 693, 72, 147, 34, 36, 37, 40, "k"),
    (1827, 713, 78, 99, 34, 37, 37, 40, "k"),
    (1835, 533, 80, 102, 31, 35, 37, 40, "i"),
]


@lru_cache(maxsize=1)
def events():
    path = DATA / "glints.json"
    return INTRO + (json.loads(path.read_text(encoding="utf-8")) if path.exists() else [])


@lru_cache(maxsize=1)
def glass():
    return {
        int(key): np.asarray(v, "f") / 255
        for key, v in json.loads((DATA / "glass.json").read_text(encoding="utf-8")).items()
    }


def dispersive(u, v, seed):
    at = [-0.70, -0.44, -0.25, -0.15, -0.09, -0.04, 0.0, 0.04, 0.09, 0.15, 0.25, 0.44, 0.70]
    horizontal, vertical = glass()[seed]

    def reflect(s, curve):
        return np.stack([np.interp(s, at, p) for p in curve.T], axis=-1).astype("f")

    # Curvature at the crown bends the two orthogonal spectral ramps.
    x = u + v * (0.37 * np.sin(seed * 1.42))
    y = v + u * (0.52 * np.cos(seed * 2.05))
    hx = reflect(x, horizontal)
    hy = reflect(y, vertical)
    q = np.square(u)
    f = ((q + 0.0006) / (q + v * v + 0.0012))[:, :, None]
    pigment = hx * f + hy * (1.0 - f)
    fringes = np.sin(x * 43 + y * 24 + 0.6 * seed)
    chroma = np.stack([fringes, -0.3 * fringes, -fringes], axis=-1)
    return sat((pigment - 0.41) * 1.25 + 0.437 + chroma * 0.064)


def star(layer, x, y, rx, ry, material, opacity=1.0, seed=0):
    if rx < 1 or ry < 1 or opacity <= 0.006:
        return
    k = layer.shape[1] // WIDTH
    y -= TOP
    x0 = max(0, int((x - rx * 1.14 - 4) * k))
    x1 = min(WIDTH * k, int((x + rx * 1.14 + 5) * k))
    y0 = max(0, int((y - ry * 1.14 - 4) * k))
    y1 = min(ROWS * k, int((y + ry * 1.14 + 5) * k))
    if x0 >= x1 or y0 >= y1:
        return
    dst = layer[y0:y1, x0:x1]
    u = ((np.arange(x0, x1, dtype="f")[None, :] + 0.5) / k - x) / rx
    v = ((np.arange(y0, y1, dtype="f")[:, None] + 0.5) / k - y) / ry
    r = np.abs(u)
    s = np.abs(v)
    fade = ease((ROWS * k - np.arange(y0, y1, dtype="f")[:, None] - 1) / (22.0 * k))
    if material in ("k", "i"):
        # Reciprocal falloff gives long tapering rays. Thin secondaries
        # use the same profile without the swollen centre.
        p = 0.011 if max(rx, ry) / min(rx, ry) < 2.6 else 0.014
        if material == "k" and rx > 145:
            p = 0.004
        field = (r + 0.014) * (s + 0.014)
        a = ease((p * 1.28 - field) / (p * 0.64)) * ease((1.09 - np.maximum(r, s)) / 0.42)
        a = blur(a, 0.62 * k)
        if material == "k":
            core = np.exp(-r * rx * 1.04 - s * 2.2) + np.exp(-s * ry * 1.04 - r * 2.2)
            put(dst, sat(a * 0.89 + core * 0.74) * opacity * fade, (0.011, 0.004, 0.013))
        else:
            pigment = dispersive(u, v, seed)
            hot = np.exp(-s * ry * 0.92 - r * 3.4) + np.exp(-r * rx * 0.92 - s * 3.1)
            alpha = sat(a + 0.55 * hot) * opacity * fade
            rgb = np.concatenate([alpha[:, :, None] * pigment, alpha[:, :, None]], axis=2)
            dst *= 1 - alpha[:, :, None]
            dst += rgb
            put(dst, blur(sat(hot * 1.4) * opacity, 3.05 * k) * fade, (1.0, 0.976, 1.0))
        return
    # Narrow white cross with a bloom on both axes.
    halo = np.exp(-((r * 6.75) ** 2 + (s * 6.75) ** 2))
    rays = np.exp(-s * ry * 0.60 - r * 1.92) + np.exp(-r * rx * 0.67 - s * 1.83)
    drop = ease((1.09 - np.maximum(r, s)) / 0.5)
    a = sat((halo * 0.55 + rays * 1.26 + np.exp(-(r * r + s * s) * 7.0) * 0.093) * drop)
    put(dst, a * opacity * fade, (1.0, 0.942, 1.0))


def glints(layer, n, calibrated=True):
    if calibrated and 4 <= n <= 12:
        from .spark import reflections

        reflections(layer, n, INTRO)
        return
    for i, (x, y, rx, ry, start, peak, hold, stop, mat) in enumerate(events()):
        if n <= start or n >= stop:
            continue
        t = min(1.0, (n - start) / max(1, peak - start), (stop - n) / max(1, stop - hold))
        k = t**0.93
        op = min(1, t * 1.92) if mat in ("k", "i") else t
        if mat == "k" and (start > 25 or rx > 140):
            op *= 0.73
            k *= 0.68
        if mat == "k" and 44 <= n < 58:
            op *= 0.54
            k *= 0.79
        if mat == "i" and n >= 29:
            op *= 0.66
            k *= 0.84
        if mat == "h":
            k *= 0.86
            op *= 0.63
        star(layer, x, y, rx * k, ry * k, mat, op, i)
