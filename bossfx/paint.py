"""Compositing in display-referred BGR, internal pixels are premultiplied BGRA."""

from functools import lru_cache
from pathlib import Path

import cv2 as cv
import numpy as np

DATA = Path(__file__).resolve().parent.parent / "assets"
WIDTH, HEIGHT = 1920, 1080
TOP, BOTTOM = 320, 960
ROWS = BOTTOM - TOP
X = np.arange(WIDTH, dtype=np.float32)[None, :] + 0.5
Y = np.arange(TOP, BOTTOM, dtype=np.float32)[:, None] + 0.5
U, V = X - 960, Y - 660


def raster_scale(resolution):
    """Scale of the output grid relative to the 1920x1080 composition."""
    key = str(resolution).strip().lower().replace("×", "x")
    if key in ("1080p", "1920x1080"):
        return 1
    if key in ("4k", "2160p", "3840x2160", "uhd"):
        return 2
    raise ValueError("可用的分辨率为 1080p 或 4k")


@lru_cache(maxsize=2)
def grid(scale=1):
    """Pixel centres in composition coordinates, including the vertical band offset."""
    if scale == 1:
        return X, Y, U, V
    x = (np.arange(WIDTH * scale, dtype="f")[None, :] + 0.5) / scale
    y = (np.arange(ROWS * scale, dtype="f")[:, None] + 0.5) / scale + TOP
    return x, y, x - 960, y - 660


def kernel(height, width, scale):
    """Scale a centred odd kernel without displacing its anchor."""
    return np.ones((1 + (height - 1) * scale, 1 + (width - 1) * scale), "uint8")


def sat(x):
    return np.clip(x, 0, 1)


def ease(x):
    x = sat(x)
    return x * x * (3 - 2 * x)


def blur(img, sigma):
    """Separable low-resolution bloom for wide kernels."""
    if sigma <= 0.18:
        return img
    if sigma < 4.6:
        return cv.GaussianBlur(img, (0, 0), sigma)
    step = min(16, int(sigma / 2))
    h, w = img.shape[:2]
    small = cv.resize(img, (max(1, w // step), max(1, h // step)), interpolation=cv.INTER_AREA)
    small = cv.GaussianBlur(small, (0, 0), sigma / step)
    return cv.resize(small, (w, h), interpolation=cv.INTER_LINEAR)


def offset(img, x, y=0):
    h, w = img.shape[:2]
    return cv.warpAffine(
        img, np.float32([[1, 0, x], [0, 1, y]]), (w, h), borderMode=cv.BORDER_CONSTANT
    )


def project(img, zoom=1, dy=0, dx=0, scale=1):
    k = zoom * WIDTH * scale / img.shape[1]
    if scale > 1 and k < 0.8:
        # Filter the supersampled glyph plane *before* decimation, to cover
        # the output pixel footprint even on moving diagonals and hairlines.
        img = cv.GaussianBlur(img, (0, 0), 0.35 / k)
    tr = np.float32(
        [
            [k, 0, (960 + dx) * scale - 0.5 - (img.shape[1] - 1) * k / 2],
            [0, k, (660 - TOP + dy) * scale - 0.5 - (img.shape[0] - 1) * k / 2],
        ]
    )
    return cv.warpAffine(img, tr, (WIDTH * scale, ROWS * scale), flags=cv.INTER_LINEAR)


def over(dst, src):
    """Premultiplied over, leaves arguments untouched."""
    return src + (1 - src[..., 3:4]) * dst


def put(layer, mask, color, at=(0, 0)):
    """Over a scalar opacity field. color is BGR in [0,1]."""
    y, x = at
    h, w = mask.shape[:2]
    out = layer[y : y + h, x : x + w]
    cv.multiply(out, cv.merge([1 - mask] * 4), out)
    src = cv.merge([mask * c for c in (*color, 1.0)])
    cv.add(out, src, out)


def spectral(layer, channels):
    """Map three coverages to a single alpha without black fringes."""
    b, g, r = channels
    a = cv.max(cv.max(b, g), r)
    src = cv.merge([b, g, r, a])
    cv.multiply(layer, cv.merge([1 - a] * 4), layer)
    cv.add(layer, src, layer)


def screen(layer, channels):
    """Screen three colour planes and their maximum opacity in one pass."""
    b, g, r = channels
    alpha = cv.max(cv.max(b, g), r)
    src = cv.merge([b, g, r, alpha])
    layer += (1.0 - layer) * src


def straight(premul):
    # Work on contiguous channel planes in cache-sized strips. Preserve the
    # original float32 divide and round-half-up, including the zero-alpha rule.
    out = np.empty(premul.shape, np.uint8)
    for y in range(0, len(out), 64):
        b, g, r, a = cv.split(premul[y : y + 64])
        divisor = np.maximum(a, 1 / 65535.0)
        for c in (b, g, r):
            c /= divisor
        for c in (b, g, r, a):
            c *= 255
            c += 0.5
            np.clip(c, 0, 255, out=c)
        hidden = a < 1
        for c in (b, g, r):
            c[hidden] = 0
        out[y : y + 64] = cv.merge([b, g, r, a])
    return out


def stamp(layer, texture, center, opacity=1):
    h, w = texture.shape[:2]
    x = round(center[0] - w / 2)
    y = round(center[1] - h / 2)
    if not opacity or w == 0:
        return
    r = layer[y : y + h, x : x + w]
    alpha = texture * opacity
    put(r, alpha, (1.0, 1.0, 1.0))


def composite(base, straight_rgba):
    # Full-range 8-bit inputs. The weighted sum fits in uint16 and division
    # by 255 cannot land on a half-integer.
    if base.dtype == straight_rgba.dtype == np.uint8:
        b, g, r, alpha = cv.split(straight_rgba)
        inv = cv.bitwise_not(alpha)
        planes = []
        for bg, fg in zip(cv.split(base), (b, g, r)):
            v = cv.multiply(bg, inv, dtype=cv.CV_16U)
            cv.add(v, cv.multiply(fg, alpha, dtype=cv.CV_16U), dst=v)
            planes.append(cv.convertScaleAbs(v, alpha=1 / 255))
        return cv.merge(planes)
    a = straight_rgba[..., 3:4].astype("f") * (1.0 / 255)
    return np.uint8(np.clip(base * (1 - a) + straight_rgba[:, :, :3] * a + 0.5, 0, 255))
