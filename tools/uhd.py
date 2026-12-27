"""Build the native 4K deliverables without loading the original video or any HD frames."""

import argparse
import os
import tempfile
from contextlib import ExitStack
from pathlib import Path
from time import perf_counter
from zipfile import ZIP_STORED, ZipFile

os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")
os.environ.setdefault("OMP_NUM_THREADS", "3")
import cv2 as cv
import numpy as np
from source import CACHE, ROOT

from bossfx.engine import Title
from bossfx.export import writer
from bossfx.layers import neutral, shade
from bossfx.paint import BOTTOM, HEIGHT, TOP, WIDTH, composite
from bossfx.timeline import END, ORIGIN, START

DEST = ROOT / "output/4K"
SCALE = 2
SIZE = WIDTH * SCALE, HEIGHT * SCALE
FRAMES = range(START, END)


def report(n, start):
    if (n - START + 1) % 30 == 0 or n == END - 1:
        print(f"F{n:03d}  {n - START + 1}/{len(FRAMES)}  {perf_counter() - start:.1f}s", flush=True)


def layers():
    effect = Title(resolution="4k", caption=True)
    start = perf_counter()
    with writer(DEST / "Caption.mov", *SIZE) as caption, writer(DEST / "Shade.mov", *SIZE) as scrim:
        for n in FRAMES:
            caption(effect.caption_frame(n))
            scrim(shade(n, SCALE))
            report(n, start)


def decode_png(blob):
    pixels = cv.imdecode(np.frombuffer(blob, np.uint8), cv.IMREAD_UNCHANGED)
    if pixels is None or pixels.shape != (SIZE[1], SIZE[0], 4) or pixels.dtype != np.uint8:
        raise ValueError("需要 3840×2160、8 位 RGBA 的 PNG 帧")
    return pixels


def title(directory=None, device="auto", encoder="auto"):
    if directory is not None:
        for n in FRAMES:
            path = directory / f"{ORIGIN + n:05d}.png"
            if not path.is_file():
                raise FileNotFoundError(path)
    start = perf_counter()
    effect = Title(resolution="4k", device=device) if directory is None else None
    if device == "cpu" and encoder == "auto":
        encoder = "x264"
    backdrop = neutral(SCALE)
    preview = backdrop.copy()
    band = slice(TOP * SCALE, BOTTOM * SCALE)
    CACHE.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=CACHE) as temp:
        tmp = Path(temp)
        pack = tmp / "BossTitle-frames.zip"
        still = tmp / "Title.png"
        with ExitStack() as ctx:
            mov = ctx.enter_context(writer(DEST / "BossTitle.mov", *SIZE))
            mp4 = ctx.enter_context(writer(DEST / "Isolated.mp4", *SIZE, encoder=encoder))
            archive = ctx.enter_context(ZipFile(pack, "w", compression=ZIP_STORED))
            for n in FRAMES:
                name = f"{ORIGIN + n:05d}.png"
                if directory is not None:
                    blob = (directory / name).read_bytes()
                    pixels = decode_png(blob)
                    if pixels[: band.start].any() or pixels[band.stop :].any():
                        raise ValueError(f"{name} 含标题区之外的图层")
                else:
                    pixels = effect.frame(n)
                    ok, data = cv.imencode(".png", pixels, [cv.IMWRITE_PNG_COMPRESSION, 4])
                    if not ok:
                        raise ValueError(name)
                    blob = data.tobytes()
                mov(pixels)
                archive.writestr(f"BossTitle/{name}", blob)
                if n == 135:
                    still.write_bytes(blob)
                preview[band] = composite(backdrop[band], pixels[band])
                mp4(preview)
                report(n, start)
        pack.replace(DEST / pack.name)
        still.replace(DEST / still.name)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--only", choices=["layers", "title", "all"], default="all")
    p.add_argument("--device", choices=["auto", "cpu", "cuda"], default="auto")
    p.add_argument("--encoder", choices=["auto", "x264", "nvenc"], default="auto")
    p.add_argument(
        "--from-png", type=Path, help="复用已渲染的 4K 标题 PNG 序列，默认从矢量轮廓绘制"
    )
    args = p.parse_args()
    if args.only == "layers" and args.from_png:
        p.error("--from-png 仅用于主标题")
    DEST.mkdir(exist_ok=True, parents=True)
    if args.only != "title":
        layers()
    if args.only != "layers":
        title(args.from_png, args.device, args.encoder)
    print(DEST)
