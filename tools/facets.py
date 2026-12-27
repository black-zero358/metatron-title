"""Recover the thin specular edges as coloured line segments, not a frame texture."""

from source import CACHE, DATA, read_raw
import cv2 as cv
import numpy as np
import json
from bossfx.letters import title_mask
from bossfx.paint import project
from bossfx.timeline import sample


def facets(r, n, detector, ink):
    shot = r[n, 390:932]
    gray = cv.cvtColor(shot, cv.COLOR_BGR2GRAY)
    seg = detector.detect(gray)[0].reshape(-1, 4)
    vec = seg[:, 2:] - seg[:, :2]
    mag = np.linalg.norm(vec, axis=1)
    slope = abs(vec[:, 0]) / (abs(vec[:, 1]) + 0.001)
    use = (mag >= 19) & (mag < 224) & (slope > 0.034) & (slope < 1.36)
    lines = seg[use]
    points = (
        lines[:, None, :2] + vec[use, None, :] * np.linspace(0.05, 0.95, 20, dtype="f")[None, :, None]
    )
    normal = vec[use][:, ::-1] * np.float32([1, -1]) / mag[use, None]
    rays = np.linspace(-5, 5, 11, dtype="f")
    pts = points[:, :, None, :] + normal[:, None, None, :] * rays[None, None, :, None]
    x = np.clip(np.round(pts[:, :, :, 0]).astype(int), 0, 1919)
    y = np.clip(np.round(pts[:, :, :, 1]).astype(int), 0, gray.shape[0] - 1)
    color = shot[y, x].astype("f")
    light = gray[y, x].astype("f")
    # Keep high-contrast, narrow edges descending on the fractured lattice;
    # normal letter boundaries have a monotone profile across the normal.
    grad = np.abs(light[:, :, 3:7] - light[:, :, 4:8]).max(2)
    ridge = np.abs(light[:, :, 3:8] - 0.5 * (light[:, :, 0:5] + light[:, :, 6:11])).max(2)
    hi = light.max(2)
    lo = light.min(2)
    energy = ((grad > 53) & (ridge > 57) & (hi - lo > 115)).mean(1)
    active = cv.dilate(ink, np.ones((133, 109), "uint8"))[y[:, :, 5] + 70, x[:, :, 5]].mean(1)
    selected = (energy > 0.20) & (active > 0.35)
    out = []
    for line, w, s, l, c in zip(
        lines[selected], normal[selected], energy[selected], light[selected], color[selected]
    ):
        x1, y1, x2, y2 = line
        # Determine both sides of the crease and record subpixel width.
        profile = l.mean(0)
        lightidx = int(np.argmax(profile[2:9])) + 2
        darkidx = int(np.argmin(profile[2:9])) + 2
        for slot in (darkidx, lightidx):
            offset = slot - 5
            if abs(offset) > 3.1 or (profile[slot] > 94 if slot == darkidx else profile[slot] < 162):
                continue
            pigment = np.mean(c[:, slot], 0)
            color8 = [round(v) for v in pigment]
            out.append(
                [
                    round(float(x1 + w[0] * offset), 1),
                    round(float(390 + y1 + w[1] * offset), 1),
                    round(float(x2 + w[0] * offset), 1),
                    round(float(390 + y2 + w[1] * offset), 1),
                    *color8,
                    int(min(254, 100 + 180 * s)),
                ]
            )
    return out


if __name__ == "__main__":
    detector = cv.createLineSegmentDetector(cv.LSD_REFINE_STD, scale=0.85)
    r = read_raw()[12:]
    plane = title_mask().astype("f") / 255
    result = {}
    for n in range(13, 32):
        lines = facets(r, n, detector, project(plane, sample(n).zoom))
        print(n, len(lines))
        result[n] = lines
        if n in [13, 18, 24]:
            im = np.full((640, 1920, 3), [139, 93, 60], "uint8")
            for x, y, x1, y1, b, g, v, a in lines:
                cv.line(
                    im, (int(x), int(y) - 320), (int(x1), int(y1) - 320), (b, g, v), 1, cv.LINE_AA
                )
            cv.imwrite(
                str(CACHE / f"edges{n}.png"), cv.resize(im, (1236, 412), interpolation=cv.INTER_AREA)
            )
    (DATA / "facets.json").write_text(json.dumps(result, separators=(",", ":")), encoding="utf-8")
