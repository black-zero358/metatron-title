"""A comparison plate reconstructed only from unobstructed pixels in the supplied shot.
This module is not imported by the animation renderer.
"""

from source import CACHE, DATA, read_raw
from recover import warp_bg, zoom_bg
from bossfx.stars import INTRO
from functools import cached_property
import cv2 as cv
import numpy as np
from bossfx.paint import ease
from bossfx.timeline import ramp

x = np.arange(1920, dtype="f")[None, :]
y = np.arange(1080, dtype="f")[:, None]


def band(y0, y1, feather):
    return ease((y - y0 + feather) / feather) * ease((y1 + feather - y) / feather)


def remap(src, flow, t):
    return cv.remap(
        src,
        x + flow[:, :, 0] * t,
        y + flow[:, :, 1] * t,
        cv.INTER_LINEAR,
        borderMode=cv.BORDER_REFLECT,
    )


def flow(a, b):
    grays = [cv.GaussianBlur(cv.cvtColor(i, cv.COLOR_BGR2GRAY), (0, 0), 2) for i in (a, b)]
    field = cv.DISOpticalFlow.create(cv.DISOPTICAL_FLOW_PRESET_MEDIUM)
    f = field.calc(grays[0], grays[1], None)
    f = cv.GaussianBlur(cv.resize(f, (480, 270), interpolation=cv.INTER_AREA), (0, 0), 1.5)
    return cv.resize(f, (1920, 1080), interpolation=cv.INTER_LINEAR)


def star_mask(n):
    m = np.zeros((1080, 1920), "f")
    for xx, yy, rx, ry, s, _, _, stop, _ in INTRO:
        if not s < n < stop:
            continue
        pad = int(rx * 0.99 + 25)
        a, b = max(0, int(xx - pad)), min(1920, int(xx + pad + 1))
        j, k = max(0, int(yy - ry - 21)), min(1080, int(yy + ry + 22))
        dx = (np.abs(x[:, a:b] - xx) - 8) / rx
        dy = (np.abs(y[j:k] - yy) - 8) / ry
        mm = ease((0.063 - np.maximum(0.006, dx) * np.maximum(0.006, dy)) / 0.042)
        mm *= ease((1.04 - np.maximum(dx, dy)) / 0.25)
        m[j:k, a:b] = np.maximum(m[j:k, a:b], mm)
    return m


class Plate:
    def __init__(self, raw):
        self.raw = raw
        # F003: last unobstructed pose, except for the bottom closed caption.
        # F-003: clean caption strip. F292: clean scene after the divider disappears.
        self.a = raw[15].copy()
        self.a[969:1044, 510:1410] = raw[9, 969:1044, 510:1410]
        self.b = raw[304].copy()
        self.forward = flow(self.a, self.b)
        self.backward = flow(self.b, self.a)
        self.rho = ((x - 960) / 577) ** 2 + ((y - 515) / 530) ** 2
        self.vignette = 1 - np.exp(-self.rho)
        caption = cv.imread(str(DATA / "caption.png"), 0)
        self.strip = cv.dilate((caption > 5).astype("uint8"), np.ones((7, 7), "uint8"))
        self.wide = band(395, 909, 64)
        self.short = band(514, 871, 82)

    def tracked(self, n):
        # Sparse-glint interval. Keep only the smooth movement from the
        # measured optical flow. All output colour is sampled from F003.
        guess = warp_bg(self.a, zoom_bg(n))
        sm = (864, 486)
        g1, g2 = (
            cv.resize(cv.cvtColor(c, cv.COLOR_BGR2GRAY), sm, interpolation=cv.INTER_AREA)
            for c in (guess, self.raw[n + 12])
        )
        dis = cv.DISOpticalFlow.create(cv.DISOPTICAL_FLOW_PRESET_MEDIUM)
        dis.setFinestScale(0)
        f = dis.calc(g2, g1, None)
        w = 1 - cv.resize(star_mask(n), sm, interpolation=cv.INTER_AREA)
        w *= np.exp(-((f[:, :, 0] / 14.0) ** 2 + (f[:, :, 1] / 20.0) ** 2))
        q = cv.GaussianBlur(f * w[:, :, None], (0, 0), 7)
        d = cv.GaussianBlur(w, (0, 0), 7)
        f = cv.resize(q / (0.04 + d[:, :, None]), (1920, 1080), interpolation=cv.INTER_CUBIC)
        return remap(guess, f, 1920 / sm[0])

    @cached_property
    def pretitle(self):
        return self.tracked(12)

    def frame(self, n):
        c = self.raw[n + 12].copy()
        if n < -2 or n >= 292:
            return c
        # Monotone progress along the observed dolly out.
        t = ramp(
            n,
            (3, 0),
            (14, 0.20),
            (31, 0.40),
            (52, 0.53),
            (83, 0.633),
            (134, 0.72),
            (189, 0.805),
            (239, 0.895),
            (270, 0.951),
            (292, 1),
        )
        left = remap(self.a, self.forward, -t)
        right = remap(self.b, self.backward, -(1 - t))
        mid = cv.addWeighted(left, 1.0 - t, right, t, 0.0)
        # The scene briefly darkens beneath the entrance effect.
        dim = ramp(
            n,
            (6, 0),
            (14, 0.116),
            (18, 0.203),
            (26, 0.285),
            (38, 0.358),
            (43, 0.344),
            (46, 0.204),
            (55, 0.115),
            (68, 0.003),
            (118, 0.045),
            (182, 0.008),
            (244, 0.0),
        )
        if dim:
            mid = np.uint8(mid * (1.0 - self.vignette[:, :, None] * dim) + 0.5)
        if 4 <= n < 12:
            mid = self.tracked(n)
        elif 12 <= n < 30:
            projected = warp_bg(self.pretitle, zoom_bg(n) / zoom_bg(12))
            dim = ramp(n, (12, 0), (14, 0.09), (18, 0.215), (23, 0.288), (32, 0.34))
            projected = np.uint8(projected * (1.0 - self.vignette[:, :, None] * dim) + 0.5)
            blend = float(ease((n - 14) / 16))
            mid = cv.addWeighted(mid, blend, projected, 1.0 - blend, 0.0)
        if n <= 250:
            # Erase the small caption on its own strip, leaving the surrounding
            # scene, HUD and flashes intact.
            roi = c[976:1040, 568:1352]
            roi[:] = cv.inpaint(roi, self.strip, 4, cv.INPAINT_TELEA)
        if n < 4:
            return c
        else:
            # No title pixel from the active area of the source is retained.
            alpha = ramp(n, (30, 1.0), (36, 0.0))
            m = self.wide * alpha + (1.0 - alpha) * self.short
        a = m[:, :, None].astype("f")
        return np.uint8(np.clip(c + (mid.astype("f") - c) * a + 0.5, 0, 255))


if __name__ == "__main__":
    from bossfx.engine import Title
    from bossfx.paint import composite

    t = Title(caption=True)
    r = read_raw()
    ctx = Plate(r)

    def group(frames, name):
        rows = []
        for n in frames:
            bg = ctx.frame(n)
            out = composite(bg, t.frame(n))
            rows.append(
                np.hstack(
                    [
                        cv.resize(img, (560, 315), interpolation=cv.INTER_AREA)
                        for img in (r[n + 12], bg, out)
                    ]
                )
            )
        cv.imwrite(str(CACHE / f"plate-{name}.png"), np.vstack(rows))

    group([6, 19, 31, 38, 42], "a")
    group([45, 52, 60, 71, 80], "b")
    group([140, 231, 251, 266, 284], "c")
