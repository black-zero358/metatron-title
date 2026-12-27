"""Render an iridescent four-point reflection from two fitted ribbon profiles."""

from functools import lru_cache
import numpy as np
import cv2 as cv
from .paint import WIDTH, TOP, ROWS, DATA, ease, sat, over


@lru_cache(maxsize=1)
def profiles():
    with np.load(DATA / "stars.npz", allow_pickle=False) as bank:
        return {name: bank[name].astype("f") for name in bank.files}


def ribbon(keys, axis, lateral, ink=False):
    s = np.linspace(-1.0, 1.0, len(keys), dtype="f")
    knots = np.sign(s) * np.abs(s) ** 1.6 * 1.2
    channels = [np.interp(axis, knots, p).astype("f") for p in keys.T]
    center, w, brightness, b, g, r = channels
    dist = np.abs((lateral - center) / np.maximum(w * (0.83 if ink else 0.88), 0.6))
    a = sat(brightness * (1.16 if ink else 1.12) * np.exp(-0.49 * dist ** (4.7 if ink else 3.65)))
    return cv.merge([a * b, a * g, a * r, a])


def reflections(layer, n, events):
    s = layer.shape[1] // WIDTH
    for index, (x, y, rx, ry, start, peak, hold, stop, material) in enumerate(events):
        if not start < n < stop:
            continue
        rate = min(1.0, (n - start) / (peak - start), (stop - n) / (stop - hold))
        size = 0.42 + 0.58 * rate
        rx *= size
        ry *= size
        y -= TOP
        x0 = max(0, int((x - rx * 1.23) * s))
        x1 = min(WIDTH * s, int((x + rx * 1.23 + 1) * s))
        y0 = max(0, int((y - ry * 1.23) * s))
        y1 = min(ROWS * s, int((y + ry * 1.23 + 1) * s))
        dx = (np.arange(x0, x1, dtype="f")[None, :] + 0.5) / s - x
        dy = (np.arange(y0, y1, dtype="f")[:, None] + 0.5) / s - y
        hx, hy = profiles()[f"star_{n}_{index}"]
        h = ribbon(hx, dx / rx, dy, material == "k")
        v = ribbon(hy, dy / ry, dx, material == "k")
        born = np.where(h[:, :, 3:] >= v[:, :, 3:], h, v)
        result = cv.GaussianBlur(born, (0, 0), 0.49 * s)
        result *= ease((ROWS - 0.5 / s - y - dy) / 23)[:, :, None]
        dst = layer[y0:y1, x0:x1]
        dst[:] = over(dst, result)
