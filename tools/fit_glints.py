"""Fit the longitudinal and transverse response of each early star separately."""

from source import DATA, read_raw
from recover import frame_prior, separate
import numpy as np
from bossfx.stars import INTRO
from bossfx.paint import TOP, sat, ease


def axis(samples, dx, dy, rx, ry):
    # Each arm is a tapered ribbon. Each knot specifies the displacement,
    # the transverse sigma, the peak opacity and a spectral triplet.
    space = np.linspace(-1.0, 1.0, 31, dtype="f")
    knots = np.sign(space) * np.abs(space) ** 1.6 * 1.20
    out = []
    for pos in knots:
        length = rx * pos
        local = max(1.4, rx * 0.077 * (abs(pos) + 0.055) ** 0.38)
        radius = min(ry * 0.196 + 3.0, ry * 0.023 / (abs(pos) + 0.045) + 2.4)
        ii = (abs(dx - length) < local) & (abs(dy) < radius)
        s = samples[ii]
        if len(s) < 2 or np.max(s[:, 3]) < 0.085:
            out.append([0.0, 1.0, 0.0, 0.0, 0.0, 0.0])
            continue
        row = dy[ii]
        a = s[:, 3]
        # Moments of the profile across the long axis of the ray.
        mask = 1.0 - (np.abs(dx[ii] - length) / local) ** 2
        weight = a * a * mask
        weight = weight / max(1e-7, weight.sum())
        center = (weight * row).sum()
        spread = (weight * (row - center) ** 2).sum() ** 0.5
        amp = min(1.0, (a * weight).sum() * 1.30) * float(ease((1.20 - abs(pos)) / 0.16))
        color = np.sum(s[:, :3] * weight[:, None], 0) / max(0.001, (a * weight).sum())
        out.append([center, max(0.58, spread * 1.42), amp, *sat(color)])
    return out


def measure(r, n):
    f, b, e = frame_prior(r, n)
    estimate = separate(f, b, e)
    fitted = {}
    for index, (x, y, rx, ry, start, peak, hold, stop, material) in enumerate(INTRO):
        if not start < n < stop:
            continue
        rate = min(1.0, (n - start) / (peak - start), (stop - n) / (stop - hold))
        reach = 0.42 + 0.58 * rate
        rx *= reach
        ry *= reach
        y -= TOP
        x0 = max(0, int(x - rx * 1.23))
        x1 = min(1920, int(x + rx * 1.23 + 1))
        y0 = max(0, int(y - ry * 1.23))
        y1 = min(640, int(y + ry * 1.23 + 1))
        q = estimate[y0:y1, x0:x1].copy()
        yy, xx = np.mgrid[y0:y1, x0:x1].astype("f")
        dx = xx + 0.5 - x
        dy = yy + 0.5 - y
        area = (abs(dx) / rx + 0.011) * (abs(dy) / ry + 0.011)
        # A soft four-point support rejects unrelated background particles.
        support = ease((0.046 - area) / 0.026)
        if material == "k":
            obs = f[y0:y1, x0:x1]
            bg = b[y0:y1, x0:x1]
            dark = sat(1.0 - obs.mean(2) / np.maximum(0.1, bg.mean(2)))
            q[:, :, :3] *= 0.06
            q[:, :, 3] = dark * ease((dark - 0.04) / 0.23)
        q *= support[:, :, None]
        params = [axis(q, dx, dy, rx, ry), axis(q, dy, dx, ry, rx)]
        fitted[f"star_{n}_{index}"] = np.array(params, "float16")
    return fitted


if __name__ == "__main__":
    r = read_raw()[12:]
    results = {}
    for n in range(4, 13):
        results.update(measure(r, n))
    print(len(results))
    np.savez_compressed(DATA / "stars.npz", **results)
