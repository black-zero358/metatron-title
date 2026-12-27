"""Stream full-resolution frames. The temporary file is committed on success."""

import os
import shutil
import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path

import cv2 as cv
import numpy as np

from .paint import HEIGHT, WIDTH
from .timeline import FPS


def write_png(path, image):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    ok, data = cv.imencode(".png", image, [cv.IMWRITE_PNG_COMPRESSION, 4])
    if not ok:
        raise RuntimeError("PNG 编码失败")
    path.write_bytes(data.tobytes())


def ffmpeg_options(path):
    if path.suffix.lower() == ".mov":
        return 4, ["-c:v", "qtrle", "-pix_fmt", "argb", "-g", "30", "-movflags", "+faststart"]
    if path.suffix.lower() == ".mp4":
        return 3, [
            "-vf",
            "scale=in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p",
            "-c:v",
            "libx264",
            "-threads",
            "5",
            "-preset",
            "fast",
            "-crf",
            "14",
            "-colorspace",
            "bt709",
            "-color_primaries",
            "bt709",
            "-color_trc",
            "bt709",
            "-g",
            "12",
            "-keyint_min",
            "12",
            "-sc_threshold",
            "0",
            "-bf",
            "0",
            "-movflags",
            "+faststart",
        ]
    raise ValueError("视频格式须为 .mov 或 .mp4")


@contextmanager
def writer(target, width=WIDTH, height=HEIGHT):
    """Write 8-bit straight BGRA to lossless MOV or opaque BGR to H.264 MP4."""
    path = Path(target).resolve()
    channels, args = ffmpeg_options(path)
    if not shutil.which("ffmpeg"):
        raise FileNotFoundError("请将 FFmpeg 加入 PATH。单帧和 PNG 序列不需要 FFmpeg。")
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        prefix=".render-", suffix=path.suffix, dir=path.parent, delete=False
    ) as tmp:
        out = Path(tmp.name)
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-nostdin",
        "-y",
        "-f",
        "rawvideo",
        "-video_size",
        f"{width}x{height}",
        "-framerate",
        str(FPS),
        "-pixel_format",
        "bgra" if channels == 4 else "bgr24",
        "-i",
        "pipe:0",
        "-an",
        *args,
        "-video_track_timescale",
        "60000",
        str(out),
    ]
    try:
        with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:

            def push(image):
                if image.shape != (height, width, channels) or image.dtype != np.uint8:
                    raise ValueError(f"帧规格错误 {image.shape} {image.dtype}")
                proc.stdin.write(memoryview(np.ascontiguousarray(image)).cast("B"))

            yield push
            proc.stdin.close()
            status = proc.wait()
            if status:
                raise subprocess.CalledProcessError(status, cmd)
        os.replace(out, path)
    finally:
        out.unlink(missing_ok=True)
