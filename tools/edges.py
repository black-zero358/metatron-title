"""Supplementary timing diagnostic on the rendered Compare.mp4. No exported frame is retimed."""

import csv
import cv2 as cv
import numpy as np
from source import ROOT
from bossfx.timeline import START, END, ORIGIN


def edges(band):
    # Center the measurement on the glyphs and suppress slowly moving lighting.
    x = band[39:176].astype("f")
    y = x - cv.GaussianBlur(x, (0, 0), 4.0)
    return y / max(1e-5, float(np.sqrt(np.sum(y * y))))


def run():
    cap = cv.VideoCapture(str(ROOT / "output/Compare.mp4"))
    orig, rebuilt = [], []
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            frame = cv.resize(
                cv.cvtColor(frame, cv.COLOR_BGR2GRAY), (768, 432), interpolation=cv.INTER_AREA
            )
            orig.append(edges(frame[:216]))
            rebuilt.append(edges(frame[216:]))
    finally:
        cap.release()
    assert len(orig) == END - START
    offsets = []
    with open(ROOT / "docs/edges.csv", "w", newline="", encoding="utf-8-sig") as file:
        output = csv.writer(file)
        output.writerow(
            [
                "source_frame",
                "F",
                "corr_-2",
                "corr_-1",
                "corr_0",
                "corr_+1",
                "corr_+2",
                "best_offset",
                "best_minus_same",
            ]
        )
        for i, im in enumerate(rebuilt):
            scores = {
                d: float(np.sum(orig[i + d] * im)) for d in range(-2, 3) if 0 <= i + d < len(orig)
            }
            best = max(scores, key=lambda d: (scores[d], -abs(d)))
            offsets.append(best)
            values = [round(scores[d], 6) if d in scores else "" for d in range(-2, 3)]
            output.writerow(
                [ORIGIN + START + i, START + i, *values, best, round(scores[best] - scores[0], 6)]
            )
    for lo, hi in [(4, 12), (13, 30), (31, 37), (38, 45), (46, 66), (242, 274)]:
        seq = offsets[lo - START : hi - START + 1]
        print(lo, hi, seq.count(0), "/", len(seq))


if __name__ == "__main__":
    run()
