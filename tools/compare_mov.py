"""Compare two straight-alpha movies as decoded RGBA8, independent of container time bases.

uv run python tools/compare_mov.py browser.mov native.mov --csv .work/frames.csv
"""

import argparse
import csv
import json
import subprocess
from contextlib import contextmanager
from fractions import Fraction
from pathlib import Path

import numpy as np


def probe_json(*args):
    data = subprocess.check_output(["ffprobe", "-v", "error", "-of", "json", *args])
    return json.loads(data)


def probe(path, alpha_formats):
    # Only timestamps and stream metadata are retained. Compare rational seconds,
    # so e.g. a step of 1/60 and a step of 1000/60000 are treated identically.
    info = probe_json(
        "-threads", "1", "-select_streams", "v:0", "-show_entries",
        "stream=width,height,pix_fmt,codec_name,avg_frame_rate,time_base,nb_frames,duration_ts"
        ":frame=pts,duration",
        str(path.resolve()),
    )
    frames = info.get("frames", [])
    if not frames:
        raise ValueError(f"{path} 没有可解码的视频帧")
    stream = info["streams"][0]
    if stream["pix_fmt"] not in alpha_formats:
        raise ValueError(f"{path} 的 {stream['pix_fmt']} 像素格式没有 Alpha 通道")
    if int(stream.get("nb_frames", len(frames))) != len(frames):
        raise ValueError(f"{path} 的容器帧数与实际帧数不同")
    rate = Fraction(stream["avg_frame_rate"])
    tick = Fraction(stream["time_base"])
    if rate <= 0 or tick <= 0 or "pts" not in frames[0]:
        raise ValueError(f"{path} 缺少有效帧率、时基或起始 PTS")
    start = frames[0]["pts"] * tick
    for i, frame in enumerate(frames):
        if "pts" not in frame or frame["pts"] * tick != start + i / rate:
            raise ValueError(f"{path} 第 {i + 1} 帧的 PTS 偏离恒定帧率时间轴")
        if frame.get("duration") and frame["duration"] * tick != 1 / rate:
            raise ValueError(f"{path} 第 {i + 1} 帧的时长与帧率不符")
    if "duration_ts" in stream and stream["duration_ts"] * tick != len(frames) / rate:
        raise ValueError(f"{path} 时长与帧数不符")
    return {
        "width": stream["width"], "height": stream["height"], "frames": len(frames),
        "fps": str(rate), "first_pts_seconds": str(start),
        "time_base": str(tick), "codec": stream["codec_name"], "pix_fmt": stream["pix_fmt"],
    }


@contextmanager
def decode(path):
    command = [
        "ffmpeg", "-v", "error", "-xerror", "-nostdin", "-threads", "1",
        "-filter_threads", "1", "-i", str(path.resolve()), "-map", "0:v:0",
        "-fps_mode", "passthrough", "-threads", "1", "-pix_fmt", "rgba",
        "-f", "rawvideo", "pipe:1",
    ]
    with subprocess.Popen(command, stdout=subprocess.PIPE) as proc:
        try:
            yield proc.stdout
            if proc.stdout.read(1):
                raise ValueError(f"{path} 解码帧数超过探测值")
            if proc.wait() != 0:
                raise ValueError(f"{path} 解码失败")
        finally:
            if proc.poll() is None:
                proc.kill()


