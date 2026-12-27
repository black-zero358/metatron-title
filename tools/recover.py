"""Motion compensation used only for measuring the original, never by the effect."""

from source import CACHE, read_raw
import cv2 as cv
import numpy as np
from bossfx.paint import ease, blur, sat
from bossfx.timeline import ramp


# Motion is in the game capture; the overlaid lettering itself is screen-space.
def zoom_bg(n):
    t = n // 2 * 2 if n > 64 else (n - 1) // 2 * 2 + 1
    return ramp(
        t,
        (3, 1),
        (5, 0.999),
        (9, 0.9945),
        (13, 0.989),
        (17, 0.982),
        (25, 0.973),
        (37, 0.962),
        (49, 0.957),
        (63, 0.950),
        (90, 0.942),
        (120, 0.934),
        (180, 0.92),
        (239, 0.906),
        (280, 0.901),
    )


def warp_bg(frame, scale):
    T = cv.getRotationMatrix2D((959.5, 539.5), 0, scale)
    return cv.warpAffine(frame, T, (1920, 1080), flags=cv.INTER_LINEAR, borderMode=cv.BORDER_REFLECT)


def early_prior(r, n):
    im = warp_bg(r[3], zoom_bg(n))[320:960].astype("f") / 255
    dim = ramp(
        n,
        (4, 1.0),
        (11, 0.967),
        (16, 0.862),
        (19, 0.80),
        (23, 0.753),
        (28, 0.73),
        (32, 0.70),
        (38, 0.70),
    )
    d = np.arange(1920, dtype="f")[None, :] - 959.5
    h = np.arange(320, 960, dtype="f")[:, None] - 537.0
    keep = np.exp(-((d / 477.0) ** 2) - (h / 543.0) ** 2)
    return im * (dim + (1 - dim) * keep[:, :, None])


def evidence(c, prior):
    """Optical outliers of a white/black/prismatic overlay on a blue plate."""
    b, g, r = cv.split(c)
    v = cv.max(b, cv.max(g, r))
    u = cv.min(b, cv.min(g, r))
    neutral = np.maximum(ease((0.28 - v) / 0.19), ease((u - 0.733) / 0.229))
    chroma = ease((v - u - 0.422) / 0.34)
    colored = ease((np.abs(0.5 * (b + r) - g) - 0.08) / 0.17)
    red = ease((r - g - 0.06) / 0.21)
    dist = np.max(abs(c - prior), axis=2)
    return np.maximum.reduce((neutral, chroma, colored, red)) * ease((dist - 0.055) / 0.21)


def frame_prior(r, n):
    """Use earlier unoccluded geometry and the luma of locally exposed regions."""
    prior = early_prior(r, n)
    frame = r[n, 320:960].astype("f") / 255.0
    certainty = evidence(frame, prior)
    good = (1 - ease((np.max(abs(frame - prior), axis=2) - 0.045) / 0.23)) * (1 - certainty)
    shift = blur((frame - prior) * good[:, :, None], 13) / (0.15 + blur(good, 13))[:, :, None]
    return frame, sat(prior + shift), certainty


def separate(frame, bg, confidence):
    delta = frame - bg
    a = np.clip(np.maximum(-delta / (bg + 0.04), delta / (1.042 - bg)).max(2), 0, 1)
    diff = np.max(abs(delta), axis=2)
    near = cv.dilate(confidence, np.ones((5, 5), "uint8"))
    trust = ease((diff - 0.038) / 0.19) * np.maximum(near, ease((diff - 0.18) / 0.31))
    a = sat(a * 1.06 + 0.067) * trust
    a = np.maximum(a, confidence * 0.897)
    rgb = np.minimum(a[:, :, None], sat(a[:, :, None] * bg + delta * trust[:, :, None]))
    return np.dstack((rgb, a))


if __name__ == "__main__":
    r = read_raw()[12:]
    pairs = []
    for n in (5, 10, 13, 15, 18, 20, 23, 25, 28, 30):
        ori, bg, c = frame_prior(r, n)
        matte = separate(ori, bg, c)
        result = matte[:, :, :3] + (1 - matte[:, :, 3:]) * np.float32([0.37, 0.19, 0.09])
        pairs.append(cv.resize(result[70:575], (750, 202), interpolation=cv.INTER_AREA))
    cv.imwrite(
        str(CACHE / "mattes.png"),
        np.uint8(255 * np.vstack([np.hstack(pairs[i : i + 2]) for i in range(0, len(pairs), 2)])),
    )
