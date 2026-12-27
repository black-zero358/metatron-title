"""Refit an optional shared spectral response after tools/cache.py.
Requires torch. Writes a candidate to .work without changing the renderer.
"""

from cache import CACHE, store, read_raw, np
from bossfx.engine import Title
from bossfx.timeline import sample
from bossfx.paint import TOP, BOTTOM, ease, blur
from bossfx.layers import apply_shade
from bossfx.optics import flash, normal
from bossfx.rays import scatter
from bossfx import impact, decay
import argparse
import torch, time
from torch import nn


def burst_samples(net, r, b, n):
    i = n + 12
    f = sample(n)
    plane = net._image(f.zoom)
    a = np.zeros((640, 1920, 4), "f")
    normal(a, plane, f, True)
    flash(a, f, True)
    scatter(a, n)
    support = impact.footprint(plane)
    src = r[i, TOP:BOTTOM].astype("f") / 255.0
    plate = apply_shade(b[i], n)[TOP:BOTTOM].astype("f") / 255.0
    # Only light emission is fitted. Treat the moving background as a nuisance term.
    bg = blur(plate, 3.0)
    bright = src.mean(2)
    weight = 0.27 + 0.73 * ease((bright - 0.28) / 0.445)
    weight *= 0.83 + 0.17 * ease((np.abs(np.arange(1920, dtype="f") - 960) - 42) / 146)
    accept = support > 0.58
    y, x = np.where(accept)
    rng = np.random.default_rng(206 + n)
    # Prioritise non-clipped edges over the blank white centre of the flash.
    p = 1.0 - 0.67 * ease((bright[y, x] - 0.94) / 0.053)
    ix = rng.choice(len(y), 68000 if n < 53 else 48500, replace=False, p=p / p.sum())
    y = y[ix].astype("i")
    x = x[ix].astype("i")
    feat = impact.design(plane, a, n, y, x)
    target = np.column_stack([src[y, x], bg[y, x], a[y, x, :3], weight[y, x]])
    return np.hstack([feat, target])


def settled_samples(net, r, b, n):
    i = n + 12
    f = sample(n)
    plane = net._image(f.zoom)
    a = np.zeros((640, 1920, 4), "f")
    if 122 <= n < 242:
        normal(a, plane, sample(150), True)
    else:
        normal(a, plane, f, True)
        flash(a, f, True)
        scatter(a, n)
    support = decay.footprint(plane, a, n)
    src = r[i, TOP:BOTTOM].astype("f") / 255.0
    plate = apply_shade(b[i], n)[TOP:BOTTOM].astype("f") / 255.0
    bg = blur(plate, 3.0)
    bright = src.mean(2)
    weight = 0.56 + 0.57 * ease((bright - 0.39) / 0.34)
    weight += 0.23 * np.exp(-(((bright - 0.86) / 0.112) ** 2))
    accept = support > 0.5
    y, x = np.where(accept)
    rng = np.random.default_rng(142 + n)
    p = 0.61 + 0.49 * np.exp(-(((bright[y, x] - 0.817) / 0.21) ** 2))
    ix = rng.choice(len(y), min(len(y), 35000 if n < 242 else 32000), replace=False, p=p / p.sum())
    y = y[ix].astype("i")
    x = x[ix].astype("i")
    feat = decay.design(plane, a, n, y, x)
    target = np.column_stack([src[y, x], bg[y, x], a[y, x, :3], weight[y, x]])
    return np.hstack([feat, target])


def fit(target):
    if target == "impact":
        prepare, seed, constraint = burst_samples, 633, 0.048
        frames = range(44, 74)
    else:
        prepare, seed, constraint = settled_samples, 817, 0.158
        frames = [*range(65, 86, 2), *range(86, 122, 4), *range(122, 242, 12), *range(242, 281)]
    torch.manual_seed(seed)
    torch.set_float32_matmul_precision("high")
    torch.set_num_threads(3)
    r = read_raw()
    b = store("plate", 3)
    fx = Title()
    data = []
    t = time.time()
    for n in frames:
        data.append(prepare(fx, r, b, n))
        if n % 4 == 0:
            print("prepared", n, data[-1].shape, round(time.time() - t, 1), flush=True)
    z = np.vstack(data)
    del data
    device = "cuda" if torch.cuda.is_available() else "cpu"
    z = torch.tensor(z, device=device)
    print(z.shape, flush=True)
    model = nn.Sequential(
        nn.Linear(z.shape[1] - 10, 192),
        nn.ReLU(),
        nn.Linear(192, 192),
        nn.ReLU(),
        nn.Linear(192, 160),
        nn.ReLU(),
        nn.Linear(160, 3),
    ).to(device)
    opt = torch.optim.Adam(model.parameters(), lr=0.0021, fused=device == "cuda")
    count = 21000
    for i in range(count):
        if i in (10000, 15800, 19400):
            opt.param_groups[0]["lr"] *= 0.39
        batch = z.index_select(0, torch.randint(len(z), (6144,), device=device))
        val = model(batch[:, :-10])
        src, bg, prior, w = batch[:, -10:-7], batch[:, -7:-4], batch[:, -4:-1], batch[:, -1:]
        alpha = val.amax(dim=1, keepdim=True)
        diff = val + (1.0 - alpha) * bg - src
        loss = (w * torch.sqrt(diff.square() + 0.000185)).mean()
        loss += constraint * ((val - prior).square()).mean()
        loss += 0.12 * (torch.relu(val - 1) + torch.relu(-val)).mean()
        opt.zero_grad(set_to_none=True)
        loss.backward()
        opt.step()
        if (i + 1) % 1000 == 0:
            print(i + 1, round(diff.abs().mean().item(), 5), round(time.time() - t, 1), flush=True)
        if i + 1 in (6000, 15000, count):
            par = {}
            for k, layer in enumerate(model[::2]):
                par[f"w{k}"] = layer.weight.detach().cpu().numpy().T.astype("float16")
                par[f"b{k}"] = layer.bias.detach().cpu().numpy().astype("float16")
            np.savez_compressed(CACHE / f"{target}.npz", **par)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", choices=["impact", "decay"])
    fit(parser.parse_args().target)
