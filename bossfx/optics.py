"""Title material, travelling facets, spectral fringes and impact bloom."""

from functools import lru_cache

import cv2 as cv
import numpy as np

from .paint import (
    DATA,
    ROWS,
    TOP,
    WIDTH,
    blur,
    ease,
    grid,
    kernel,
    offset,
    put,
    sat,
    screen,
    spectral,
)
from .profile import coating
from .timeline import ramp


def diamonds(x, y, dx, dy):
    """L1 distance in the staggered 2:1 lattice used by the transition."""
    d = np.abs(x % dx - dx / 2) + np.abs((y + dy / 2) % dy - dy / 2) * (dx / dy)
    return np.minimum(d, dx - d)


@lru_cache(maxsize=1)
def closing(f, scale=1):
    X, Y, _, _ = grid(scale)
    n = f.n
    period = ramp(
        n, (242, 181), (250, 186), (254, 185), (263, 187), (273, 188.5), (277, 189), (280, 185)
    )
    d = diamonds(X + 1.0, Y - 540 - f.y, 160, period)
    return 1 / (1 + np.exp(np.clip((d - f.radius) / f.softness, -30, 30)))


def shattered(surface, plane, f):
    """Displaced RGB exposures refracted by the moving diamond boundaries.
    Every channel samples the supplied glyphs, even with a custom title.
    """
    s = plane.shape[1] // WIDTH
    X, Y, _, _ = grid(s)
    n = f.n
    px = ramp(n, (13, 282), (14, 220), (15, 195), (16, 176), (17, 163), (18, 160))
    py = px * 1.127
    top = ramp(
        n, (13, 531), (14, 557), (16, 573), (18, 585), (22, 578), (27, 570), (31, 563), (34, 559)
    )
    d = diamonds(X + 1, Y - top, px, py)
    cut = ramp(
        n,
        (13, 112),
        (14, 60),
        (15, 49),
        (16, 44),
        (17, 39),
        (18, 34),
        (19, 30),
        (22, 27),
        (24, 25),
        (26, 23),
        (27, 21),
        (28, 18),
        (29, 12),
        (30, 3),
        (31, -12),
    )
    visible = ease((d - cut + 2.8) / 5.6)
    # Alternate the two directions either side of the diagonal seams.
    tx = ((X + 1 + px * 0.25) % (px / 2)) / (px / 2) - 0.5
    ty = (((Y - top + py * 0.25) % (py / 2)) / (py / 2)) - 0.5
    slant = np.sign(np.sin((Y - top) * 2 * np.pi / py) * np.sin((X + 1) * 2 * np.pi / px))
    strength = ramp(n, (13, 30), (14, 25), (17, 17), (19, 12), (22, 7), (25, 4), (27, 1.7), (29, 0))
    # Every broken piece has one sharp, polished edge and one soft edge.
    u = X - 0.5 + strength * slant * (0.75 + tx * 0.5)
    v = Y - TOP - 0.5 + strength * (ty * 0.25) + 0 * X

    if s > 1:
        u = (u + 0.5) * s - 0.5
        v = (v + 0.5) * s - 0.5

    def sample(dx):
        return cv.remap(plane, u - dx * s, v, cv.INTER_LINEAR, borderMode=cv.BORDER_CONSTANT)

    fringe = f.split
    left, core, right = sample(-fringe), sample(0), sample(fringe)
    width = cv.max(cv.max(left, core), right)
    # Inverted wedge highlights follow the animated edges. Some frames swap
    # the green and magenta exposures before they recombine into white.
    band = ramp(
        n,
        (13, 6),
        (18, 2),
        (19, 7),
        (20, 14),
        (21, 21),
        (22, 23),
        (23, 18),
        (26, 20),
        (27, 24),
        (28, 27),
        (29, 34),
        (30, 38),
        (31, 62),
    )
    pr = 1 - ease((np.abs(d - 42.0) - band + 2.6) / 5.2)
    if n <= 18:
        pr *= 0.035
    elif n == 19:
        pr *= 0.32
    if n >= 28:
        # black chevrons are the last material to vanish
        pr = np.maximum(pr, ease((d - 36.0) / 8.0))
    if 23 <= n <= 25:
        colors = [left, core, right]
    else:
        colors = [right, core, left]
    if n < 20:
        # ink core with bright additive spectral margins
        colors = [np.maximum(z - core, 0) + core * pr for z in colors]
    else:
        colors = [z * pr for z in colors]
    face = sat(width * visible)
    edge = cv.morphologyEx(face, cv.MORPH_GRADIENT, kernel(3, 3, s))
    h = ramp(n, (13, 0.99), (21, 0.85), (25, 0.57), (27, 0.32), (30, 0))
    z = np.exp(-np.abs(d - cut - 1.5) * 0.9) * h * width
    # refractive needle-thin splits, implemented as an angled lattice
    q = (X - 960 + 1 + np.sign(ty) * 0.22 * (Y - top) + 0.4 * n) % (px * 0.5)
    k = np.exp(-np.minimum(q, px * 0.5 - q) * 0.72) * np.maximum(0, 1.0 - np.abs(ty) * 2.0) * h
    k *= cv.dilate(width, kernel(43, 13, s))
    alpha = sat(blur(face, 1.35 * s) + z + k)
    sheen = (0.15 + 0.85 * (slant > 0).astype("f")) * k
    rgb = [
        np.minimum(alpha, sat(blur(c * visible, 1.65 * s) + z + sheen + edge * 0.055))
        for c in colors
    ]
    surface[:] = cv.merge([*rgb, alpha])


