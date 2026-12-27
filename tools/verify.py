"""Frame-address verification, lossless round trips and local similarity checks."""

import csv
import hashlib
import json
import subprocess
import cv2 as cv
from assemble import LAYERS, VIDEOS, path, picture
from cache import START, END, ROOT, store, read_raw, np
from bossfx.timeline import ORIGIN, FPS, sample
from bossfx.layers import separate, shade
from bossfx.paint import TOP, BOTTOM

DOCS = ROOT / "docs"
COUNT = END - START


def hashes(file, pixfmt, original=False):
    command = ["ffmpeg", "-v", "error", "-threads", "4", "-i", str(file), "-map", "0:v:0", "-an"]
    if original:
        command += [
            "-vf",
            f"select='between(n,{ORIGIN + START},{ORIGIN + END - 1})'",
            "-frames:v",
            str(COUNT),
        ]
    command += [
        "-fps_mode",
        "passthrough",
        "-pix_fmt",
        pixfmt,
        "-c:v",
        "rawvideo",
        "-hash",
        "sha256",
        "-f",
        "framehash",
        "pipe:1",
    ]
    output = subprocess.check_output(command, text=True, encoding="utf-8")
    return parse_hashes(output)


def parse_hashes(text):
    digests = [s.rsplit(",", 1)[-1].strip() for s in text.splitlines() if s and not s.startswith("#")]
    assert len(digests) == COUNT, len(digests)
    return digests


def checksum(array):
    return hashlib.sha256(memoryview(np.ascontiguousarray(array)).cast("B")).hexdigest()


def metadata(name, *, file=None, dimensions=None):
    file = file or path(name)
    dimensions = dimensions or (3840 if name == "Pair" else 1920, 1080)
    info = json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "stream=codec_name,codec_type,pix_fmt,width,height,start_time,duration,nb_frames,r_frame_rate,avg_frame_rate,time_base:frame=best_effort_timestamp",
                "-of",
                "json",
                str(file),
            ]
        )
    )
    assert len(info["streams"]) == 1
    s = info["streams"][0]
    assert (s["width"], s["height"]) == dimensions
    assert s["codec_type"] == "video" and s["r_frame_rate"] == s["avg_frame_rate"] == "60/1"
    assert int(s["nb_frames"]) == COUNT and abs(float(s["duration"]) - COUNT / FPS) < 1e-6
    assert s["time_base"] == "1/60000" and float(s["start_time"]) == 0.0
    assert [int(f["best_effort_timestamp"]) for f in info["frames"]] == [
        1000 * i for i in range(COUNT)
    ]
    assert s["pix_fmt"] == ("argb" if name in LAYERS else "yuv420p")
    s["size"] = file.stat().st_size
    s["pts_ok"] = True
    return s


def references(raw, source=None, use_file=None):
    if source:
        expected = hashes(source, "bgr24", original=True)
    else:
        expected = parse_hashes(use_file.read_text(encoding="utf-8"))
    for i, check in enumerate(expected):
        assert check == checksum(raw[i]), f"reference frame {i + START}"
    return len(expected)


def roundtrip(layers, name):
    digest = hashes(path(name), "bgra")
    output = []
    for i, n in enumerate(range(START, END)):
        if name == "Shade":
            img = shade(n)
        elif name == "Caption":
            img = separate(layers[i], "caption")
        else:
            img = separate(layers[i], "title")
        assert checksum(img) == digest[i], f"{name} changed in frame {n}"
        a = img[:, :, 3]
        if name == "BossTitle":
            assert not a[: TOP + 1].any() and not a[BOTTOM - 1 :].any(), f"cropped boundary at {n}"
        if name == "Caption":
            assert not a[:BOTTOM].any()
        output.append(cv.countNonZero(a))
    return output


def gray(frame):
    return cv.cvtColor(frame, cv.COLOR_BGR2GRAY)


def metrics(n, ref, generated):
    roi = np.s_[557:753, :]
    ref_gray = gray(ref[roi])
    gen_gray = gray(generated[roi])
    mae = float(cv.absdiff(ref[roi], generated[roi]).mean())
    if 40 <= n <= 42:
        mask_ref = ref_gray <= 109
        mask_gen = gen_gray <= 109
        basis = "dark"
    elif 80 <= n <= 280:
        mask_ref = ref_gray >= 225
        mask_gen = gen_gray >= 225
        basis = "bright"
    else:
        return round(mae, 4), "", ""
    iou = (mask_ref & mask_gen).sum() / max(1, (mask_ref | mask_gen).sum())
    return round(mae, 4), basis, round(float(iou), 6)


def stats(rows):
    groups = {}
    for phase, lo, hi in (
        ("stars", 4, 12),
        ("prism", 13, 30),
        ("collapse", 31, 38),
        ("reverse", 40, 42),
        ("impact", 44, 64),
        ("settle", 65, 79),
        ("hold", 122, 241),
        ("wipe", 246, 270),
    ):
        subset = [r for r in rows if lo <= r["F"] <= hi]
        iou = [r["iou"] for r in subset if r["iou"] != ""]
        group = {
            "start": lo,
            "last": hi,
            "mean_abs_rgb_error": round(float(np.mean([r["rgb_mae"] for r in subset])), 3),
        }
        if iou:
            group["mean_iou"] = round(float(np.mean(iou)), 5)
            group["min_iou"] = round(float(np.min(iou)), 5)
        groups[phase] = group
    return groups


def main():
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(description=__doc__)
    opt = parser.add_mutually_exclusive_group(required=True)
    opt.add_argument(
        "--source", type=Path, help="independently decode from the beginning of the original"
    )
    opt.add_argument(
        "--reference-hashes", type=Path, help="FFmpeg framehash from independent full-file decode"
    )
    args = parser.parse_args()
    maps = store("layers", 4)
    plates = store("plate", 3)
    raw = read_raw()
    report = {
        "frame_count": COUNT,
        "fps": FPS,
        "first_source_frame": ORIGIN + START,
        "last_source_frame": ORIGIN + END - 1,
    }
    report["verified_source_frames"] = references(raw, args.source, args.reference_hashes)
    meta = {}
    coverage = {}
    for name in VIDEOS:
        meta[name] = metadata(name)
        if name in LAYERS:
            coverage[name] = roundtrip(maps, name)
            valid = np.flatnonzero(coverage[name]) + START
            meta[name].update(
                lossless_frames=COUNT, first_alpha_F=int(valid.min()), last_alpha_F=int(valid.max())
            )
        print(name, "OK", meta[name], flush=True)
    rows = []
    for i, n in enumerate(range(START, END)):
        out = picture(plates[i], maps[i], n)
        mad, basis, iou = metrics(n, raw[i], out)
        row = {
            "index": i,
            "source_frame": n + ORIGIN,
            "F": n,
            "phase": sample(n).phase,
            **{name + "_nonzero_alpha": coverage[name][i] for name in LAYERS},
            "rgb_mae": mad,
            "mask": basis,
            "iou": iou,
        }
        rows.append(row)
    report["files"] = meta
    report["regions"] = stats(rows)
    with open(DOCS / "validation.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    (DOCS / "validation.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(report["regions"])


if __name__ == "__main__":
    main()
