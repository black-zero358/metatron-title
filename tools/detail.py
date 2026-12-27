"""An exact-pixel A/B card for the 4K still. Uses the local, rendered title layers."""

from pathlib import Path
from zipfile import ZipFile
import cv2 as cv
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from source import ROOT
from bossfx.paint import composite
from bossfx.timeline import ORIGIN, FPS
from bossfx.layers import neutral
from bossfx.export import write_png


def proof():
    base = ROOT / "output"
    hd = cv.imread(str(base / "Title.png"), cv.IMREAD_UNCHANGED)
    uhd = cv.imread(str(base / "4K/Title.png"), cv.IMREAD_UNCHANGED)
    if hd is None or uhd is None:
        raise FileNotFoundError("Please render the two F135 title stills first")
    # Use the same backdrop and resample only the flattened HD reference.
    large = composite(neutral(2), uhd)
    prior = cv.resize(composite(neutral(), hd), (3840, 2160), interpolation=cv.INTER_LANCZOS4)
    fnt = Path("C:/Windows/Fonts/msyhbd.ttc")
    chinese = fnt.is_file()
    if not chinese:
        fnt = Path("DejaVuSans-Bold.ttf")
    main = ImageFont.truetype(str(fnt), 24)
    mono = ImageFont.truetype("C:/Windows/Fonts/consola.ttf" if chinese else "DejaVuSansMono.ttf", 17)
    stage = Image.new("RGB", (1440, 644), (9, 15, 28))
    d = ImageDraw.Draw(stage)
    colors = ((200, 211, 233), (247, 219, 175))
    tags = ["1080p 放大至 4K", "原生 4K"] if chinese else ["1080p enlarged to UHD", "Native UHD"]
    for i, (image, tag) in enumerate(zip([prior, large], tags)):
        x = 24 + i * 704
        d.text((x, 20), tag, font=main, fill=colors[i], anchor="lt")
        d.text(
            (x + 687, 26),
            "LANCZOS  2:1" if not i else "UHD  1:1",
            font=mono,
            fill=colors[i],
            anchor="rt",
        )
        stage.paste(Image.fromarray(image[1095:1483, 12:700, ::-1]), (x, 66))
        crop = image[1584:1710, 1498:2042]
        # Keep the complete word at 1:1, with equal outer gutters.
        strip = cv.copyMakeBorder(crop, 0, 0, 72, 72, cv.BORDER_REPLICATE)
        stage.paste(Image.fromarray(strip[:, :, ::-1]), (x, 464))
    d.text(
        (24, 611),
        "F135    /    01:52.250    /    60 FPS",
        font=mono,
        fill=(151, 171, 199),
        anchor="lt",
    )
    d.text(
        (1416, 611), "3840 x 2160   /   SHARPNESS  1.0", font=mono, fill=(151, 171, 199), anchor="rt"
    )
    write_png(base / "4K/Sharpness.png", np.ascontiguousarray(np.asarray(stage)[:, :, ::-1]))


def keyframes():
    """Compare animation phases at the same scale, using both lossless packages."""
    root = ROOT / "output"
    packs = [root / name for name in ("BossTitle-frames.zip", "4K/BossTitle-frames.zip")]
    if not all(p.is_file() for p in packs):
        return
    frames = [6, 24, 35, 41, 45, 65, 85, 135, 260, 278]
    ink = (202, 216, 239)
    gold = (247, 219, 175)
    quiet = (145, 169, 199)
    # Match heights and labels across both columns. The crops exclude the
    # separate lower-caption plate and the original scene.
    w, h = 720, 162
    gutter = 12
    x0 = 124
    stage = Image.new(
        "RGB", (x0 + 2 * (w + gutter) + 10, 68 + len(frames) * (h + gutter) + 6), (9, 15, 28)
    )
    d = ImageDraw.Draw(stage)
    font = Path("C:/Windows/Fonts/consola.ttf")

    def face(size):
        return ImageFont.truetype(str(font) if font.is_file() else "DejaVuSansMono.ttf", size)

    main, small = face(22), face(15)
    d.text((18, 25), "FRAME", font=small, fill=quiet, anchor="lt")
    for i, label in enumerate(("1080p", "4K UHD")):
        x = x0 + i * (w + gutter)
        color = gold if i else ink
        d.text((x, 21), label, font=main, fill=color, anchor="lt")
        d.text(
            (x + w, 25),
            ("3840 x 2160" if i else "1920 x 1080") + "   /   60 FPS",
            font=small,
            fill=color,
            anchor="rt",
        )
    with ZipFile(packs[0]) as hd, ZipFile(packs[1]) as uhd:
        for row, n in enumerate(frames):
            name = f"BossTitle/{ORIGIN + n:05d}.png"
            y = 68 + row * (h + gutter)
            d.text((18, y + h // 2 - 21), f"F{n:03d}", font=main, fill=ink, anchor="lt")
            t = (ORIGIN + n) / FPS
            d.text(
                (18, y + h // 2 + 10),
                f"{int(t // 60):02d}:{t % 60:06.3f}",
                font=small,
                fill=quiet,
                anchor="lt",
            )
            for scale, pack in enumerate((hd, uhd), start=1):
                frame = cv.imdecode(np.frombuffer(pack.read(name), np.uint8), cv.IMREAD_UNCHANGED)
                band = slice(460 * scale, 892 * scale)
                samples = composite(neutral(scale)[band], frame[band])
                thumb = cv.resize(samples, (w, h), interpolation=cv.INTER_AREA)
                stage.paste(Image.fromarray(thumb[:, :, ::-1]), (x0 + (scale - 1) * (w + gutter), y))
    write_png(root / "4K/Keyframes.png", np.ascontiguousarray(np.asarray(stage)[:, :, ::-1]))


if __name__ == "__main__":
    proof()
    keyframes()