@lru_cache(maxsize=2)
def burst_maps(s=1):
    _, _, U, V = grid(s)
    x, y = U, V + 43
    theta = np.arctan2(y, x)
    streak = (
        0.15 * np.sin(theta * 58.7) + 0.18 * np.sin(theta * 41.8) + 0.06 * np.sin(theta * 155.9)
    )
    rays = np.exp(-np.square(y / (154 + np.clip(streak, -0.4, 0.4) * 120)) - (x / 595) ** 2)
    path = np.exp(-np.square((y - 24) / 82) - (x / 880) ** 2)
    # Radially dispersed white fan. No character/scene animation is baked in.
    atmosphere = np.exp(-np.square(y / 300) - (x / 840) ** 2)
    return rays, path, atmosphere


@lru_cache(maxsize=1)
def gains():
    return np.load(DATA / "lightfield.npy", allow_pickle=False).astype("f") / 255


def flash(layer, f, calibrated=True, width=1.0):
    if not 31 <= f.n < 80:
        return
    s = layer.shape[1] // WIDTH
    _, Y, U, V = grid(s)
    fan, path, air = burst_maps(s)
    power = f.flare
    # Roll off the wide flare at both edges of the offscreen working band.
    feather = ease((Y - 320) / 88) * ease((960 - Y) / 80)
    if calibrated:
        field = sat(
            cv.resize(gains()[f.n - 31], (WIDTH * s, ROWS * s), interpolation=cv.INTER_CUBIC)
        )
        if width < 1.0:
            # Preserve the fan but tie the near-field glare to the new line of text.
            scale = 0.14 + 0.86 * width
            field *= ease((960.0 - np.abs(U)) / 116.0)[:, :, None]
            field = cv.warpAffine(
                field,
                np.float32([[scale, 0, (960 * s - 0.5) * (1.0 - scale)], [0, 1, 0]]),
                (WIDTH * s, ROWS * s),
            )
            field = blur(field, 35.0 * s * (1.0 - width))
        weight = ramp(f.n, (31, 1.07), (37, 1.13), (41, 0.975), (53, 0.96), (67, 0.91), (79, 0.78))
        b, g, r = cv.split(field)
        # Where the blue backing is already near the digital ceiling the
        # red/yellow estimate is biased. Recover neutral highlights there.
        white = cv.max(b, cv.max(g, r))
        neutral = 0.31 + 0.57 * np.exp(-((U / 735.0) ** 4))
        mix = 0.82 * neutral
        b = sat(b + (white - b) * neutral + 0.048 * white)
        g = g + (white - g) * mix
        r = r + (white - r) * mix
        g0 = (fan * 0.122 + air * 0.012) * power
        # Colour rolls outward in the radial fan. The central caustic
        # stays dark enough to resolve the magenta and cyan channels.
        axis = np.exp(-((U / 32.0) ** 2) - ((V + 110) / 81.0) ** 2)
        iris = axis * ramp(f.n, (38, 0), (42, 0.95), (44, 1.0), (51, 0.84), (57, 0.62), (68, 0.0))
        caustic = iris * (0.5 + 0.5 * np.cos(U * 0.253 + V * 0.006 + f.n * 0.13))
        w = weight * (1.0 - iris * 0.31)
        rays = [
            sat((b * 0.71 + offset(b, 6 * s) * 0.337) * w + 1.18 * g0 + iris * 0.54) * feather,
            sat((g * w + g0) * (1.0 - 0.52 * caustic)) * feather,
            sat(
                (r * 0.75 + offset(r, -7 * s) * 0.25) * w
                + 0.89 * g0
                + (caustic - 0.32 * iris) * 0.57
            )
            * feather,
        ]
        if 39 <= f.n <= 43:
            spectral(layer, rays)
        else:
            screen(layer, rays)
        return
    a = sat((fan * 0.95 + path * 0.78 + air * 0.18) * power) * feather
    spectral(
        layer,
        [
            sat(a * 1.12),
            sat(a * 1.025),
            sat(a * 0.98 + offset(fan, 16 * s) * 0.052 * power * feather),
        ],
    )


