"""Generate identical input data for the Rust CLI and browser builds, never user frames."""

from io import BytesIO
import struct
import zlib
from pathlib import Path

import numpy as np
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

from bossfx.letters import TITLE, SUBTITLE, title_mask, small_ink
from bossfx.paint import DATA
from bossfx.timeline import START, END, sample
from tools.web_assets import BUILD, FONT

OUT = BUILD.parent / "rust"
FIELDS = "zoom split flare white shine line reach sub caption shade radius softness y".split()


def write(name, data):
    file = OUT / name
    if not file.exists() or file.read_bytes() != data:
        file.write_bytes(data)


def font(region, name):
    # Pin one instance, leaving only what the unshaped, outline-based renderer uses.
    src = FONT / "files" / f"noto-serif-sc-{region}-wght-normal.woff2"
    target = OUT / name
    if target.exists() and target.stat().st_mtime > max(src.stat().st_mtime, Path(__file__).stat().st_mtime):
        return
    face = TTFont(src, recalcTimestamp=False)
    for table in ("GSUB", "GDEF", "GPOS", "BASE", "vhea", "vmtx", "VORG", "STAT", "VVAR"):
        if table in face:
            del face[table]
    instantiateVariableFont(face, {"wght": 700}, inplace=True)
    face.flavor = None
    buf = BytesIO()
    face.save(buf)
    target.write_bytes(zlib.compress(buf.getvalue(), 9))


def mask(name, data):
    h, w = data.shape
    write(name + ".z", struct.pack("<II", w, h) + zlib.compress(data.tobytes(), 9))


def main():
    OUT.mkdir(exist_ok=True, parents=True)
    write("frames.bin", b"".join(struct.pack("<13f", *(getattr(frame, x) for x in FIELDS))
                                 for frame in map(sample, range(START, END))))
    write("title.txt", TITLE.encode())
    write("subtitle.txt", SUBTITLE.encode())
    for s in [1, 2]:
        mask(f"main{s}", title_mask(TITLE, sample=2*s))
        for name in ("caption", "subtitle"):
            ink = small_ink(DATA / (name + ".png"), s, s-1)
            mask(name + str(s), np.uint8(ink * 255 + 0.5))
    font("latin", "latin.z")
    font("chinese-simplified", "serif.bin")


if __name__ == "__main__":
    main()
