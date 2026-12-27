"""Fit per-frame edge profiles using the visible flanks, omitting the backlight."""

from source import DATA, read_raw
import numpy as np
from bossfx.letters import title_mask
from bossfx.paint import project, ease, sat
from bossfx.profile import distance_field
from bossfx.timeline import sample
from scipy.ndimage import gaussian_filter1d


def measure(r, n, ink):
    plane = project(ink, sample(n).zoom)[194:457]
    y, x = np.ogrid[514:777, :1920]
    d, gx = distance_field(plane)
    valid = (abs(x - 960) > 439) & (abs(x - 960) < 787) & (y > 563) & (y < 732)
    z = r[n, 514:777].astype("f") / 255.0
    # Median of the scene at a comparable vertical location, outside the glow.
    out = (d > 22) & (d < 36) & valid
    edgebase = np.median(z[out], axis=0)
    base = np.float32([0.475, 0.246, 0.191])
    if n < 39:
        base = np.float32([0.41, 0.231, 0.147])
    if n < 82:
        base = np.maximum(base, np.minimum([0.92, 0.87, 0.83], edgebase)).astype("f")
    rows = []
    for side in [-1, 1]:
        use = valid & (gx * side > 0.57)
        pos = np.arange(-8, 30)
        profile = []
        for k in pos:
            inside = use & (np.abs(d - k) < 0.64)
            if inside.sum() < 75:
                inside = valid & (np.abs(d - k) < 1.0)
            if inside.sum() < 16:
                val = base if k >= 0 else np.ones(3)
            else:
                val = np.median(z[inside], axis=0)
            profile.append(val)
        curve = np.stack(profile)
        # Handle the saturated shoulder without attributing the nebula to the glyph.
        a = sat((curve - base) / (1.0 - base))
        if n <= 38:
            a = sat((curve - base) / (1.0 - base))
        a = gaussian_filter1d(a, 0.54, axis=0)
        a = a * (1 - ease((pos[:, None] - 13.0) / 16.0))
        # Distant luminous haze is optically stable, even on a dark backing.
        ref = np.float32([0.48, 0.245, 0.18])
        desired = ref + (1 - ref) * a
        opacity = sat(np.max(a, axis=1, keepdims=True) * 1.05)
        rgb = np.minimum(opacity, sat(desired - (1 - opacity) * ref))
        rows.append(np.concatenate([rgb, opacity], axis=1))
    return np.array(rows, "f")


if __name__ == "__main__":
    r = read_raw()[12:]
    ink = title_mask().astype("f") / 255
    tbl = np.zeros((212, 2, 38, 4), "f")
    for n in [*range(31, 102), 108, 115, 120, 134, 150, 170, 200, 235, 242]:
        if 39 <= n <= 43:
            continue
        tbl[n - 31] = measure(r, n, ink)
    # Smooth the readback noise during the slow part without smearing any cuts.
    tbl[44 - 31 : 102 - 31] = gaussian_filter1d(tbl[44 - 31 : 102 - 31], 0.67, axis=0)
    mid = np.mean(tbl[[134 - 31, 150 - 31, 170 - 31, 200 - 31, 235 - 31]], axis=0)
    for n in range(102, 122):
        tbl[n - 31] = tbl[101 - 31] + (mid - tbl[101 - 31]) * (n - 101) / 21.0
    tbl[122 - 31 : 242 - 31] = mid
    np.save(DATA / "profiles.npy", tbl.astype("float16"))
