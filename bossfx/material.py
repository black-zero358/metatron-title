"""Batched fitted materials. CuPy is optional and loaded only on first use."""

import os
import warnings
from pathlib import Path

import numpy as np


class Accelerator:
    def __init__(self, device="auto"):
        if device not in ("auto", "cpu", "cuda"):
            raise ValueError("device 须为 auto、cpu 或 cuda")
        self.device = device
        self.cp = self.pool = None

    def _init(self):
        work = Path(__file__).resolve().parents[1] / ".work"
        os.environ.setdefault("CUPY_CACHE_DIR", str(work / "cupy"))
        os.environ.setdefault("CUDA_CACHE_PATH", str(work / "cuda"))
        import cupy as cp

        cp.cuda.runtime.memGetInfo()
        self.pool = cp.cuda.MemoryPool()
        self.pool.set_limit(size=1024**3)
        self.cp = cp

    def run(self, fn, *args):
        """Only commit a completed host result. Auto retries the same work on CPU."""
        if self.device != "cpu":
            try:
                if self.cp is None:
                    self._init()
                with self.cp.cuda.using_allocator(self.pool.malloc):
                    return fn(self.cp, *args)
            except Exception as exc:
                if self.device == "cuda":
                    raise RuntimeError("CUDA 渲染失败，请检查驱动和 uv sync --extra cuda") from exc
                self.device = "cpu"
                self.cp = self.pool = None
                warnings.warn(f"CUDA 不可用，改用 CPU 渲染 ({exc})", RuntimeWarning, stacklevel=2)
        return fn(np, *args)


def _upload(xp, data):
    if isinstance(data, (tuple, list)):
        return tuple(_upload(xp, v) for v in data)
    return xp.asarray(data) if data is not None else None


def _predict(xp, shape, y, x, params, features, inputs, batch):
    if xp is not np:
        y, x, params, inputs = _upload(xp, (y, x, params, inputs))
        batch = 131072
    result = xp.zeros(shape, dtype="f")
    for start in range(0, len(y), batch):
        rows, cols = y[start : start + batch], x[start : start + batch]
        h = features(xp, rows, cols, *inputs)
        for w, b in params:
            h = h @ w
            h += b
            xp.maximum(0.0, h, out=h)
        xp.minimum(h, 1.0, out=h)
        if h.shape[1] == 4:
            h[:, :3] = xp.minimum(h[:, :3], h[:, 3:])
            result[rows, cols] = h
        else:
            result[rows, cols, :3] = h
            result[rows, cols, 3] = h.max(axis=1)
    return result if xp is np else result.get()


def predict(accel, shape, y, x, params, features, inputs, batch):
    run = accel or Accelerator("cpu")
    return run.run(_predict, shape, y, x, params, features, inputs, batch)