def normal(layer, plane, f, calibrated=True, sharpness=0.0):
    s = plane.shape[1] // WIDTH
    _, _, U, V = grid(s)
    n = f.n
    p = f.shine
    # A slightly softer horizontal shoulder than vertical. Two scales of
    # veiling glare keep small white strokes solid at normal exposure.
    if 39 <= n <= 43:
        profile = blur(plane, 1.1 * s / (1.0 + 1.12 * sharpness))
        glint = sat(blur(plane, 4.8 * s) * 1.76 + blur(plane, 16 * s) * 0.34)
        put(layer, glint, (1.0, 0.985, 1.0))
        gray = {39: 0.69, 40: 0.032, 41: 0.027, 42: 0.026, 43: 0.39}[n]
        gradient = np.exp(-((U / 540) ** 2) - (V / 144) ** 2)
        tone = gray + ({39: 0.19, 43: 0.25}.get(n, 0.174)) * gradient
        p0 = sat(profile * 1.02)
        cv.multiply(layer, cv.merge([1 - p0] * 4), layer)
        c = tone * p0
        cv.add(layer, cv.merge([c * 1.015, c, c, p0]), layer)
        return
    if calibrated:
        bright = coating(plane, n)
        if 44 <= n < 89:
            wide = sat(blur(plane, 31 * s) * p * 1.02)
            put(layer, wide, (1.0, 0.796, 0.878))
            b, g, r, alpha = cv.split(bright)
            for c in (b, g, r):
                c *= 1.0 + 0.045 * min(1.0, p)
                np.minimum(c, alpha, out=c)
            cv.merge([b, g, r, alpha], dst=bright)
        if n >= 242:
            erosion = closing(f, s)
            bright *= erosion[:, :, None]
        if 44 <= n < 89:
            # Only the wide glow above precedes this pass on a clean title layer.
            layer *= cv.merge([1 - bright[:, :, 3]] * 4)
            layer += bright
        else:
            layer[:] = bright
        return
    if n >= 242:
        plane = plane * closing(f, s)
    # Glow in transmission space: the center can go white while the halo
    # still follows whatever shot the transparent plate is composited over.
    z = blur(plane, (1.57 + 0.73 * p) * s)
    tight = blur(plane, (4.0 + 2.2 * p) * s)
    mid = blur(plane, (10.0 + 6.0 * p) * s)
    soft = blur(plane, 26.0 * s)
    halo = (0.205 + 0.22 * p) * tight + (0.135 + 0.45 * p) * mid + (0.065 + 0.30 * p) * soft
    if 31 <= n < 39:
        halo *= 0.74
    put(layer, sat(halo * 1.52), (1.0, 0.57, 0.65))
    body = sat(
        z * 1.075 + tight * (0.18 + 1.18 * p) + mid * (0.07 + 0.86 * p) + soft * (0.02 + 0.10 * p)
    )
    glass = sat(blur(plane, (2.7 + 2.7 * p) * s) * (0.11 + 0.60 * p))
    # RGB ordering shifts outward on the overexposed frames.
    shift = f.split * s
    r = offset(body, -shift)
    b = offset(body, shift)
    if n >= 44:
        b = sat(b + glass * 0.95)
        r = sat(r + glass * 0.29)
    spectral(layer, [b, body, r])


def resolve_ink(layer, plane, f, sharpness):
    """Separate the bright stroke core from the soft halo on the new sampling grid.
    Only white, settled strokes receive extra coverage. The flash, reversed
    lettering and the transparency of the dissolving diamonds stay independent.
    """
    if not sharpness or f.n < 31 or 39 <= f.n <= 55:
        return
    s = plane.shape[1] // WIDTH
    level = ramp(
        f.n,
        (31, 0.07),
        (35, 0.73),
        (38, 0.55),
        (39, 0.0),
        (55, 0.0),
        (74, 0.48),
        (94, 1.0),
        (263, 1.0),
        (279, 0.35),
        (284, 0.0),
    )
    if not level:
        return
    strength = level * (1.0 - np.exp(-1.05 * sharpness))
    start, stop = (0, plane.shape[0]) if f.n < 39 else (190 * s, 490 * s)
    coverage = plane[start:stop]
    band = layer[start:stop]
    if f.n >= 242:
        diamonds = closing(f, s)[start:stop]
        coverage = coverage * diamonds
    # No full-frame unsharp mask: avoid negative colour and alpha ringing.
    alpha = band[:, :, 3]
    gain = 1.0 - (0.70 * strength) * (1.0 - coverage) * alpha
    if f.n >= 242:
        gain = 1.0 - (1.0 - gain) * diamonds
    band *= gain[:, :, None]
    core = coverage * (strength * 0.92)
    band += core[:, :, None] * (1.0 - band)


