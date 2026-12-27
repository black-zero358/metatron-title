"""Decode and validate every frame in the native UHD package, independent of source footage."""

import json
import subprocess
from zipfile import ZipFile

from uhd import DEST, FRAMES, ROOT, ORIGIN, SIZE, SCALE, Title, decode_png, shade
from verify import metadata
import cv2 as cv
import numpy as np

from bossfx.paint import TOP, BOTTOM, composite
from bossfx.layers import neutral


def compare(name, expected):
    file = DEST / (name + ".mov")
    stream = metadata(name, file=file, dimensions=SIZE)
    assert stream["codec_name"] == "qtrle"
    command = [
        "ffmpeg",
        "-v",
        "error",
        "-threads",
        "3",
        "-i",
        str(file),
        "-map",
        "0:v:0",
        "-fps_mode",
        "passthrough",
        "-pix_fmt",
        "bgra",
        "-f",
        "rawvideo",
        "pipe:1",
    ]
    shape = (SIZE[1], SIZE[0], 4)
    size = SIZE[0] * SIZE[1] * 4
    visible = []
    with subprocess.Popen(command, stdout=subprocess.PIPE) as process:
        try:
            for n in FRAMES:
                frame = expected(n)
                data = process.stdout.read(size)
                assert len(data) == size, (name, n, "short decode")
                decoded = np.frombuffer(data, np.uint8).reshape(shape)
                assert np.array_equal(decoded, frame), (name, n, "BGRA mismatch")
                if name == "BossTitle":
                    assert not (
                        frame[: TOP * SCALE + 1].any() or frame[BOTTOM * SCALE - 1 :].any()
                    ), (name, n, "cropping")
                if name == "Caption":
                    assert not frame[: BOTTOM * SCALE].any(), (name, n, "unexpected upper layer")
                if frame[:, :, 3].any():
                    visible.append(n)
                if (n - FRAMES.start + 1) % 60 == 0:
                    print(name, n, flush=True)
            assert not process.stdout.read(1)
            assert process.wait() == 0
        finally:
            if process.poll() is None:
                process.kill()
    limits = {"BossTitle": (4, 291), "Caption": (-2, 250), "Shade": (33, 290)}
    lo, hi = limits[name]
    assert visible == list(range(lo, hi + 1)), (name, visible[:1], visible[-1:])
    stream.update(lossless_bgra_frames=len(FRAMES), first_visible=lo, last_visible=hi)
    return stream


def edge_check():
    # Same field of view, centred on the left upright of M. Use a local
    # brightness step, not the sharpness of the stars or the background.
    results = {}
    for scale, label, file in [
        (1, "hd_lanczos", DEST.parent / "Title.png"),
        (2, "uhd", DEST / "Title.png"),
    ]:
        image = cv.imdecode(np.frombuffer(file.read_bytes(), np.uint8), -1)
        pixels = composite(neutral(scale), image)
        if scale == 1:
            pixels = cv.resize(pixels, SIZE, interpolation=cv.INTER_LANCZOS4)
        roi = cv.cvtColor(pixels[1200:1380, 59:100], cv.COLOR_BGR2GRAY).astype("f")
        results[label] = float(np.median(np.max(np.diff(roi, axis=1), axis=1)))
    assert results["uhd"] > results["hd_lanczos"]
    return {"frame": 135, "crop_xywh": [59, 1200, 41, 180], "median_peak_luma_step_8bit": results}


def check():
    report = {}
    effect = Title(resolution="4k", caption=True)
    report["Caption"] = compare("Caption", effect.caption_frame)
    report["Shade"] = compare("Shade", lambda n: shade(n, SCALE))
    pack = DEST / "BossTitle-frames.zip"
    with ZipFile(pack) as z:

        def name(n):
            return f"BossTitle/{ORIGIN + n:05d}.png"

        assert z.namelist() == [name(n) for n in FRAMES]
        assert z.read(name(135)) == (DEST / "Title.png").read_bytes()
        report["BossTitle"] = compare("BossTitle", lambda n: decode_png(z.read(name(n))))
    report["PNG"] = {
        "count": len(FRAMES),
        "first": ORIGIN + FRAMES.start,
        "last": ORIGIN + FRAMES.stop - 1,
        "size": pack.stat().st_size,
    }
    report["Isolated"] = metadata("Isolated", file=DEST / "Isolated.mp4", dimensions=SIZE)
    assert report["Isolated"]["codec_name"] == "h264"
    if (DEST.parent / "Title.png").is_file():
        report["edge_sample"] = edge_check()
    dest = ROOT / "docs/uhd.json"
    dest.parent.mkdir(exist_ok=True)
    dest.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(dest, flush=True)


if __name__ == "__main__":
    check()
