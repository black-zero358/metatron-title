"""Write the lossless main-title PNGs with absolute source numbers, then decode every entry."""

import tempfile
from pathlib import Path
from zipfile import ZipFile, ZIP_STORED
import cv2 as cv
from cache import ROOT, START, END, store, np
from bossfx.timeline import ORIGIN
from bossfx.layers import separate


def package():
    dest = ROOT / "output/BossTitle-frames.zip"
    dest.parent.mkdir(exist_ok=True)
    frames = store("layers", 4)
    names = [f"BossTitle/{ORIGIN + n:05d}.png" for n in range(START, END)]
    with tempfile.TemporaryDirectory(dir=ROOT / ".work") as temp:
        file = Path(temp) / dest.name
        with ZipFile(file, "w", compression=ZIP_STORED) as out:
            for i, name in enumerate(names):
                pixels = separate(frames[i], "title")
                ok, blob = cv.imencode(".png", pixels, [cv.IMWRITE_PNG_COMPRESSION, 5])
                if not ok:
                    raise ValueError(name)
                out.writestr(name, blob.tobytes())
                if i % 60 == 0:
                    print(name, flush=True)
        with ZipFile(file) as archive:
            assert archive.namelist() == names
            for i, name in enumerate(names):
                decoded = cv.imdecode(
                    np.frombuffer(archive.read(name), np.uint8), cv.IMREAD_UNCHANGED
                )
                if not np.array_equal(decoded, separate(frames[i], "title")):
                    raise ValueError(f"lossless check failed at {name}")
        file.replace(dest)
        print("Verified", len(names), "PNG files", dest, dest.stat().st_size)


if __name__ == "__main__":
    package()