@lru_cache(maxsize=1)
def _beam(s, span):
    # The spike geometry is fixed for F079–F248. Sparkle and opacity still vary.
    _, Y, U, _ = grid(s)
    x = np.abs(U)
    y = np.abs(Y[324 * s : 588 * s] - 776.0)
    ray = np.exp(-x / (6.0 * span) - y / (21.5 * span))
    cross = np.exp(-((x / (13 * span)) ** 0.81) - (y / (9 * span)) ** 1.04)
    beam = np.exp(-((x / (115 * span)) ** 2) - (y / (6.4 * span)) ** 1.76)
    sides = np.exp(-0.5 * ((x - 40) / 9.4) ** 2 - (y / 14.8) ** 2)
    glare = np.exp(-((x / 71) ** 2) - (y / 24.0) ** 2)
    return sat(cross * 2.41 + ray * 3.75 + 0.68 * beam), beam, sides, glare


def ruler(layer, f):
    """The centre flares before the horizontal beam and survives its decay."""
    if not f.line:
        return
    n = f.n
    s = layer.shape[1] // WIDTH
    X, Y, U, _ = grid(s)
    x = np.abs(U)
    y = np.abs(Y[324 * s : 588 * s] - 776.0)
    layer = layer[324 * s : 588 * s]
    r = 839 * f.reach
    falloff = sat(1.0 - (x / r) ** 2.35) * ease((r + 24 - x) / 69)
    filaments = (
        1.0
        + 0.089 * np.sin(X * 0.071 + n * 0.1) * np.sin(X * 0.034 - 0.01 * n)
        + 0.041 * np.cos(X * 0.39)
    )
    line = (
        0.735 * np.exp(-0.5 * (y / 1.56) ** 2) * filaments + 0.185 * np.exp(-0.5 * (y / 3.9) ** 2)
    ) * falloff
    fog = (0.155 * np.exp(-0.5 * (y / 8.6) ** 2) + 0.025 * np.exp(-0.5 * (y / 18.0) ** 2)) * falloff
    # A central diffraction spike, broad horizontal plasma and a shorter
    # pink pair symmetrically displaced from the hot white core.
    span = ramp(
        n,
        (45, 0.53),
        (48, 0.86),
        (52, 1.11),
        (62, 1.13),
        (79, 1.0),
        (248, 1.0),
        (274, 0.88),
        (287, 0.52),
    )
    peak = ramp(
        n,
        (44, 0),
        (45, 0.81),
        (46, 0.96),
        (47, 1),
        (264, 1),
        (273, 0.97),
        (277, 0.8),
        (281, 0.44),
        (285, 0.158),
        (290, 0.023),
        (292, 0),
    )
    bloom = ramp(
        n,
        (44, 0),
        (45, 0.15),
        (48, 0.47),
        (53, 0.78),
        (60, 0.93),
        (76, 1),
        (248, 1),
        (260, 0.83),
        (270, 0.46),
        (274, 0.14),
        (278, 0),
    )
    core, beam, sides, glare = _beam(s, span)
    halo = fog * f.line + (0.3 * glare + 0.28 * sides) * bloom
    put(layer, sat(halo), (1.0, 0.715, 0.937))
    # Saturate before fading to keep the tail slim, well into F280.
    core = core * peak
    brightness = ramp(
        n,
        (44, 0),
        (45, 0.31),
        (48, 0.65),
        (51, 0.89),
        (60, 1),
        (243, 1),
        (257, 0.96),
        (265, 0.78),
        (270, 0.52),
        (275, 0.31),
        (280, 0.13),
        (285, 0.02),
        (292, 0),
    )
    z = sat(brightness * line + core + 0.35 * sides * bloom + 0.12 * glare * bloom)
    spectral(
        layer,
        [sat(z + fog * 0.34 * f.line), z, sat(z * (0.921 + 0.112 * glare) + 0.048 * beam * bloom)],
    )
