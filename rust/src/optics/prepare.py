"""Pack optical coefficients only. No source footage or rendered images."""

import json
import struct
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from bossfx.paint import DATA
from bossfx.profile import shoulder
from bossfx.stars import events

OUT = ROOT / ".work" / "optics"


def build():
    OUT.mkdir(parents=True, exist_ok=True)
    # Keep OpenCV / NumPy's BGR convention inside the renderer.
    np.load(DATA / "lightfield.npy").tofile(OUT / "lightfield.bin")
    np.load(DATA / "profiles.npy").astype("<f4").tofile(OUT / "profiles.bin")
    shoulder(2).reshape(3, -1).T.astype("<f4").tofile(OUT / "shoulder.bin")

    lines = json.loads((DATA / "facets.json").read_text(encoding="utf-8"))
    with (OUT / "ridges.bin").open("wb") as f:
        for n, frame in lines.items():
            for x0, y0, x1, y1, b, g, r, a in frame:
                f.write(struct.pack("<B4h4B", int(n), *(round(x * 10) for x in (x0, y0, x1, y1)), b, g, r, a))

    with np.load(DATA / "stars.npz") as stars, (OUT / "stars.bin").open("wb") as f:
        for key in sorted(stars.files, key=lambda k: tuple(map(int, k.split("_")[1:]))):
            _, n, index = key.split("_")
            f.write(bytes([int(n), int(index)]))
            stars[key].astype("<f4").tofile(f)

    glass = json.loads((DATA / "glass.json").read_text(encoding="utf-8"))
    with (OUT / "events.bin").open("wb") as f:
        for i, (x, y, rx, ry, start, peak, hold, stop, mat) in enumerate(events()):
            f.write(struct.pack("<HH7B", x, y, rx, ry, start, peak, hold, stop, ord(mat)))
            f.write(np.asarray(glass[str(i)], dtype="u1").tobytes() if mat == "i" else bytes(78))
    np.random.default_rng(724).uniform(-np.pi, np.pi, 7).astype("<f4").tofile(OUT / "rays.bin")


if __name__ == "__main__":
    build()
