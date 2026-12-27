"""Solve for large-scale RGB light emission in the 49 impact exposures.
The low pass precedes sampling on the 96 x 32 grid (20 px spacing). The fit
ignores opaque strokes. It requires no video input during actual rendering.
"""

from source import CACHE, DATA, read_raw
from plate import Plate, x, y
from bossfx.paint import ease, sat
import cv2 as cv
import numpy as np
from bossfx.engine import Title
from bossfx.layers import apply_shade
from bossfx.paint import TOP, BOTTOM, blur


def gain(r, p, t, n):
    bg = apply_shade(p.frame(n), n)[TOP:BOTTOM].astype("f") / 255.0
    fg = t.frame(n)[TOP:BOTTOM].astype("f") / 255.0
    pred = fg[:, :, :3] * fg[:, :, 3:] + bg * (1 - fg[:, :, 3:])
    target = r[n, TOP:BOTTOM].astype("f") / 255.0
    # A screen-transfer fit in the space surrounding the ink. Nearly opaque
    # black and white strokes carry no useful information on incident light.
    mask = (1.0 - fg[:, :, 3:]) ** 1.15
    delta = target - pred
    headroom = 1.0 - pred
    num = blur((delta * mask) * headroom, 16)
    den = blur(headroom * headroom * mask, 16)
    mean = sat(np.sum(num, axis=2) / (0.012 + np.sum(den, axis=2)))
    chroma = blur((delta - 0.42 * delta.mean(2, keepdims=True)) * mask, 16)
    chroma /= np.maximum(0.14, blur(mask[:, :, 0], 16))[:, :, None]
    diff = chroma - chroma.mean(2, keepdims=True)
    level = mean[:, :, None]
    k = sat(level * 1.14 + diff * 1.57)
    k *= ease((mean - 0.026) / 0.164)[:, :, None]
    k *= ease((y[TOP:BOTTOM] - 331) / 83)[:, :, None] * ease((954 - y[TOP:BOTTOM]) / 85)[:, :, None]
    if n < 39:
        k *= (
            ease((790 - np.abs(x - 960)) / 270)
            * ease((y[TOP:BOTTOM] - 455) / 103)
            * ease((854 - y[TOP:BOTTOM]) / 117)
        )[:, :, None]
    if n > 64:
        k *= float(ease((80 - n) / 15))
    return cv.resize(k, (96, 32), interpolation=cv.INTER_AREA)


if __name__ == "__main__":
    r = read_raw()
    p = Plate(r)
    t = Title(burst=False, lights=False)
    levels = []
    for n in range(31, 80):
        levels.append(gain(r[12:], p, t, n))
        if n % 10 == 0:
            print(n, flush=True)
    levels = np.array(levels)
    np.save(DATA / "lightfield.npy", np.uint8(255 * levels + 0.5))
    cv.imwrite(
        str(CACHE / "gains.png"),
        np.uint8(np.vstack([np.hstack(list(levels[i : i + 7])) for i in range(0, 49, 7)]) * 255),
    )
