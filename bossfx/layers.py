"""Optional cool scrim, layer routing, and preview backdrops."""

from functools import lru_cache

import numpy as np

from .paint import BOTTOM, HEIGHT, TOP, WIDTH, grid, composite, ease, straight
from .timeline import sample


@lru_cache(maxsize=2)
def veil(scale=1):
    # A soft super-Gaussian in screen space. Fitted in the spaces between
    # strokes. Independent of letters, camera and the preview background.
    _, Y, U, _ = grid(scale)
    v = np.abs((Y - 708) / 168)
    q = U**2
    a = (0.415 + 0.341 * np.exp(-q / 757**2)) * np.exp(-(v**3.03))
    a *= ease((BOTTOM - Y) / 75) * ease((Y - TOP) / 75)
    c = (
        np.array([135, 62, 64], dtype="f")
        - np.array([57, 31, 39], dtype="f") * (q / 960**2)[:, :, None]
    )
    c = c + np.array([14, 18, 6], dtype="f") * (v**1.5)[:, :, None]
    return np.uint8(np.clip(c + 0.5, 0, 255)), a * 255.0


def shade(n, scale=1):
    """Return just the optional blue-violet dimming layer, in straight BGRA."""
    result = np.zeros((HEIGHT * scale, WIDTH * scale, 4), "uint8")
    k = sample(n).shade
    if k:
        color, base = veil(scale)
        band = result[TOP * scale : BOTTOM * scale]
        band[:, :, 3] = np.uint8(base * k + 0.5)
        band[:, :, :3] = color
        band[band[:, :, 3] == 0] = 0
    return result


def separate(effect, layer):
    if layer == "both":
        return effect
    out = np.zeros_like(effect)
    scale = effect.shape[1] // WIDTH
    top, bottom = TOP * scale, BOTTOM * scale
    if layer == "title":
        out[top:bottom] = effect[top:bottom]
    elif layer == "caption":
        out[bottom:] = effect[bottom:]
    else:
        raise ValueError(layer)
    return out


@lru_cache(maxsize=2)
def neutral(scale=1):
    y, x = np.ogrid[: HEIGHT * scale, : WIDTH * scale]
    if scale != 1:
        x = (x + 0.5) / scale - 0.5
        y = (y + 0.5) / scale - 0.5
    mid = np.exp(-(((y - 612.0) / 392.0) ** 2) - ((x - 960.0) / 1090.0) ** 2)
    return np.uint8(np.array([23, 15, 10]) + mid[..., None] * np.array([77, 40, 27]))


def apply_shade(base, n):
    if not sample(n).shade:
        return base
    result = base.copy()
    scale = base.shape[1] // WIDTH
    band = slice(TOP * scale, BOTTOM * scale)
    result[band] = composite(base[band], shade(n, scale)[band])
    return result


def flatten(effect, n):
    """Combine the original alpha layers into one straight BGRA plate."""
    if not sample(n).shade:
        return effect
    scale = effect.shape[1] // WIDTH
    band = slice(TOP * scale, BOTTOM * scale)
    back = shade(n, scale)[band].astype("f") / 255
    front = effect[band].astype("f") / 255
    a = front[:, :, 3:4]
    b = back[:, :, 3:4] * (1.0 - a)
    premul = np.concatenate([a * front[:, :, :3] + b * back[:, :, :3], a + b], axis=2)
    result = effect.copy()
    result[band] = straight(premul)
    return result
