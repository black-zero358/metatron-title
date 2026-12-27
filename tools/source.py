"""One-time measurements. The renderer does not open or decode the source."""

from pathlib import Path
import subprocess
import sys
import cv2 as cv
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
CACHE = ROOT / ".work"
DATA = ROOT / "assets"
RAW = CACHE / "raw.bgr"
GEOMETRY = (325, 1080, 1920, 3)
cv.setNumThreads(3)


def read_raw():
    if not RAW.exists() or RAW.stat().st_size != np.prod(GEOMETRY):
        raise FileNotFoundError("请先运行 uv run tools/source.py 原片路径")
    return np.memmap(RAW, mode="r", dtype=np.uint8, shape=GEOMETRY)


def capture(path):
    CACHE.mkdir(exist_ok=True)
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-ss",
            "109.800",
            "-i",
            str(path),
            "-an",
            "-frames:v",
            "325",
            "-pix_fmt",
            "bgr24",
            "-f",
            "rawvideo",
            "-y",
            str(RAW),
        ],
        check=True,
    )


def lettering(raw):
    def isolate(z, ksize):
        z = z.astype("f")
        c = cv.morphologyEx(
            z, cv.MORPH_OPEN, cv.getStructuringElement(cv.MORPH_ELLIPSE, (ksize, ksize))
        )
        c = cv.GaussianBlur(c, (0, 0), 2.0)
        a = ((z - c) * (263 - c)).sum(2) / (((263 - c) ** 2).sum(2) + 0.01)
        return np.uint8(255 * np.clip((a - 0.065) * 1.23, 0, 1))

    def clean(a):
        # Remove dust particles and stray background filaments, keeping soft edges.
        _cnt, idx, stats, _ = cv.connectedComponentsWithStats((a > 88).astype("uint8"))
        keep = stats[:, 4] >= 9
        keep[0] = False
        a[cv.dilate(keep[idx].astype("uint8"), np.ones((5, 5))) == 0] = 0
        return a

    r = raw[12:]
    sub = isolate(np.percentile(r[115:228:6, 803:854, 502:1418], 15, axis=0), 11)
    # Central flare runs through the final r. Use the repeated r in Overseer.
    sub[:, 448:469] = 0
    sub[:, 449:469] = sub[:, 685:705]
    sub[:15, 445:497] = 0
    sub[41:, 445:470] = 0
    sub[39:45, 460:471] = 0
    low = isolate(np.mean(r[[0, 2, 5, 174, 225, 250], 976:1040, 568:1352], 0), 9)
    low[:20, :210] = low[:20, 545:] = 0
    low[22:, 780:] = 0
    for fn, a in [("subtitle", sub), ("caption", low)]:
        cv.imwrite(str(DATA / (fn + ".png")), clean(a))


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", type=Path)
    parser.add_argument("--lettering", action="store_true", help="重新提取两张静态小字蒙版")
    args = parser.parse_args()
    if args.path:
        capture(args.path)
    if args.lettering:
        lettering(read_raw())
    if args.path is None and not args.lettering:
        parser.print_help()
