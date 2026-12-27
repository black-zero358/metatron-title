"""Scratch layers for the shot comparison and full round-trip checks."""

import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")
os.environ.setdefault("OMP_NUM_THREADS", "3")
import argparse
from time import perf_counter

from source import CACHE, ROOT, np, read_raw

from bossfx.engine import Title
from bossfx.letters import write_svg
from bossfx.timeline import END, START, save_sheet


def store(name, channels, first=False):
    CACHE.mkdir(exist_ok=True)
    path = CACHE / (name + ".raw")
    shape = (END - START, 1080, 1920, channels)
    if not first and (not path.exists() or path.stat().st_size != np.prod(shape)):
        raise FileNotFoundError(f"请先生成 {name} 缓存")
    return np.memmap(path, dtype=np.uint8, mode="w+" if first else "r+", shape=shape)


def build(start=START, end=END, mode="both", device="auto"):
    reset = start == START and end == END
    assert START <= start < end <= END
    layers = plates = None
    if mode != "plate":
        save_sheet(ROOT / "docs/frames.csv")
        write_svg(ROOT / "assets/title.svg")
        effect = Title(caption=True, device=device)
        layers = store("layers", 4, reset)
    if mode != "layers":
        from plate import Plate

        plate = Plate(read_raw())
        plates = store("plate", 3, reset)
    tic = perf_counter()
    for n in range(start, end):
        if layers is not None:
            layers[n - START] = effect.frame(n)
        if plates is not None:
            plates[n - START] = plate.frame(n)
        if n % 15 == 0 or n == end - 1:
            print(f"{n} / {end - 1}   {perf_counter() - tic:.1f}s", flush=True)
    for mem in (layers, plates):
        if mem is not None:
            mem.flush()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", type=int, default=START)
    parser.add_argument("--end", type=int, default=END)
    parser.add_argument("--mode", choices=["both", "layers", "plate"], default="both")
    parser.add_argument("--device", choices=["auto", "cpu", "cuda"], default="auto")
    build(**vars(parser.parse_args()))
