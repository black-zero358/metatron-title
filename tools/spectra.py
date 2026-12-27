"""Estimate two short colour ramps for each iridescent four-point star."""

from source import DATA, read_raw
import numpy as np
from bossfx.stars import events
import json


def palettes(r):
    result = {}
    for seed, (x, y, rx, ry, start, peak, hold, stop, material) in enumerate(events()):
        if material != "i":
            continue
        # Measure the central cross, using the two brightest core exposures.
        ramps = []
        at = np.array(
            [-0.70, -0.44, -0.25, -0.15, -0.09, -0.04, 0, 0.04, 0.09, 0.15, 0.25, 0.44, 0.70]
        )
        for dx, dy in [(rx, 0), (0, ry)]:
            curve = []
            for f in at:
                x0 = np.clip(round(x + dx * f), 2, 1917)
                y0 = round(y + dy * f)
                radius = 2 if abs(f) < 0.19 else 1
                region = r[
                    peak : hold + 1, y0 - radius : y0 + radius + 1, x0 - radius : x0 + radius + 1
                ]
                curve.append(np.median(region, axis=(0, 1, 2)).round().astype(int).tolist())
            ramps.append(curve)
        result[seed] = ramps
    return result


if __name__ == "__main__":
    (DATA / "glass.json").write_text(
        json.dumps(palettes(read_raw()[12:]), separators=(",", ":")), encoding="utf-8"
    )