def measure(left, right, pixels):
    rgba = alpha = premul = changed = alpha_changed = 0
    max_rgba = max_alpha = max_premul = 0
    # Read in blocks of at most 1 MiB per stream, even for a UHD frame.
    for start in range(0, pixels, 262144):
        size = 4 * min(262144, pixels - start)
        a, b = left.read(size), right.read(size)
        if len(a) != size or len(b) != size:
            raise ValueError("视频在帧内提前结束")
        if a == b:
            continue
        idx = np.flatnonzero(np.frombuffer(a, "u4") != np.frombuffer(b, "u4"))
        changed += len(idx)
        x, y = (np.frombuffer(data, "u1").reshape(-1, 4)[idx].astype("i4") for data in (a, b))
        diff = np.abs(x - y)
        alpha_changed += int(np.count_nonzero(diff[:, 3]))
        rgba += int(diff.sum(dtype=np.int64))
        alpha += int(diff[:, 3].sum(dtype=np.int64))
        max_rgba = max(max_rgba, int(diff.max()))
        max_alpha = max(max_alpha, int(diff[:, 3].max()))
        # Take the difference before dividing by 255 to preserve sub-byte precision.
        rgb = np.abs(x[:, :3] * x[:, 3:] - y[:, :3] * y[:, 3:])
        premul += int(rgb.sum(dtype=np.int64))
        max_premul = max(max_premul, int(rgb.max()))
    return {
        "rgba_diff_pixels": changed, "alpha_diff_pixels": alpha_changed,
        "rgba_mae": rgba / (4 * pixels), "alpha_mae": alpha / pixels,
        "premul_rgb_mae": premul / (255 * 3 * pixels),
        "rgba_max": max_rgba, "alpha_max": max_alpha, "premul_rgb_max": max_premul / 255,
    }


def compare(left, right, start=-12):
    formats = probe_json("-show_pixel_formats", "-show_entries", "pixel_format=name:pixel_format_flags=alpha")
    alpha_formats = {p["name"] for p in formats["pixel_formats"] if p["flags"]["alpha"]}
    a, b = (probe(path, alpha_formats) for path in (left, right))
    for key in ("width", "height", "frames", "fps", "first_pts_seconds"):
        if a[key] != b[key]:
            raise ValueError(f"两份视频的 {key} 不同，分别为 {a[key]} 和 {b[key]}")
    pixels = a["width"] * a["height"]
    rows = []
    with decode(left) as x, decode(right) as y:
        for i in range(a["frames"]):
            pts = Fraction(a["first_pts_seconds"]) + i / Fraction(a["fps"])
            rows.append({"frame": start + i, "pts_seconds": str(pts), **measure(x, y, pixels)})
    totals = {
        "left": a, "right": b, "pts_match": True, "pixels": pixels * len(rows),
        "exact_rgba_frames": sum(r["rgba_diff_pixels"] == 0 for r in rows),
        "exact_alpha_frames": sum(r["alpha_diff_pixels"] == 0 for r in rows),
    }
    for key in ("rgba_diff_pixels", "alpha_diff_pixels"):
        totals[key] = sum(r[key] for r in rows)
    for key in ("rgba", "alpha", "premul_rgb"):
        totals[key + "_max"] = max(r[key + "_max"] for r in rows)
        field = key + "_mae"
        totals[field] = sum(r[field] for r in rows) / len(rows)
        worst = max(rows, key=lambda row: row[field])
        totals["worst_" + field] = {"frame": worst["frame"], "value": worst[field]}
    return totals, rows


def main():
    parser = argparse.ArgumentParser(description="核对两份恒定帧率透明 MOV 的时间轴和逐帧误差，按 RGBA8 全画面计算。")
    parser.add_argument("left", type=Path)
    parser.add_argument("right", type=Path)
    parser.add_argument("--start", type=int, default=-12, help="首帧标签，默认 -12，不跳过任何帧")
    parser.add_argument("--csv", type=Path, help="另存逐帧指标 CSV")
    parser.add_argument("--json", type=Path, help="另存汇总 JSON")
    parser.add_argument("--require-exact", action="store_true", help="若有 RGBA 差异则返回退出码 1")
    args = parser.parse_args()
    outputs = [p.resolve() for p in (args.csv, args.json) if p]
    if len(set(outputs)) != len(outputs) or {args.left.resolve(), args.right.resolve()}.intersection(outputs):
        parser.error("输出文件路径不能重复或覆盖输入视频")
    try:
        totals, rows = compare(args.left, args.right, args.start)
        report = json.dumps(totals, indent=2, ensure_ascii=False)
        if args.csv:
            with args.csv.open("w", newline="", encoding="utf-8") as out:
                table = csv.DictWriter(out, fieldnames=rows[0])
                table.writeheader()
                table.writerows(rows)
        if args.json:
            args.json.write_text(report + "\n", encoding="utf-8")
        print(report)
    except (OSError, ValueError, ZeroDivisionError, subprocess.CalledProcessError) as error:
        parser.error(str(error))
    if args.require_exact and totals["rgba_diff_pixels"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
