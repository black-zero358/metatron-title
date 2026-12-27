"""Run from the project folder with uv run render.py --help."""

import os
import sys

os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")
os.environ.setdefault("OMP_NUM_THREADS", "3")
import argparse
from contextlib import ExitStack
from pathlib import Path
from time import perf_counter

import cv2 as cv

from bossfx.engine import Title
from bossfx.export import write_png, writer
from bossfx.layers import flatten, neutral, shade
from bossfx.letters import SUBTITLE, TITLE
from bossfx.paint import HEIGHT, WIDTH, composite, raster_scale
from bossfx.timeline import END, ORIGIN, START


def options():
    p = argparse.ArgumentParser(description="按原片 60 fps 帧号重绘标题。F000 对应原片 01:50.000。")
    p.add_argument("-o", "--output", type=Path, help="透明 .mov、深蓝底 .mp4 或单帧 .png")
    p.add_argument("--preview", type=Path, help="导出透明 MOV 或 PNG 序列时同步生成的 .mp4")
    p.add_argument(
        "--device",
        choices=["auto", "cpu", "cuda"],
        default="auto",
        help="拟合特效计算设备，默认优先 CUDA，不可用时回退到 CPU",
    )
    p.add_argument(
        "--encoder",
        choices=["auto", "x264", "nvenc"],
        default="auto",
        help="MP4 编码器，默认优先 NVENC，指定 --device cpu 时默认用 x264",
    )
    size = p.add_mutually_exclusive_group()
    size.add_argument(
        "--resolution",
        "-r",
        default="1080p",
        metavar="1080p|4k",
        help="输出分辨率，默认 1080p。4k 为 3840×2160",
    )
    size.add_argument(
        "--4k",
        dest="resolution",
        action="store_const",
        const="4k",
        help="按 3840×2160 绘制，等同于 --resolution 4k",
    )
    p.add_argument(
        "--sharpness",
        type=float,
        metavar="0..2",
        help="字形边缘清晰度，0 保留原始柔光，4K 默认 1，1080p 默认 0",
    )
    p.add_argument("--title", default=TITLE, help="主标题文本")
    p.add_argument("--subtitle", default=SUBTITLE, help="横线下的小标题文本")
    p.add_argument("--no-subtitle", action="store_true", help="隐藏横线下的小标题")
    p.add_argument("--font", type=Path, help="指定主标题字体文件，如 C:/Windows/Fonts/msyhbd.ttc")
    p.add_argument(
        "--layer",
        choices=["title", "caption", "shade", "both", "all"],
        default="title",
        help="title 主效果，caption 底部双行，shade 底衬，both 主效果和双行，all 三层",
    )
    p.add_argument("--frame", type=int, help="渲染相对帧号对应的单帧透明 PNG")
    p.add_argument("--start", type=int, default=START, help=f"开始帧，包含，默认 {START}")
    p.add_argument("--end", type=int, default=END, help=f"结束帧，不包含，默认 {END}")
    p.add_argument("--png-dir", type=Path, help="输出 PNG 序列，文件名使用原片的零起始绝对帧号")
    p.add_argument("--no-lights", dest="lights", action="store_false", help="关闭散布的星芒")
    p.add_argument("--no-line", dest="line", action="store_false", help="关闭水平光线和中央十字星")
    p.add_argument("--no-burst", dest="burst", action="store_false", help="关闭大范围曝光光晕")
    p.add_argument(
        "--analytic",
        dest="calibrated",
        action="store_false",
        help="用解析公式替代拟合折射、边缘响应和闪光场",
    )
    a = p.parse_args()
    try:
        a.scale = raster_scale(a.resolution)
    except ValueError as exc:
        p.error(str(exc))
    if a.sharpness is not None and not 0 <= a.sharpness <= 2:
        p.error("--sharpness 必须在 0 到 2 之间")
    default_dir = Path("output/4K" if a.scale == 2 else "output")
    if a.no_subtitle:
        a.subtitle = ""
    if a.font and not a.font.is_file():
        p.error(f"字体不存在 {a.font}")
    if not a.title.strip():
        p.error("主标题不能为空")
    if a.frame is not None:
        a.start, a.end = a.frame, a.frame + 1
        if a.png_dir:
            p.error("单帧请使用 -o frame.png")
        a.output = a.output or default_dir / f"Frame-{ORIGIN + a.frame:05d}.png"
        if a.output.suffix.lower() != ".png":
            p.error("--frame 指定的输出须为 PNG")
    elif a.output and a.output.suffix.lower() not in {".mp4", ".mov"}:
        p.error("视频请用 .mov 或 .mp4，PNG 序列请用 --png-dir")
    elif not a.png_dir and not a.output:
        a.output = default_dir / "Custom.mov"
    if a.preview and (
        a.preview.suffix.lower() != ".mp4"
        or a.frame is not None
        or (a.output and a.output.suffix.lower() != ".mov")
    ):
        p.error("--preview 需要 .mp4 文件名，且仅能与透明 MOV 或 PNG 序列一起使用")
    if a.device == "cpu" and a.encoder == "auto":
        a.encoder = "x264"
    if not START <= a.start < a.end <= END:
        p.error(f"有效帧号为 {START} 到 {END - 1}")
    return a


def run(a):
    cv.setNumThreads(3)
    t = perf_counter()
    width, height = WIDTH * a.scale, HEIGHT * a.scale
    print(f"{width}×{height}  60 fps  {a.end - a.start} 帧", flush=True)
    if a.layer != "shade":
        effect = Title(
            a.title,
            a.subtitle,
            a.font,
            caption=a.layer != "title",
            lights=a.lights,
            line=a.line,
            burst=a.burst,
            calibrated=a.calibrated,
            resolution=a.resolution,
            sharpness=a.sharpness,
            device=a.device,
        )
    with ExitStack() as ctx:
        mov = preview = None
        if a.output and a.output.suffix.lower() == ".mov":
            mov = ctx.enter_context(writer(a.output, width, height))
        mp4 = a.preview or (a.output if a.output and a.output.suffix.lower() == ".mp4" else None)
        if mp4:
            preview = ctx.enter_context(writer(mp4, width, height, encoder=a.encoder))
            backdrop = neutral(a.scale)
        for n in range(a.start, a.end):
            if a.layer == "shade":
                shot = shade(n, a.scale)
            elif a.layer == "caption":
                shot = effect.caption_frame(n)
            elif a.layer == "all":
                shot = flatten(effect.frame(n), n)
            else:
                shot = effect.frame(n)
            if a.frame is not None:
                write_png(a.output, shot)
            if a.png_dir:
                write_png(a.png_dir / f"{n + ORIGIN:05d}.png", shot)
            if mov:
                mov(shot)
            if preview:
                preview(composite(backdrop, shot))
            if n % 15 == 0 or n + 1 == a.end:
                print(
                    f"F{n:03d}  {n - a.start + 1}/{a.end - a.start}  {perf_counter() - t:.1f}s",
                    flush=True,
                )
    if a.layer != "shade" and effect.accel.cp is not None:
        print("拟合特效已使用 CUDA")
    for dest in (a.output, a.png_dir, a.preview):
        if dest:
            print(dest.resolve())


if __name__ == "__main__":
    if os.name == "nt":
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    run(options())
