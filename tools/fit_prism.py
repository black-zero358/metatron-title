"""Optional fit of the screen material, starting from random weights and local frames.
Requires torch. No weights are downloaded. The runtime only uses numpy + OpenCV.
"""

from source import CACHE, DATA, read_raw
from pathlib import Path
import cv2 as cv
import numpy as np
from recover import frame_prior, separate
from bossfx.paint import blur, ease
import time, argparse
import torch
from torch import nn
from bossfx.prism import support, features
from bossfx.letters import title_mask
from bossfx.paint import project
from bossfx.timeline import sample


def data(plane, r, n, limit):
    ink = project(plane, sample(n).zoom)
    mask = support(ink, n)
    frame, bg, certainty = frame_prior(r, n)
    target = separate(frame, bg, certainty)
    # A clipped white highlight on a pale sky can have almost no difference
    # signal. Restore coverage only near the ink and verified crystal edges.
    hot = ease((np.min(frame, 2) - 0.871) / 0.101)
    proximity = cv.dilate(ink, np.ones((15, 33), "uint8"))
    adjacency = blur(cv.dilate(certainty, np.ones((31, 39), "uint8")), 5)
    cover = hot * proximity * adjacency
    extra = (1.0 - target[:, :, 3]) * cover * 0.86
    target[:, :, :3] += extra[:, :, None] * frame
    target[:, :, 3] += extra
    y, x = np.where(mask)
    if len(y) > limit:
        ix = np.random.default_rng(n).choice(len(y), limit, replace=False)
        y, x = y[ix], x[ix]
    y, x = y.astype(np.int32), x.astype(np.int32)
    feats = features(ink, n, y, x)
    # The central flare makes foreground opacity underdetermined. Use it
    # to match composited colour but rely mostly on the outer strokes for alpha.
    w = 0.87 + 0.13 * ease((np.abs(x - 960).astype("f") - 145) / 280)
    return feats, np.concatenate((target[y, x], frame[y, x], bg[y, x], w[:, None]), axis=1)


def solve(plane, r, n, count=18000, limit=765000):
    t = time.time()
    torch.manual_seed(452 + n)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    x, y = (torch.tensor(v, device=device) for v in data(plane, r, n, limit))
    m = nn.Sequential(
        nn.Linear(x.shape[1], 224),
        nn.ReLU(),
        nn.Linear(224, 224),
        nn.ReLU(),
        nn.Linear(224, 160),
        nn.ReLU(),
        nn.Linear(160, 4),
    ).to(device)
    optim = torch.optim.Adam(m.parameters(), lr=0.0021, fused=device == "cuda")
    print(n, x.shape, len(y), device, "prepare", round(time.time() - t, 2), flush=True)
    for i in range(count):
        if i in (int(count * 0.45), int(count * 0.72), int(count * 0.91)):
            optim.param_groups[0]["lr"] *= 0.43
        idx = torch.randint(len(x), (6144,), device=device)
        pred = m(x.index_select(0, idx))
        t0 = y.index_select(0, idx)
        rgb, alpha = pred[:, :3], pred[:, 3:4]
        err = rgb + (1 - alpha) * t0[:, 7:10] - t0[:, 4:7]
        delta = pred - t0[:, :4]
        loss = (
            (
                torch.sqrt(err.square() + 0.0009).mean(1, True)
                + 0.47 * torch.sqrt(delta.square() + 0.0016).mean(1, True)
            )
            * t0[:, 10:11]
        ).mean()
        loss = loss + 0.13 * (pred.square() * (pred < 0) + torch.relu(pred - 1).square()).mean()
        optim.zero_grad(set_to_none=True)
        loss.backward()
        optim.step()
        if i % 1000 == 999 or i + 1 == count:
            print(
                n,
                i + 1,
                "mae",
                round(err.abs().mean().item(), 4),
                "time",
                round(time.time() - t, 2),
                flush=True,
            )
    params = {}
    for j, layer in enumerate(m[::2]):
        params[f"w{n}_{j}"] = layer.weight.detach().cpu().numpy().T.astype("float16")
        params[f"b{n}_{j}"] = layer.bias.detach().cpu().numpy().astype("float16")
    return params


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("frames", nargs="*", type=int)
    p.add_argument("--iterations", type=int, help="Default 18000 at F13-30, 13000 at F31-34")
    p.add_argument("--output", type=Path, default=DATA / "prism.npz")
    opt = p.parse_args()
    torch.set_num_threads(4)
    torch.set_float32_matmul_precision("high")
    r = read_raw()[12:]
    plane = title_mask().astype("f") / 255
    dst = opt.output
    params = {}
    if dst.exists():
        with np.load(dst, allow_pickle=False) as d:
            params.update(d)
    for n in opt.frames or range(13, 35):
        if not 13 <= n <= 34:
            p.error("Valid fitted frames are F13 through F34")
        params.update(solve(plane, r, n, opt.iterations or (18000 if n <= 30 else 13000)))
        np.savez_compressed(CACHE / "fit.npz", **params)
        (CACHE / "fit.npz").replace(dst)
